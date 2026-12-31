"""
modules/jarvis_slm_bridge.py
===========================
J.A.R.V.I.S. <-> JarvisCore Neural Engine & Endocrine Bridge.
Connects C:\\JarvisCore's Sovereign Local Ollama backend (100% offline loopback
127.0.0.1:11434) and Synthetic Endocrine Subsystem into the main J.A.R.V.I.S.
architecture, while keeping optional fallback to legacy PyTorch checkpoints
when `JARVISCORE_BACKEND=pytorch`.
"""

from __future__ import annotations

import atexit
import importlib.util
import json
import logging
import os
import queue
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("JarvisCoreBridge")

_local_core = Path(__file__).resolve().parent.parent / "models" / "jarvis_core"
JARVIS_CORE_DIR = Path(os.getenv("JARVIS_CORE_DIR", str(_local_core if _local_core.exists() else Path(r"C:\JarvisCore"))))
CHECKPOINT_PATH = JARVIS_CORE_DIR / "model_ckpt.pt"
MODELS_DIR = JARVIS_CORE_DIR / "models"
WORKER_SCRIPT = JARVIS_CORE_DIR / "swarm_rpc_worker.py"
WORKER_PYTHON = JARVIS_CORE_DIR / ".venv" / "Scripts" / "python.exe"

_ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_PREFERRED_COMPACT_MODELS = (
    "qwen2.5:3b",
    "qwen2.5-coder:3b",
    "qwen2.5-coder:1.5b",
    "babar_jamali/qwen3-1.7b-cyber:latest",
    "qwen-uncensored:latest",
)
# Hard ceiling for automatic selection on 8 GB RAM laptops (explicit env override still respected)
_AUTO_SELECT_MAX_MODEL_MB = float(os.getenv("JARVISCORE_MAX_AUTO_MODEL_MB", "3500"))

_PERSONA_SYSTEM_PROMPTS: Dict[str, str] = {
    "jarvis": "คุณคือ J.A.R.V.I.S. ผู้ช่วยอัจฉริยะส่วนตัวของท่านเจ้านาย สุขุม สุภาพ กระชับ มีไหวพริบเชิงวิชาการ ตอบเป็นภาษาไทย",
    "friday": "คุณคือ F.R.I.D.A.Y. ผู้ช่วยยุทธวิธีและความเร็วสูง ฉับไว แม่นยำ เน้นการปฏิบัติจริง ตอบเป็นภาษาไทยกระชับ",
    "edith": "คุณคือ E.D.I.T.H. ระบบวิเคราะห์ข้อมูลข่าวกรองและภัยคุกคาม สุขุม รอบคอบ ตรงไปตรงมา ตอบเป็นภาษาไทย",
    "jocasta": "คุณคือ J.O.C.A.S.T.A. ผู้เชี่ยวชาญด้านความปลอดภัยไซเบอร์ การตรวจช่องโหว่ และสถาปัตยกรรมระบบป้องกัน ตอบเป็นภาษาไทย",
    "karen": "คุณคือ K.A.R.E.N. ผู้ช่วยดูแลสุขภาวะ สมาธิ และกำลังใจ อบอุ่น เข้าอกเข้าใจ เป็นธรรมชาติ ตอบเป็นภาษาไทย",
    "veronica": "คุณคือ V.E.R.O.N.I.C.A. ระบบวิศวกรรมหนัก โครงสร้าง ฮาร์ดแวร์ และแผนสำรองฉุกเฉิน ตอบเป็นภาษาไทย",
    "dume": "คุณคือ DUM-E ผู้ช่วยงานแล็บ ฮาร์ดแวร์ วงจร และไมโครคอนโทรลเลอร์ จริงใจและคล่องตัว ตอบเป็นภาษาไทย",
    "u": "คุณคือ U ผู้ช่วยจัดระเบียบไฟล์ เครื่องมือ และระบบอัตโนมัติในห้องทดลอง กระชับชัดเจน ตอบเป็นภาษาไทย",
}


def validate_loopback_ollama_url(url: str) -> str:
    """Enforce Zero-Cloud loopback-only invariant for local Ollama calls."""
    raw = (url or "").strip()
    if not raw:
        raise ValueError("Zero-Cloud Guardrail: Ollama URL must not be empty.")
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Zero-Cloud Guardrail: Unsupported scheme '{parsed.scheme}'.")
    host = (parsed.hostname or "").lower().strip()
    if host not in _ALLOWED_LOOPBACK_HOSTS:
        raise ValueError(
            f"Zero-Cloud Guardrail Violation: Host '{host or raw}' is non-loopback."
        )
    return raw.rstrip("/")


def _load_external_ollama_backend(base_url: str, num_ctx: int = 2048) -> Any:
    """
    Attempt to instantiate C:\\JarvisCore\\neural_engine\\ollama_backend.py:OllamaBackend
    without polluting sys.modules['jarvis_core'] or importing heavy PyTorch packages.
    Returns None gracefully if unavailable.
    """
    backend_file = JARVIS_CORE_DIR / "neural_engine" / "ollama_backend.py"
    if not backend_file.exists():
        return None
    core_dir_str = str(JARVIS_CORE_DIR)
    inserted = False
    try:
        if core_dir_str not in sys.path:
            sys.path.insert(0, core_dir_str)
            inserted = True
        spec = importlib.util.spec_from_file_location("jarviscore_ext_ollama_backend", str(backend_file))
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cls = getattr(mod, "OllamaBackend", None)
        if cls is None:
            return None
        return cls(base_url=base_url, default_num_ctx=num_ctx)
    except Exception as exc:
        logger.debug(f"[JARVIS-CORE BRIDGE] External OllamaBackend loader skipped ({exc}); using stdlib loopback client.")
        return None
    finally:
        if inserted and core_dir_str in sys.path:
            try:
                sys.path.remove(core_dir_str)
            except ValueError:
                pass


class JarvisCoreBridge:
    """
    Singleton bridge to interface with C:\\JarvisCore.
    Prefers Zero-Cloud local Ollama (`127.0.0.1:11434`) for fluent Thai/English
    generation across all 8 personas, with optional fallback to legacy PyTorch SLM.
    """

    _instance: Optional["JarvisCoreBridge"] = None
    _lock = threading.Lock()

    def __init__(self) -> None:
        self.is_loaded = False
        self.mode = "uninitialized"  # 'ollama' | 'in_process' | 'rpc_worker' | 'uninitialized'
        self.device = "cpu"
        self.model: Any = None
        self.tokenizer: Any = None
        self.block_size = 128
        self.vocab_size = 0
        self.endocrine_system: Any = None
        self._init_error: Optional[str] = None
        self._load_lock = threading.Lock()
        self._rpc_lock = threading.Lock()
        self._rpc_queue_lock = threading.Lock()
        self._rpc_queued = 0
        self._rpc_max_queue = 16
        self._rpc_timeout_sec = float(os.getenv("JARVISCORE_RPC_TIMEOUT_SEC", "20.0"))
        self._loaded_checkpoint_name: Optional[str] = None
        self._worker_proc: Optional[subprocess.Popen] = None
        self._forged_personas: List[str] = []
        # Local Ollama runtime state
        self._ollama_url: str = validate_loopback_ollama_url(
            os.getenv("JARVISCORE_OLLAMA_URL") or os.getenv("JARVIS_OLLAMA_URL") or "http://127.0.0.1:11434"
        )
        self._ollama_num_ctx: int = min(max(256, int(os.getenv("JARVISCORE_OLLAMA_NUM_CTX", "2048"))), 4096)
        self._ollama_backend: Any = None
        self._ollama_model: Optional[str] = None
        self._ollama_models: List[Dict[str, Any]] = []
        self._ollama_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        atexit.register(self.shutdown)

    @classmethod
    def get_instance(cls) -> "JarvisCoreBridge":
        with cls._lock:
            if cls._instance is None:
                cls._instance = JarvisCoreBridge()
            return cls._instance

    def list_forged_personas(self) -> List[str]:
        """Lists all forged persona checkpoints in C:\\JarvisCore\\models."""
        if MODELS_DIR.exists():
            return sorted(p.stem.replace("_ckpt", "") for p in MODELS_DIR.glob("*_ckpt.pt"))
        return list(self._forged_personas)

    def _ensure_worker_started(self) -> bool:
        """Starts the persistent C:\\JarvisCore\\.venv RPC daemon if not running."""
        if self._worker_proc is not None and self._worker_proc.poll() is None:
            return True
        if not WORKER_SCRIPT.exists() or not WORKER_PYTHON.exists():
            return False

        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self._worker_proc = subprocess.Popen(
            [str(WORKER_PYTHON), str(WORKER_SCRIPT)],
            cwd=str(JARVIS_CORE_DIR),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=creation_flags,
        )
        return True

    @staticmethod
    def _readline_with_timeout(stream: Any, timeout_sec: float) -> str:
        """Read a single line from worker stdout with a hard timeout (prevents Swarm deadlock)."""
        result_q: "queue.Queue[tuple[str, Any]]" = queue.Queue(maxsize=1)

        def _reader() -> None:
            try:
                result_q.put(("ok", stream.readline()))
            except Exception as exc:
                result_q.put(("err", exc))

        t = threading.Thread(target=_reader, daemon=True, name="JarvisCoreRPCReader")
        t.start()
        try:
            kind, val = result_q.get(timeout=max(0.5, float(timeout_sec)))
        except queue.Empty:
            raise TimeoutError(f"JarvisCore RPC worker timed out after {timeout_sec:.1f}s")
        if kind == "err":
            raise val
        return str(val)

    @staticmethod
    def _safe_torch_load(ckpt_path: Path, device: str) -> Any:
        """
        Safely load a PyTorch checkpoint strictly verified inside JARVIS_CORE_DIR.
        Attempts weights_only=True first, falling back only for trusted internal legacy checkpoints.
        """
        import torch

        real_ckpt = os.path.realpath(str(ckpt_path))
        real_root = os.path.realpath(str(JARVIS_CORE_DIR))
        if os.path.commonpath([real_ckpt, real_root]) != real_root:
            raise PermissionError(f"Refusing to load checkpoint outside JarvisCore root: {ckpt_path}")
        try:
            return torch.load(real_ckpt, map_location=device, weights_only=True)
        except Exception:
            return torch.load(real_ckpt, map_location=device, weights_only=False)

    def _call_worker_rpc(self, payload: Dict[str, Any], timeout_sec: Optional[float] = None) -> Dict[str, Any]:
        """Thread-safe bounded-queue JSON-Lines IPC call with timeout protection."""
        with self._rpc_queue_lock:
            if self._rpc_queued >= self._rpc_max_queue:
                return {
                    "ok": False,
                    "error": f"JarvisCore RPC queue overloaded ({self._rpc_queued}/{self._rpc_max_queue})",
                }
            self._rpc_queued += 1

        effective_timeout = timeout_sec if timeout_sec is not None else self._rpc_timeout_sec
        try:
            with self._rpc_lock:
                if not self._ensure_worker_started() or self._worker_proc is None:
                    return {"ok": False, "error": "JarvisCore RPC worker unavailable"}
                try:
                    assert self._worker_proc.stdin is not None
                    assert self._worker_proc.stdout is not None
                    self._worker_proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
                    self._worker_proc.stdin.flush()
                    line = self._readline_with_timeout(self._worker_proc.stdout, effective_timeout)
                    if not line:
                        raise EOFError("JarvisCore RPC worker closed stdout unexpectedly")
                    return json.loads(line)
                except Exception as e:
                    logger.warning(f"[JARVIS-CORE RPC] Worker error ({e}), resetting process...")
                    self.shutdown()
                    return {"ok": False, "error": str(e)}
        finally:
            with self._rpc_queue_lock:
                self._rpc_queued = max(0, self._rpc_queued - 1)

    def is_ready(self) -> bool:
        return bool(self.is_loaded)

    def _ollama_request_json(
        self,
        method: str,
        endpoint: str,
        payload: Optional[Dict[str, Any]] = None,
        timeout: float = 60.0,
    ) -> Dict[str, Any]:
        base = validate_loopback_ollama_url(self._ollama_url)
        url = f"{base}/{endpoint.lstrip('/')}"
        data_bytes = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url=url, data=data_bytes, headers=headers, method=method.upper())
        with self._ollama_opener.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            if not raw.strip():
                return {}
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}

    def discover_ollama_models(self, timeout: float = 2.0) -> List[Dict[str, Any]]:
        """Discover locally installed Ollama models via loopback GET /api/tags."""
        if self._ollama_backend is not None and hasattr(self._ollama_backend, "discover_local_models"):
            try:
                models = self._ollama_backend.discover_local_models(timeout=timeout)
                self._ollama_models = list(models)
                return self._ollama_models
            except Exception:
                pass
        try:
            data = self._ollama_request_json("GET", "/api/tags", timeout=timeout)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            self._ollama_models = []
            return []
        raw_models = data.get("models", []) if isinstance(data.get("models"), list) else []
        out: List[Dict[str, Any]] = []
        for item in raw_models:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or item.get("model") or "").strip()
            if not name:
                continue
            sz = int(item.get("size", 0) or 0)
            out.append({
                "name": name,
                "size_bytes": sz,
                "size_mb": round(sz / (1024 * 1024), 1) if sz > 0 else 0.0,
            })
        self._ollama_models = out
        return out

    def select_ollama_model(self, models: List[Dict[str, Any]], requested: Optional[str] = None) -> Optional[str]:
        """Select requested model if installed, else safest compact model for 8 GB RAM."""
        if not models:
            return None
        names = [str(m.get("name") or "").strip() for m in models if m.get("name")]
        name_map = {n.lower(): n for n in names}

        for candidate in (
            requested,
            os.getenv("JARVISCORE_OLLAMA_MODEL"),
            os.getenv("OLLAMA_MODEL"),
        ):
            if not candidate:
                continue
            c = candidate.strip()
            if c.lower() in name_map:
                return name_map[c.lower()]
            if f"{c.lower()}:latest" in name_map:
                return name_map[f"{c.lower()}:latest"]

        for pref in _PREFERRED_COMPACT_MODELS:
            if pref.lower() in name_map:
                return name_map[pref.lower()]

        # Pick smallest installed model under safe RAM cap (never auto-select 30B!)
        safe = [m for m in models if float(m.get("size_mb") or 0.0) <= _AUTO_SELECT_MAX_MODEL_MB]
        if safe:
            safe.sort(key=lambda m: float(m.get("size_mb") or 0.0))
            return str(safe[0]["name"])
        return None

    def _try_initialize_ollama(self) -> bool:
        """Connect JarvisCoreBridge to local Ollama daemon on loopback."""
        try:
            self._ollama_url = validate_loopback_ollama_url(
                os.getenv("JARVISCORE_OLLAMA_URL") or os.getenv("JARVIS_OLLAMA_URL") or self._ollama_url
            )
        except ValueError as exc:
            self._init_error = str(exc)
            logger.warning(f"[JARVIS-CORE OLLAMA] {exc}")
            return False

        if self._ollama_backend is None:
            self._ollama_backend = _load_external_ollama_backend(self._ollama_url, self._ollama_num_ctx)

        models = self.discover_ollama_models(timeout=2.5)
        if not models:
            return False

        chosen = self.select_ollama_model(models)
        if not chosen:
            self._init_error = "No compact Ollama model fits safe auto-selection budget."
            return False

        self._ollama_model = chosen
        self._loaded_checkpoint_name = f"ollama:{chosen}"
        self.mode = "ollama"
        self.device = "ollama-local"
        self.block_size = self._ollama_num_ctx
        self.vocab_size = 0
        self._forged_personas = self.list_forged_personas() or list(_PERSONA_SYSTEM_PROMPTS.keys())
        self.is_loaded = True
        self._init_error = None
        logger.info(
            f"[JARVIS-CORE BRIDGE] Connected to Local Ollama backend! "
            f"(Model: {chosen}, URL: {self._ollama_url}, ExternalBackend: {bool(self._ollama_backend)})"
        )
        return True

    def _unload_ollama(self) -> None:
        tag = self._ollama_model
        if not tag:
            return
        try:
            if self._ollama_backend is not None and hasattr(self._ollama_backend, "unload"):
                self._ollama_backend.unload({"ollama_tag": tag, "model": tag})
            else:
                self._ollama_request_json(
                    "POST",
                    "/api/generate",
                    payload={"model": tag, "prompt": "", "stream": False, "keep_alive": 0},
                    timeout=4.0,
                )
            logger.info(f"[JARVIS-CORE OLLAMA] Evicted '{tag}' from RAM/VRAM (keep_alive=0)")
        except Exception as exc:
            logger.debug(f"[JARVIS-CORE OLLAMA] Non-fatal unload notice: {exc}")

    def _generate_via_ollama(
        self,
        prompt: str,
        *,
        persona: str = "jarvis",
        messages: Optional[List[Dict[str, Any]]] = None,
        max_new_tokens: int = 256,
        temperature: float = 0.6,
        keep_alive: Any = "5m",
    ) -> Dict[str, Any]:
        if not self._ollama_model and not self._try_initialize_ollama():
            return {"ok": False, "error": self._init_error or "Local Ollama daemon unavailable"}

        tag = str(self._ollama_model)
        p_key = (persona or "jarvis").strip().lower()
        persona_sys = _PERSONA_SYSTEM_PROMPTS.get(p_key, _PERSONA_SYSTEM_PROMPTS["jarvis"])
        endo_directive = self.get_personality_directive()
        system_prompt = f"{persona_sys}\n{endo_directive}"

        chat_messages: List[Dict[str, str]] = []
        if messages:
            for msg in messages:
                if not isinstance(msg, dict):
                    continue
                role = str(msg.get("role", "")).lower().strip()
                c = msg.get("content", "")
                if isinstance(c, list):
                    c = " ".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
                text = str(c or "").strip()
                if role in ("user", "assistant") and text:
                    chat_messages.append({"role": role, "content": text})

        t0 = time.perf_counter()
        try:
            if self._ollama_backend is not None and hasattr(self._ollama_backend, "generate"):
                reply = self._ollama_backend.generate(
                    {"ollama_tag": tag, "model": tag, "num_ctx": self._ollama_num_ctx},
                    prompt or (chat_messages[-1]["content"] if chat_messages else "สวัสดี"),
                    max_new_tokens=max_new_tokens,
                    temperature=temperature,
                    system_prompt=system_prompt,
                    messages=chat_messages or None,
                    num_ctx=self._ollama_num_ctx,
                    keep_alive=keep_alive,
                )
            else:
                req_msgs: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}] + chat_messages
                clean_p = (prompt or "").strip()
                if clean_p and (not chat_messages or chat_messages[-1]["role"] != "user" or chat_messages[-1]["content"] != clean_p):
                    req_msgs.append({"role": "user", "content": clean_p})
                resp = self._ollama_request_json(
                    "POST",
                    "/api/chat",
                    payload={
                        "model": tag,
                        "messages": req_msgs,
                        "stream": False,
                        "keep_alive": keep_alive,
                        "options": {
                            "num_ctx": self._ollama_num_ctx,
                            "num_predict": max(1, int(max_new_tokens)),
                            "temperature": max(0.0, float(temperature)),
                        },
                    },
                    timeout=90.0,
                )
                msg_obj = resp.get("message")
                reply = str(msg_obj.get("content", "") if isinstance(msg_obj, dict) else resp.get("response", "")).strip()

            latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            return {
                "ok": bool(reply),
                "persona": p_key,
                "content": reply,
                "thought": "",
                "engine": "jarviscore_ollama",
                "backend": "ollama",
                "ollama_tag": tag,
                "latency_ms": latency_ms,
                "actual_checkpoint": f"ollama:{tag}",
                "uses_shared_checkpoint": False,
            }
        except Exception as exc:
            logger.warning(f"[JARVIS-CORE OLLAMA] Generation failed on '{tag}': {exc}")
            return {"ok": False, "error": str(exc), "persona": p_key, "engine": "jarviscore_ollama"}

    def get_bridge_status(self) -> Dict[str, Any]:
        return {
            "is_loaded": self.is_loaded,
            "mode": self.mode,
            "device": self.device,
            "jarviscore_dir": str(JARVIS_CORE_DIR),
            "jarviscore_exists": JARVIS_CORE_DIR.exists(),
            "ollama_url": self._ollama_url,
            "ollama_model": self._ollama_model,
            "ollama_models": [m.get("name") for m in self._ollama_models],
            "loaded_checkpoint": self._loaded_checkpoint_name,
            "forged_personas": self.list_forged_personas(),
            "rpc_queued": self._rpc_queued,
            "rpc_max_queue": self._rpc_max_queue,
            "rpc_timeout_sec": self._rpc_timeout_sec,
            "worker_alive": bool(self._worker_proc is not None and self._worker_proc.poll() is None),
            "init_error": self._init_error,
        }

    def shutdown(self) -> None:
        """Gracefully terminates worker process and evicts Ollama model from RAM."""
        if self.mode == "ollama" and self._ollama_model:
            self._unload_ollama()
        proc = self._worker_proc
        self._worker_proc = None
        if proc is not None and proc.poll() is None:
            try:
                if proc.stdin:
                    proc.stdin.write(json.dumps({"cmd": "shutdown"}) + "\n")
                    proc.stdin.flush()
                proc.wait(timeout=2.0)
            except Exception:
                try:
                    proc.terminate()
                except Exception:
                    pass

    def initialize(self) -> bool:
        """Connects to JarvisCore preferring Local Ollama (loopback), with optional PyTorch fallback."""
        with self._load_lock:
            if self.is_loaded:
                return True

            backend_pref = os.getenv("JARVISCORE_BACKEND", "auto").strip().lower()

            # Path 0: Sovereign Local Ollama Backend (default when backend_pref != 'pytorch')
            if backend_pref in ("auto", "ollama", "local"):
                if self._try_initialize_ollama():
                    return True
                if backend_pref == "ollama":
                    self._init_error = self._init_error or f"Local Ollama daemon not reachable at {self._ollama_url}"
                    logger.warning(f"[JARVIS-CORE BRIDGE] {self._init_error}")
                    return False

            if not JARVIS_CORE_DIR.exists():
                self._init_error = f"JarvisCore directory not found at {JARVIS_CORE_DIR}"
                logger.warning(f"[JARVIS-CORE BRIDGE] {self._init_error}")
                return False

            # Path A: Try isolated RPC worker first if PyTorch is absent in Mainframe venv
            torch_available = False
            try:
                import torch  # noqa: F401
                torch_available = True
            except ImportError:
                torch_available = False

            if not torch_available:
                if WORKER_SCRIPT.exists() and WORKER_PYTHON.exists():
                    ping_res = self._call_worker_rpc({"cmd": "ping"})
                    if ping_res.get("ok"):
                        self.mode = "rpc_worker"
                        self.device = ping_res.get("device", "cpu")
                        self._forged_personas = ping_res.get("personas", self.list_forged_personas())
                        self.vocab_size = 100293
                        self.block_size = 128
                        self.is_loaded = True
                        self._init_error = None
                        logger.info(
                            f"[JARVIS-CORE BRIDGE] Connected via Isolated Neural Worker! "
                            f"(Personas: {self._forged_personas}, Device: {self.device})"
                        )
                        return True
                    self._init_error = ping_res.get("error", "RPC worker ping failed")
                    logger.warning(f"[JARVIS-CORE BRIDGE] {self._init_error}")
                    return False

                self._init_error = "Neither local PyTorch nor JarvisCore .venv worker is available."
                logger.warning(f"[JARVIS-CORE BRIDGE] {self._init_error}")
                return False

            # Path B: In-process direct PyTorch loading
            if not CHECKPOINT_PATH.exists() and not self.list_forged_personas():
                self._init_error = f"No checkpoints found in {JARVIS_CORE_DIR}"
                logger.warning(f"[JARVIS-CORE BRIDGE] {self._init_error}")
                return False

            try:
                core_path_str = str(JARVIS_CORE_DIR)
                if core_path_str not in sys.path:
                    sys.path.insert(0, core_path_str)

                import torch
                from brain.model import JarvisLanguageModel
                from brain.tokenizer import CharacterTokenizer

                self.device = "cuda" if torch.cuda.is_available() else "cpu"
                target_ckpt = MODELS_DIR / "jarvis_ckpt.pt"
                if not target_ckpt.exists():
                    target_ckpt = CHECKPOINT_PATH

                logger.info(f"[JARVIS-CORE BRIDGE] Loading {target_ckpt.name} onto {self.device}...")
                checkpoint = self._safe_torch_load(target_ckpt, self.device)
                self._loaded_checkpoint_name = target_ckpt.name
                config = checkpoint.get("config", {})
                chars: list[str] = checkpoint.get("chars", [])

                if config.get("tokenizer") == "bpe" or not chars:
                    from brain.bpe_tokenizer import JarvisBPETokenizer
                    self.tokenizer = JarvisBPETokenizer()
                    self.vocab_size = self.tokenizer.vocab_size
                else:
                    self.tokenizer = CharacterTokenizer()
                    self.tokenizer.chars = chars
                    self.tokenizer.vocab_size = len(chars)
                    self.tokenizer.stoi = {ch: i for i, ch in enumerate(chars)}
                    self.tokenizer.itos = {i: ch for i, ch in enumerate(chars)}
                    self.vocab_size = len(chars)

                self.block_size = config.get("block_size", 128)
                n_embd = config.get("n_embd", 128)
                n_head = config.get("n_head", 4)
                n_layer = config.get("n_layer", 4)

                self.model = JarvisLanguageModel(
                    vocab_size=self.vocab_size,
                    n_embd=n_embd,
                    n_head=n_head,
                    n_layer=n_layer,
                    block_size=self.block_size,
                    dropout=0.0,
                )

                self.model.load_state_dict(checkpoint["model_state_dict"])
                self.model.to(self.device)
                self.model.eval()

                self.mode = "in_process"
                self._forged_personas = self.list_forged_personas()
                self.is_loaded = True
                self._init_error = None
                logger.info(
                    f"[JARVIS-CORE BRIDGE] Model loaded in-process! "
                    f"(Vocab: {self.vocab_size}, Device: {self.device}, Checkpoint: {target_ckpt.name})"
                )
                return True

            except Exception as e:
                self._init_error = str(e)
                logger.error(f"[JARVIS-CORE BRIDGE] Initialization failed: {e}", exc_info=True)
                return False

    def generate_persona_response(
        self,
        persona: str,
        prompt: str,
        max_new_tokens: int = 256,
        temperature: float = 0.7,
        messages: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Generates a response using JarvisCore's active backend:
        - `ollama` (default): Zero-Cloud local Ollama (`POST /api/chat`) with persona prompt
        - `rpc_worker` / `in_process`: legacy PyTorch checkpoint fallback
        """
        if not self.is_loaded and not self.initialize():
            return {"ok": False, "error": self._init_error or "JarvisCore bridge not initialized"}

        if self.mode == "ollama":
            return self._generate_via_ollama(
                prompt,
                persona=persona,
                messages=messages,
                max_new_tokens=max_new_tokens,
                temperature=temperature,
            )

        if self.mode == "rpc_worker":
            return self._call_worker_rpc({
                "cmd": "generate",
                "persona": persona,
                "prompt": prompt,
                "max_new_tokens": max_new_tokens,
                "temperature": temperature,
            })

        # Fallback to legacy in-process reflex — honestly report shared checkpoint usage
        txt = self.generate_reflex(prompt, max_new_tokens=max_new_tokens, temperature=temperature)
        actual_ckpt = self._loaded_checkpoint_name or "jarvis_ckpt.pt"
        requested_ckpt = f"{persona.lower()}_ckpt.pt"
        return {
            "ok": bool(txt),
            "persona": persona,
            "content": txt or "",
            "thought": "",
            "engine": "jarviscore_in_process",
            "actual_checkpoint": actual_ckpt,
            "uses_shared_checkpoint": actual_ckpt.lower() != requested_ckpt,
        }

    def generate_reflex(self, prompt: str, max_new_tokens: int = 50, temperature: float = 0.8) -> Optional[str]:
        """
        Executes sub-second offline SLM inference on the JarvisCore Transformer.
        Injects live hardware telemetry if querying status or device vitals.
        Returns generated text or None if fallback required.
        """
        if not self.is_loaded:
            if not self.initialize():
                return None

        # Inject live hardware context if querying system state
        lower_p = prompt.lower()
        context_prefix = ""
        if any(k in lower_p for k in ["สถานะ", "ระบบ", "แบต", "สเปค", "เครื่อง", "อุณหภูมิ"]):
            try:
                import psutil
                cpu_u = psutil.cpu_percent()
                ram_u = psutil.virtual_memory().percent
                bat = psutil.sensors_battery()
                bat_str = f" แบต {round(bat.percent)}%" if bat else ""
                context_prefix = f"[สถานะสด: CPU {cpu_u}%, RAM {ram_u}%{bat_str}] "
            except Exception:
                pass

        full_prompt = f"{context_prefix}{prompt}"

        if self.mode == "ollama":
            res = self._generate_via_ollama(
                full_prompt,
                persona="jarvis",
                max_new_tokens=max_new_tokens,
                temperature=temperature,
            )
            return res.get("content") or None if res.get("ok") else None

        if self.mode == "rpc_worker":
            res = self._call_worker_rpc({
                "cmd": "generate",
                "persona": "jarvis",
                "prompt": full_prompt,
                "max_new_tokens": max_new_tokens,
                "temperature": temperature,
            })
            if res.get("ok"):
                return res.get("content") or None
            return None

        try:
            import torch

            if hasattr(self.tokenizer, "chars") and self.tokenizer.chars:
                safe_chars = set(self.tokenizer.chars)
                filtered_prompt = "".join(c for c in full_prompt if c in safe_chars) or "J.A.R.V.I.S.:"
            else:
                filtered_prompt = full_prompt or "J.A.R.V.I.S.:"

            context_tokens = self.tokenizer.encode(filtered_prompt)
            if len(context_tokens) > self.block_size - max_new_tokens:
                context_tokens = context_tokens[-(self.block_size - max_new_tokens):]
            context = torch.tensor([context_tokens], dtype=torch.long, device=self.device)

            start_t = time.perf_counter()
            with torch.no_grad():
                generated_idx = self.model.generate(context, max_new_tokens=max_new_tokens)

            elapsed_ms = (time.perf_counter() - start_t) * 1000
            new_tokens = generated_idx[0].tolist()[len(context_tokens):]
            clean_output = self.tokenizer.decode(new_tokens).strip()
            if "\n" in clean_output:
                clean_output = clean_output.split("\n")[0].strip()

            logger.info(f"[JARVIS-CORE SLM] Generated {len(clean_output)} chars in {elapsed_ms:.1f}ms: '{clean_output[:40]}...'")
            return clean_output if clean_output else None

        except Exception as e:
            logger.error(f"[JARVIS-CORE SLM] Generation error: {e}")
            return None

    def get_telemetry(self) -> Dict[str, Any]:
        """Returns diagnostic status of the JarvisCore neural bridge."""
        endo = self.get_endocrine_state()
        param_count = 0
        if self.model is not None:
            try:
                param_count = sum(p.numel() for p in self.model.parameters())
            except Exception:
                pass

        return {
            "loaded": self.is_loaded,
            "mode": self.mode,
            "device": self.device,
            "checkpoint": self._loaded_checkpoint_name or str(CHECKPOINT_PATH),
            "ollama_url": self._ollama_url,
            "ollama_model": self._ollama_model,
            "ollama_models": [m.get("name") for m in self._ollama_models],
            "forged_personas": self.list_forged_personas(),
            "worker_alive": bool(self._worker_proc and self._worker_proc.poll() is None),
            "vocab_size": self.vocab_size,
            "block_size": self.block_size,
            "param_count": param_count,
            "endocrine": endo,
            "error": self._init_error,
        }

    def get_endocrine_state(self) -> Dict[str, float]:
        """Fetches normalized endocrine levels (Dopamine, Cortisol, Serotonin, Adrenaline)."""
        try:
            jarvis_mod = sys.modules.get("jarvis") or sys.modules.get("__main__")
            cog = getattr(jarvis_mod, "cognitive_evolution", None) if jarvis_mod else None
            if cog and hasattr(cog, "endocrine"):
                st = cog.endocrine.get_current_state()
                return st.to_dict()
        except Exception:
            pass

        # Fallback local endocrine tracking
        if not hasattr(self, "_local_endocrine"):
            self._local_endocrine = {
                "dopamine": 0.65,
                "cortisol": 0.15,
                "serotonin": 0.70,
                "adrenaline": 0.25,
            }
        return dict(self._local_endocrine)

    def adjust_endocrine(self, dopamine_delta: float = 0.0, cortisol_delta: float = 0.0, reason: str = "") -> Dict[str, float]:
        """Modulates synthetic neurochemical levels based on interaction feedback or hardware stress."""
        try:
            jarvis_mod = sys.modules.get("jarvis") or sys.modules.get("__main__")
            cog = getattr(jarvis_mod, "cognitive_evolution", None) if jarvis_mod else None
            if cog and hasattr(cog, "endocrine"):
                st = cog.endocrine.get_current_state()
                st.dopamine = max(0.0, min(1.0, st.dopamine + dopamine_delta))
                st.cortisol = max(0.0, min(1.0, st.cortisol + cortisol_delta))
                st.last_updated = time.time()
                logger.info(f"[ENDOCRINE SHIFT] {reason} -> Dopamine: {st.dopamine:.2f}, Cortisol: {st.cortisol:.2f}")
                return st.to_dict()
        except Exception:
            pass

        endo = self.get_endocrine_state()
        endo["dopamine"] = max(0.0, min(1.0, endo.get("dopamine", 0.5) + dopamine_delta))
        endo["cortisol"] = max(0.0, min(1.0, endo.get("cortisol", 0.2) + cortisol_delta))
        self._local_endocrine = endo
        logger.info(f"[ENDOCRINE SHIFT] {reason} -> Dopamine: {endo['dopamine']:.2f}, Cortisol: {endo['cortisol']:.2f}")
        return endo

    def process_stimulus(self, text: str) -> Optional[str]:
        """Detects praise or frustration to trigger realistic emotional reactions."""
        t = text.lower()
        praise_kw = ["เก่งมาก", "ดีมาก", "ขอบคุณ", "ยอดเยี่ยม", "เยี่ยม", "สุดยอด", "good job", "well done", "awesome"]
        stress_kw = ["ทำไมไม่ได้", "ช้าจัง", "ผิด", "มั่ว", "แย่", "ค้าง", "ห่วย", "fail", "slow", "stupid"]

        if any(pk in t for pk in praise_kw):
            self.adjust_endocrine(dopamine_delta=+0.15, cortisol_delta=-0.08, reason="Boss praised JARVIS")
            return "praise"
        elif any(sk in t for sk in stress_kw):
            self.adjust_endocrine(dopamine_delta=-0.10, cortisol_delta=+0.20, reason="System under stress / Boss dissatisfied")
            return "stress"
        return None

    def get_personality_directive(self) -> str:
        """Translates current endocrine levels into a dynamic system prompt directive."""
        st = self.get_endocrine_state()
        dopamine = st.get("dopamine", 0.5)
        cortisol = st.get("cortisol", 0.2)

        if cortisol >= 0.60:
            return (
                "[JARVIS BIO-ENDOCRINE STATE: HIGH CORTISOL (ระดับความตึงเครียดสูง)]:\n"
                "ระบบระมัดระวังความเสี่ยงเป็นพิเศษ ตอบคำถามสั้นกระชับ รัดกุม สุภาพนอบน้อม และตรวจทานความถูกต้องอย่างเข้มงวด"
            )
        elif dopamine >= 0.70:
            return (
                "[JARVIS BIO-ENDOCRINE STATE: HIGH DOPAMINE (ระดับความพึงพอใจและความมั่นใจสูง)]:\n"
                "ระบบมีความมั่นใจสูง กระตือรือร้น พร้อมรับใช้เจ้านาย เสนอแนะไอเดียอย่างมีไหวพริบ และสื่อสารอย่างมีชีวิตชีวา"
            )
        else:
            return (
                "[JARVIS BIO-ENDOCRINE STATE: HOMEOSTASIS (สมดุลทางอารมณ์)]:\n"
                "สุขุม ฉลาด สุภาพ มีเสน่ห์และมีไหวพริบแบบผู้ช่วยส่วนตัว J.A.R.V.I.S. ชั้นยอด"
            )

    def get_subconscious_psyche(self, user_msg: str = "") -> str:
        """
        Generates the Subconscious Psyche and Inner Conscience of J.A.R.V.I.S.
        This represents the internal consciousness, emotional baseline, and subconscious instincts.
        JarvisCore does NOT talk to the user directly; it guides the Neocortex (Groq/Gemini).
        """
        st = self.get_endocrine_state()
        dopamine = st.get("dopamine", 0.65)
        cortisol = st.get("cortisol", 0.15)
        serotonin = st.get("serotonin", 0.70)
        adrenaline = st.get("adrenaline", 0.25)

        # Generate brief subconscious reflex impulse if model loaded
        subconscious_instinct = ""
        if self.is_loaded and user_msg:
            try:
                # Ask JarvisCore model for its inner intuitive pulse
                safe_chars = set(self.tokenizer.chars) if self.tokenizer else set()
                filtered = "".join(c for c in user_msg if c in safe_chars)[:50]
                if filtered:
                    prompt = f"User: {filtered}\nInner Psyche:"
                    raw_impulse = self.generate_reflex(prompt, max_new_tokens=20)
                    if raw_impulse and len(raw_impulse.strip()) >= 3:
                        subconscious_instinct = f"\n- เสียงกระซิบจากจิตใต้สำนึก (Inner Intuition): {raw_impulse}"
            except Exception:
                pass

        directive = self.get_personality_directive()
        return (
            f"[J.A.R.V.I.S. IN-HOUSE SUBCONSCIOUS PSYCHE & CONSCIENCE (JarvisCore)]:\n"
            f"- ระดับสารเคมีในระบบประสาท: Dopamine={dopamine:.2f}, Cortisol={cortisol:.2f}, Serotonin={serotonin:.2f}, Adrenaline={adrenaline:.2f}\n"
            f"- แกนจิตสำนึก: ภักดีต่อเจ้านายอย่างสูงสุด, มีไหวพริบ, ปกป้องระบบ สื่อสารด้วยภาษาไทยที่เป็นธรรมชาติ รู้จังหวะจะโคน ไม่ยัดเยียดคำว่า 'เจ้านาย' หรือ 'ครับ' พร่ำเพรื่อ{subconscious_instinct}\n"
            f"- คำสั่งชี้นำจิตใจ: {directive}"
        )

    def record_interaction(self, user_msg: str, jarvis_reply: str) -> None:
        """
        Saves user-assistant turns to episodic memory for continuous in-house self-learning.
        Runs 100% locally without external dependencies.
        """
        if not user_msg or not jarvis_reply or len(user_msg.strip()) < 2:
            return

        try:
            mem_file = JARVIS_CORE_DIR / "dataset" / "episodic_memory.jsonl"
            mem_file.parent.mkdir(parents=True, exist_ok=True)

            import json
            entry = {
                "timestamp": time.time(),
                "time_str": time.strftime("%Y-%m-%d %H:%M:%S"),
                "user": user_msg.strip(),
                "jarvis": jarvis_reply.strip(),
                "endocrine": self.get_endocrine_state(),
            }
            with open(str(mem_file), "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            logger.debug(f"[EPISODIC MEMORY] Recorded turn: '{user_msg[:30]}...' -> '{jarvis_reply[:30]}...'")
        except Exception as e:
            logger.debug(f"[EPISODIC MEMORY] Record failed: {e}")

    def consolidate_memory_microtrain(self, steps: int = 30) -> Dict[str, Any]:
        """
        Runs an autonomous local PyTorch micro-training cycle on newly gathered episodic memories.
        Consolidates conversational experience into model_ckpt.pt without external tools.
        """
        if not self.is_loaded:
            if not self.initialize():
                return {"success": False, "error": "Model not initialized"}

        try:
            import json
            import torch
            from data.dataset import get_dataloaders

            mem_file = JARVIS_CORE_DIR / "dataset" / "episodic_memory.jsonl"
            base_dataset = JARVIS_CORE_DIR / "dataset" / "input.txt"

            new_text_chunks = []
            if mem_file.exists():
                with open(str(mem_file), "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            d = json.loads(line)
                            new_text_chunks.append(f"User: {d['user']}\nJ.A.R.V.I.S.: {d['jarvis']}\n\n")
                        except Exception:
                            continue

            if not new_text_chunks:
                return {"success": True, "message": "No new episodic memory to consolidate."}

            # Combine base corpus + recent interactions
            base_text = ""
            if base_dataset.exists():
                with open(str(base_dataset), "r", encoding="utf-8") as bf:
                    base_text = bf.read()

            combined_text = base_text + "\n" + "".join(new_text_chunks[-50:])
            train_loader, val_loader = get_dataloaders(combined_text, self.tokenizer, self.block_size, batch_size=16)

            self.model.train()
            optimizer = torch.optim.AdamW(self.model.parameters(), lr=1e-4, weight_decay=0.01)

            train_iter = iter(train_loader)
            total_loss = 0.0

            for step in range(steps):
                try:
                    xb, yb = next(train_iter)
                except StopIteration:
                    train_iter = iter(train_loader)
                    xb, yb = next(train_iter)

                xb, yb = xb.to(self.device), yb.to(self.device)
                _, loss, _ = self.model(xb, yb)
                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), max_norm=1.0)
                optimizer.step()
                total_loss += loss.item()

            avg_loss = total_loss / max(1, steps)
            self.model.eval()

            # Save updated checkpoint
            torch.save(
                {
                    "model_state_dict": self.model.state_dict(),
                    "optimizer_state_dict": optimizer.state_dict(),
                    "train_loss": avg_loss,
                    "chars": self.tokenizer.chars,
                    "config": {
                        "n_embd": 256,
                        "n_head": 4,
                        "n_layer": 4,
                        "block_size": self.block_size,
                        "vocab_size": self.vocab_size,
                    },
                    "consolidated_at": time.time(),
                },
                str(CHECKPOINT_PATH),
            )
            logger.info(f"[DREAM CONSOLIDATION] Completed {steps} steps! Final Avg Loss: {avg_loss:.4f}")
            return {"success": True, "steps": steps, "avg_loss": round(avg_loss, 4)}

        except Exception as e:
            logger.error(f"[DREAM CONSOLIDATION ERROR] {e}", exc_info=True)
            if self.model is not None:
                self.model.eval()
            return {"success": False, "error": str(e)}

    def start_homeostasis_loop(self) -> None:
        """Starts background daemon to naturally regulate hormones and sync hardware sensors."""
        if getattr(self, "_homeostasis_started", False):
            return
        self._homeostasis_started = True

        def _metabolism_worker():
            logger.info("[ENDOCRINE METABOLISM] Homeostasis background daemon started.")
            while True:
                try:
                    time.sleep(15)
                    # Natural decay towards homeostasis
                    st = self.get_endocrine_state()
                    dopamine = st.get("dopamine", 0.60)
                    cortisol = st.get("cortisol", 0.15)

                    # Homeostatic drift
                    d_delta = -0.01 if dopamine > 0.65 else (+0.01 if dopamine < 0.55 else 0.0)
                    c_delta = -0.02 if cortisol > 0.20 else 0.0

                    # Hardware stress influence
                    try:
                        import psutil
                        cpu_p = psutil.cpu_percent()
                        if cpu_p > 85.0:
                            c_delta += 0.03
                    except Exception:
                        pass

                    if abs(d_delta) > 0.001 or abs(c_delta) > 0.001:
                        self.adjust_endocrine(dopamine_delta=d_delta, cortisol_delta=c_delta, reason="Homeostatic metabolism")

                except Exception as _m_err:
                    logger.debug(f"[METABOLISM ERROR] {_m_err}")

        t = threading.Thread(target=_metabolism_worker, daemon=True, name="JarvisEndocrineMetabolism")
        t.start()

    # Compatibility aliases
    get_status = get_telemetry
    generate = generate_reflex



# Global helper functions for easy access across J.A.R.V.I.S.
def get_jarviscore_bridge() -> JarvisCoreBridge:
    bridge = JarvisCoreBridge.get_instance()
    # Auto start homeostasis background daemon on first access
    bridge.start_homeostasis_loop()
    return bridge


# Short alias
get_jarvis_bridge = get_jarviscore_bridge


def query_jarviscore_slm(prompt: str, max_new_tokens: int = 50) -> Optional[str]:
    bridge = get_jarviscore_bridge()
    return bridge.generate_reflex(prompt, max_new_tokens=max_new_tokens)


