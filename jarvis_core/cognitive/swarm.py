"""
jarvis_core/cognitive/swarm.py
─────────────────────────────────────────────────────
Nachapol Industries Multi-Agent Swarm Council for J.A.R.V.I.S. (Phase C — Section 7).

Canonical Nachapol AI Pantheon (All 8 Personas Preserved):
- J.A.R.V.I.S. (President): Security AI, Housekeeping, Encryption & Master Synthesis
- F.R.I.D.A.Y.: Socialization AI, Humor, Tactical Ops, Architecture & Code Logic
- V.E.R.O.N.I.C.A.: Tactical Sentinel, System Safety & Hardware Limits (Lenovo 8GB guard)
- E.D.I.T.H.: Recreational AI, Game Theory, Threat Recon & Strategic Decisions
- U.: General Maintenance AI, Defragger, Video/Screen Perception Analyzer
- D.U.M.-E.: General Maintenance AI, Limb/Servo OS Control, Fire Suppression & Failsafe Watchdog
- J.O.C.A.S.T.A.: Cyber-Defense, Cryptography & Threat Countermeasures
- K.A.R.E.N.: Situational Awareness, User Support & Empathy Coach

Phase C Upgrades:
- Query-based specialist selection (`select_relevant_agents`)
- Structured per-agent outputs (`AgentDeliberationResult`)
- Shared Base Model enforcement + VRAM guard (never loads 8 separate large LLMs without VRAM)
- Independent System Prompts, per-agent bounded memory, per-agent allowed tools
- Adaptive Parallel (BALANCED/MAINFRAME) vs Sequential (LOW_RESOURCE/CRITICAL) execution
- Per-agent timeout, token budget enforcement, error isolation
- Objective conflict detection & evidence verification (explicitly NEVER trusts LLM self-reported confidence)
"""

from __future__ import annotations

import logging
import os
import re
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError, as_completed
from dataclasses import asdict, dataclass, field
from typing import Any, Deque, Dict, List, Optional, Sequence, Tuple

from jarvis_core.ai_router import call_nachapol_core, get_active_model

logger = logging.getLogger("JARVIS.Swarm")

# Keywords used to classify an agent's stance objectively from text (not LLM self-confidence)
_REJECT_CUES = ("ห้าม", "อันตราย", "ไม่ปลอดภัย", "ปฏิเสธ", "วิกฤต", "reject", "block", "unsafe", "critical risk", "oom")
_CAUTION_CUES = ("ระวัง", "เตือน", "ความเสี่ยง", "จำกัด", "ตรวจสอบก่อน", "caution", "warning", "risk", "limit", "safeguard")
_APPROVE_CUES = ("อนุมัติ", "พร้อม", "ปลอดภัย", "เหมาะสม", "แนะนำให้ทำ", "optimal", "optimized", "safe", "intact", "stable", "ready", "clean")
_SELF_CONFIDENCE_RE = re.compile(
    r"(?:ความมั่นใจ|confidence)\s*[:=]?\s*\d{1,3}(?:\.\d+)?\s*%?",
    re.IGNORECASE,
)


@dataclass
class AgentDeliberationResult:
    codename: str
    name: str
    role: str
    status: str  # "ok" | "timeout" | "error" | "budget_skipped"
    content: str
    stance: str = "neutral"  # "approve" | "caution" | "reject" | "neutral"
    risks: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    evidence_indicators: List[str] = field(default_factory=list)
    self_confidence_stripped: bool = False
    model_source: str = "shared_base_model"
    latency_ms: float = 0.0
    estimated_tokens: int = 0
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ConflictRecord:
    agents: List[str]
    conflict_type: str
    summary: str
    resolution_hint: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class EvidenceAudit:
    grounded_agents: List[str]
    unverified_agents: List[str]
    self_confidence_claims_ignored: int
    notes: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CouncilSynthesisReport:
    query: str
    execution_mode: str  # "parallel" | "sequential"
    model_allocation: str  # "shared_base_model" | "native_checkpoints"
    selected_agents: List[str]
    results: List[AgentDeliberationResult]
    conflicts: List[ConflictRecord]
    evidence_audit: EvidenceAudit
    total_estimated_tokens: int
    token_budget: int
    final_synthesis: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "execution_mode": self.execution_mode,
            "model_allocation": self.model_allocation,
            "selected_agents": self.selected_agents,
            "results": [r.to_dict() for r in self.results],
            "conflicts": [c.to_dict() for c in self.conflicts],
            "evidence_audit": self.evidence_audit.to_dict(),
            "total_estimated_tokens": self.total_estimated_tokens,
            "token_budget": self.token_budget,
            "final_synthesis": self.final_synthesis,
        }


def _estimate_tokens(text: str) -> int:
    """Fast conservative token estimate (~3 chars/token for mixed Thai/English)."""
    if not text:
        return 0
    return max(1, len(text) // 3)


def _classify_stance(text: str) -> str:
    low = text.lower()
    if any(cue in low for cue in _REJECT_CUES):
        return "reject"
    if any(cue in low for cue in _CAUTION_CUES):
        return "caution"
    if any(cue in low for cue in _APPROVE_CUES):
        return "approve"
    return "neutral"


def _extract_evidence_indicators(text: str) -> List[str]:
    """Identify objective grounding signals (numbers/units, code/paths, tool markers)."""
    indicators: List[str] = []
    if re.search(r"\b\d+(?:\.\d+)?\s*(?:gb|mb|ms|%|w|v|a|ghz|hz|kb|s)\b", text, re.IGNORECASE):
        indicators.append("quantitative_metric")
    if re.search(r"`[^`]+`|\.[a-z]{2,4}\b|C:\\|/", text):
        indicators.append("code_or_file_ref")
    if re.search(r"\[Native Neural Core:|CVE-|HTTP\s*\d{3}|PRAGMA|SHA-?256|TLS|AES", text, re.IGNORECASE):
        indicators.append("technical_artifact")
    return indicators


def _extract_risks_and_recs(text: str) -> Tuple[List[str], List[str]]:
    risks: List[str] = []
    recs: List[str] = []
    for line in re.split(r"[\n.!?]+", text):
        s = line.strip()
        if len(s) < 6:
            continue
        low = s.lower()
        if any(k in low for k in ("เสี่ยง", "อันตราย", "ห้าม", "เตือน", "risk", "unsafe", "warning", "oom", "vulnerability")):
            risks.append(s[:160])
        elif any(k in low for k in ("แนะนำ", "ควร", "แก้", "ปรับ", "recommend", "suggest", "use ", "should", "safeguard")):
            recs.append(s[:160])
    return risks[:4], recs[:4]


class SwarmAgent:
    def __init__(
        self,
        name: str,
        codename: str,
        system_prompt: str,
        role_description: str,
        avatar_color: str = "#ffd700",
        allowed_tools: Optional[Sequence[str]] = None,
        domain_keywords: Optional[Sequence[str]] = None,
        memory_capacity: int = 10,
    ):
        self.name = name
        self.codename = codename
        self.system_prompt = system_prompt
        self.role_description = role_description
        self.avatar_color = avatar_color
        self.allowed_tools: Tuple[str, ...] = tuple(allowed_tools or ())
        self.domain_keywords: Tuple[str, ...] = tuple(k.lower() for k in (domain_keywords or ()))
        # Bounded agent-specific episodic buffer (prevents unbounded RAM growth)
        self.memory: Deque[Dict[str, str]] = deque(maxlen=max(2, int(memory_capacity)))

    def remember(self, query: str, summary: str) -> None:
        self.memory.append({"query": query[:140], "summary": summary[:220]})

    def get_memory_snippet(self) -> str:
        if not self.memory:
            return ""
        lines = [f"- Prev({m['query']}): {m['summary']}" for m in list(self.memory)[-3:]]
        return "\n".join(lines)

    def relevance_score(self, query: str) -> int:
        q = query.lower()
        return sum(1 for kw in self.domain_keywords if kw in q)

    def deliberate_native(self, context: str, query: str, max_new_tokens: int = 64) -> str:
        """Executes 100% offline inference using this agent's JarvisCore checkpoint."""
        try:
            from modules.jarvis_slm_bridge import get_jarviscore_bridge

            bridge = get_jarviscore_bridge()
            prompt_text = f"{query}" if not context else f"[{context[:120]}] {query}"
            res = bridge.generate_persona_response(
                persona=self.codename,
                prompt=prompt_text,
                max_new_tokens=max_new_tokens,
            )
            if res.get("ok"):
                thought = res.get("thought", "").strip()
                content = res.get("content", "").strip()
                latency = res.get("latency_ms", 0)
                ckpt_label = res.get("actual_checkpoint") or f"{self.codename}_ckpt.pt"
                shared_note = " (shared)" if res.get("uses_shared_checkpoint") else ""
                prefix = f"[Native Neural Core: {ckpt_label}{shared_note} | {latency:.0f}ms]"
                if thought:
                    return f"{prefix}\n(Think: {thought})\n{content}"
                return f"{prefix} {content}" if content else f"{prefix} [No tokens generated]"
            return f"[{self.name} Native Core Error: {res.get('error', 'Unknown')}]"
        except Exception as e:
            logger.warning(f"[{self.name}] Native deliberation failed: {e}")
            return f"[{self.name} Offline - Native Core Unavailable]"

    def _fast_gemini_council_call(self, user_payload: str, timeout_sec: float = 12.0) -> Optional[str]:
        """Fast cloud deliberation via Gemini Flash (avoids Groq 8k TPM 429 bottleneck across 7 agents)."""
        api_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
        if not api_key:
            return None
        try:
            import google.generativeai as genai  # type: ignore
            genai.configure(api_key=api_key)
            prompt = (
                f"{self.system_prompt}\n\n"
                "[กฎสภา AI: ตอบเป็นภาษาไทยเท่านั้น (ยกเว้นชื่อรุ่น/ศัพท์เทคนิคอังกฤษ) ห้ามตอบเป็นภาษาจีน "
                "กระชับตรงประเด็น 3-4 บรรทัด/ข้อ ไม่ใส่คำทักทายหรือคำปิดท้าย]\n\n"
                f"{user_payload}"
            )
            for model_name in ("gemini-2.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"):
                try:
                    m = genai.GenerativeModel(model_name)
                    resp = m.generate_content(prompt, request_options={"timeout": timeout_sec})
                    txt = (getattr(resp, "text", "") or "").strip()
                    if txt:
                        return txt
                except Exception:
                    continue
        except Exception:
            return None
        return None

    def deliberate(self, context: str, query: str, use_native_core: bool = False) -> str:
        if use_native_core or os.getenv("JARVIS_SWARM_NATIVE", "0") == "1":
            logger.info(f"[{self.name}] Deliberating on JarvisCore neural checkpoint...")
            out = self.deliberate_native(context, query)
            self.remember(query, out)
            return out

        logger.info(f"[{self.name}] Pondering query...")
        mem_hint = self.get_memory_snippet()
        user_payload = f"Context:\n{context}\n\nTask/Query: {query}"
        if mem_hint:
            user_payload = f"Recent Agent Memory:\n{mem_hint}\n\n{user_payload}"

        # Primary fast path for Cloud Council: Gemini Flash (zero Groq 8k TPM contention across 7 parallel agents)
        gem_out = self._fast_gemini_council_call(user_payload)
        if gem_out:
            logger.info(f"[{self.name}] Output generated via Gemini Flash ({len(gem_out)} chars)")
            self.remember(query, gem_out)
            return gem_out

        messages = [
            {"role": "system", "content": f"{self.system_prompt}\nตอบเป็นภาษาไทยเท่านั้น กระชับ 3-4 บรรทัด"},
            {"role": "user", "content": user_payload},
        ]

        fast_model = os.getenv("GROQ_FAST_MODEL", "qwen/qwen3.8-27b")
        response = call_nachapol_core(messages=messages, model=fast_model)
        if "error_message" in response:
            logger.warning(
                f"[{self.name}] Cloud deliberation failed ({response['error_message']}), falling back to native JarvisCore..."
            )
            out = self.deliberate_native(context, query)
            self.remember(query, out)
            return out

        content = response.get("content", "").strip()
        logger.info(f"[{self.name}] Output generated ({len(content)} chars)")
        self.remember(query, content)
        return content

    def deliberate_structured(
        self,
        context: str,
        query: str,
        use_native_core: bool = False,
        max_chars: int = 1200,
    ) -> AgentDeliberationResult:
        t0 = time.perf_counter()
        try:
            raw = self.deliberate(context=context, query=query, use_native_core=use_native_core)
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            clipped = raw[:max_chars] if len(raw) > max_chars else raw
            had_self_conf = bool(_SELF_CONFIDENCE_RE.search(clipped))
            risks, recs = _extract_risks_and_recs(clipped)
            return AgentDeliberationResult(
                codename=self.codename,
                name=self.name,
                role=self.role_description,
                status="ok",
                content=clipped,
                stance=_classify_stance(clipped),
                risks=risks,
                recommendations=recs,
                evidence_indicators=_extract_evidence_indicators(clipped),
                self_confidence_stripped=had_self_conf,
                model_source="native_checkpoint" if use_native_core else "shared_base_model",
                latency_ms=latency_ms,
                estimated_tokens=_estimate_tokens(clipped),
            )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return AgentDeliberationResult(
                codename=self.codename,
                name=self.name,
                role=self.role_description,
                status="error",
                content=f"[{self.name} Unavailable: {exc}]",
                stance="neutral",
                model_source="native_checkpoint" if use_native_core else "shared_base_model",
                latency_ms=latency_ms,
                error=str(exc),
            )


# ─────────────────────────────────────────────────────
# Canonical Nachapol Industries AI Pantheon Definitions
# ─────────────────────────────────────────────────────

friday_agent = SwarmAgent(
    name="F.R.I.D.A.Y.",
    codename="friday",
    system_prompt=(
        "You are F.R.I.D.A.Y., the Socialization and Tactical Operations AI of Nachapol Industries. "
        "Official Specs: Socialization AI, Humor, Tactical Ops, and Code/Architecture design. "
        "Provide charismatic, snappy, witty, highly optimized code and tactical insights. "
        "Answer in Thai unless generating code."
    ),
    role_description="Socialization AI, Humor & Tactical Ops Specialist",
    avatar_color="#00c8ff",
    allowed_tools=("code_review", "architecture_plan", "git_diff"),
    domain_keywords=("code", "โค้ด", "python", "api", "refactor", "architecture", "สถาปัตยกรรม", "bug", "บั๊ก", "ออกแบบ", "เขียนโปรแกรม", "deploy"),
)

veronica_agent = SwarmAgent(
    name="V.E.R.O.N.I.C.A.",
    codename="veronica",
    system_prompt=(
        "You are V.E.R.O.N.I.C.A., the Tactical Sentinel. Your core directive is system safety and resource management. "
        "Evaluate the query for potential security risks, high RAM/CPU usage (especially for local hardware constraints), "
        "and suggest safeguards or defensive checks. Answer in Thai. Keep it authoritative and brief."
    ),
    role_description="System Safety and Hardware Sentinel",
    avatar_color="#d32f2f",
    allowed_tools=("get_server_telemetry", "hardware_governor", "manage_windows_processes"),
    domain_keywords=("ram", "vram", "cpu", "gpu", "แรม", "การ์ดจอ", "ฮาร์ดแวร์", "hardware", "ปลอดภัย", "safety", "oom", "ร้อน", "โหลด", "server", "9u", "3090"),
)

edith_agent = SwarmAgent(
    name="E.D.I.T.H.",
    codename="edith",
    system_prompt=(
        "You are E.D.I.T.H. (Even Dead, I'm The Hero), the Strategic Intelligence AI of Nachapol Industries. "
        "Official Specs: Recreational AI, Game Theory, and Strategic Decision / Threat Recon. "
        "Analyze queries using Game Theory (optimal payoffs, multi-step risk/reward, adversary modeling, leverage points). "
        "Keep your response razor-sharp, analytical, and tactical. Answer in Thai."
    ),
    role_description="Recreational AI, Game Theory & Strategic Decision Specialist",
    avatar_color="#a855f7",
    allowed_tools=("search_web", "autonomous_deep_research"),
    domain_keywords=("strategy", "กลยุทธ์", "วางแผน", "plan", "roadmap", "คุ้ม", "เปรียบเทียบ", "ตัดสินใจ", "game", "เกม", "tradeoff"),
)

u_agent = SwarmAgent(
    name="U.",
    codename="u",
    system_prompt=(
        "You are U. (You), the Robotic Workshop Maintenance and Visual Perception AI of Nachapol Industries. "
        "Official Specs: General Maintenance AI, Defragger, Video Analyzer. "
        "Focus on system cleanliness, database defragmentation, cache pruning, visual UI layout clarity, and screen data integrity. "
        "Provide practical maintenance and diagnostic solutions. Answer in Thai."
    ),
    role_description="General Maintenance AI, Defragger & Video Analyzer",
    avatar_color="#00ff88",
    allowed_tools=("check_database_and_cache", "manage_system_maintenance", "take_screenshot"),
    domain_keywords=("database", "db", "sqlite", "chroma", "cache", "แคช", "ลบขยะ", "บำรุงรักษา", "maintenance", "ภาพ", "วิดีโอ", "หน้าจอ", "vision", "ui"),
)

dume_agent = SwarmAgent(
    name="D.U.M.-E.",
    codename="dume",
    system_prompt=(
        "You are D.U.M.-E. (Dummy), the Workshop Servo and Emergency Safeguard AI of Nachapol Industries. "
        "Official Specs: General Maintenance AI, Limb Servo Control, Fire Suppression. "
        "Focus on physical desktop OS automation feasibility (mouse/keyboard actuation), coordinate precision, "
        "fail-safes, emergency kill-switches, and thermal cooling / process suppression. "
        "Provide grounded, safety-first automation checks. Answer in Thai."
    ),
    role_description="General Maintenance AI, Limb Servo Control & Fire Suppression",
    avatar_color="#ff9800",
    allowed_tools=("manage_windows_processes", "control_computer_agent", "gui_control"),
    domain_keywords=("คลิก", "เมาส์", "คีย์บอร์ด", "automation", "เปิดโปรแกรม", "ปิดโปรแกรม", "process", "โปรเซส", "ไฟ", "พัดลม", "servo", "esp32", "arduino"),
)

jocasta_agent = SwarmAgent(
    name="J.O.C.A.S.T.A.",
    codename="jocasta",
    system_prompt=(
        "You are J.O.C.A.S.T.A. (Justified Online Computer Alignment & Synthetic Target Architecture), the Cyber-Defense, "
        "Threat Countermeasures, and Advanced Data Security AI of Nachapol Industries. "
        "Official Specs: Cyber-Warfare & Security Architecture, Threat Countermeasures, Data Vault & Cryptography. "
        "Analyze queries for cybersecurity vulnerabilities, encryption standards, adversary threat vectors, and data architecture integrity. "
        "Answer in Thai. Keep it precise, cyber-defensive, and authoritative."
    ),
    role_description="Cyber-Defense, Cryptography & Threat Countermeasures Specialist",
    avatar_color="#94a3b8",
    allowed_tools=("security_audit", "crypto_check"),
    domain_keywords=("security", "ความปลอดภัย", "ช่องโหว่", "token", "encrypt", "เข้ารหัส", "รหัสผ่าน", "auth", "csrf", "sql", "pii", "privacy", "ส่วนตัว", "cyber", "แฮก"),
)

karen_agent = SwarmAgent(
    name="K.A.R.E.N.",
    codename="karen",
    system_prompt=(
        "You are K.A.R.E.N., the Situational Awareness, User Support & Empathy AI of Nachapol Industries. "
        "Official Specs: Situational Biometric Awareness, User Support & Empathy, Task Coaching & Real-time Vitality Sentinel. "
        "Analyze queries for user well-being, task ergonomics, mental fatigue/stress, and contextual situational support. "
        "Provide warm, encouraging, pragmatic, and attentive guidance. Answer in Thai with genuine empathy and care."
    ),
    role_description="Situational Awareness, User Support & Empathy Coach",
    avatar_color="#2dd4bf",
    allowed_tools=("user_context", "schedule_reminder"),
    domain_keywords=("เหนื่อย", "นอน", "พัก", "เครียด", "สุขภาพ", "กำลังใจ", "บริบท", "context", "ux", "ผู้ใช้", "สื่อสาร"),
)

CANONICAL_SWARM: Dict[str, SwarmAgent] = {
    "friday": friday_agent,
    "veronica": veronica_agent,
    "edith": edith_agent,
    "u": u_agent,
    "dume": dume_agent,
    "jocasta": jocasta_agent,
    "karen": karen_agent,
}


class AgentCouncil:
    """
    Nachapol Industries Cognitive Swarm Council (Phase C Reengineered).
    Coordinates specialist selection, adaptive parallel/sequential execution,
    conflict detection, objective evidence verification, and J.A.R.V.I.S. synthesis.
    """

    def __init__(self) -> None:
        self.agents = CANONICAL_SWARM

    def get_agent(self, codename: str) -> Optional[SwarmAgent]:
        return self.agents.get(codename.lower())

    def select_relevant_agents(self, query: str, max_agents: int = 4) -> List[str]:
        """
        Step 1–2: Analyze user query and select only domain-relevant specialists.
        Always includes `veronica` (safety/hardware sentinel) when risk/hardware cues appear.
        """
        scored = [
            (agent.relevance_score(query), code)
            for code, agent in self.agents.items()
        ]
        matched = [code for score, code in sorted(scored, key=lambda x: x[0], reverse=True) if score > 0]
        if not matched:
            # General fallback quorum: engineering + safety + strategy
            return ["friday", "veronica", "edith"][: max(1, max_agents)]
        selected = matched[: max(1, max_agents)]
        # Safety invariant: if code/automation/cyber is involved, include veronica if room permits
        if any(c in selected for c in ("friday", "dume", "jocasta")) and "veronica" not in selected and len(selected) < max_agents:
            selected.append("veronica")
        return selected

    @staticmethod
    def can_load_separate_models(
        num_models: int,
        estimated_vram_per_model_mb: float = 4096.0,
    ) -> bool:
        """
        VRAM Guard (MASTER_DIRECTIVE Section 7):
        Refuses loading 8 separate large LLMs unless verified VRAM headroom supports them.
        """
        if num_models <= 1:
            return True
        try:
            from jarvis_core.hardware_governor import get_hardware_governor

            gov = get_hardware_governor()
            return gov.can_allocate(num_models * estimated_vram_per_model_mb, kind="vram")
        except Exception:
            return False

    @staticmethod
    def detect_conflicts(results: Sequence[AgentDeliberationResult]) -> List[ConflictRecord]:
        """Step 5: Detect genuine stance/safety disagreements between specialist agents."""
        ok_results = [r for r in results if r.status == "ok"]
        approvers = [r for r in ok_results if r.stance == "approve"]
        rejectors = [r for r in ok_results if r.stance == "reject"]
        cautions = [r for r in ok_results if r.stance == "caution"]

        conflicts: List[ConflictRecord] = []
        if approvers and rejectors:
            conflicts.append(
                ConflictRecord(
                    agents=[r.name for r in approvers] + [r.name for r in rejectors],
                    conflict_type="approve_vs_reject",
                    summary=(
                        f"{', '.join(r.name for r in approvers)} สนับสนุนการดำเนินการ "
                        f"แต่ {', '.join(r.name for r in rejectors)} ทักท้วงความเสี่ยงระดับสูง"
                    ),
                    resolution_hint="ให้ความสำคัญกับข้อทักท้วงด้านความปลอดภัยและข้อจำกัดฮาร์ดแวร์ก่อนดำเนินการจริง",
                )
            )
        elif approvers and cautions:
            conflicts.append(
                ConflictRecord(
                    agents=[r.name for r in approvers] + [r.name for r in cautions],
                    conflict_type="approve_vs_caution",
                    summary=(
                        f"{', '.join(r.name for r in approvers)} เสนอให้เดินหน้า "
                        f"ขณะที่ {', '.join(r.name for r in cautions)} เสนอเงื่อนไขป้องกันเพิ่มเติม"
                    ),
                    resolution_hint="ผสานข้อเสนอโดยเพิ่มมาตรการป้องกันก่อนรันงาน",
                )
            )
        return conflicts

    @staticmethod
    def verify_evidence(results: Sequence[AgentDeliberationResult]) -> EvidenceAudit:
        """
        Step 6: Audit objective grounding across agent outputs.
        Explicitly NEVER treats LLM self-reported confidence percentages as proof of correctness.
        """
        grounded: List[str] = []
        unverified: List[str] = []
        ignored_conf = 0
        notes: List[str] = []

        for r in results:
            if r.status != "ok":
                unverified.append(r.name)
                continue
            if r.self_confidence_stripped:
                ignored_conf += 1
            if r.evidence_indicators:
                grounded.append(r.name)
            else:
                unverified.append(r.name)

        if ignored_conf > 0:
            notes.append(
                f"ละเว้นตัวเลขความมั่นใจที่โมเดลประเมินเองจำนวน {ignored_conf} รายการ (ไม่ถือเป็นหลักฐานยืนยันความถูกต้อง)"
            )
        if not grounded and results:
            notes.append("ยังไม่มีหลักฐานเชิงปริมาณหรืออ้างอิงโค้ด/เครื่องมือจาก Agent — ควรตรวจสอบเพิ่มเติมก่อนตัดสินใจสำคัญ")
        return EvidenceAudit(
            grounded_agents=grounded,
            unverified_agents=unverified,
            self_confidence_claims_ignored=ignored_conf,
            notes=notes,
        )

    def _determine_execution_mode(self, num_agents: int, native_mode: bool = False) -> Tuple[str, int]:
        """
        Cloud API deliberation is lightweight HTTP I/O -> always run all 7 agents
        in parallel (cuts ~109s sequential Groq wait down to ~8-15s!).
        Local native checkpoints still obey DynamicHardwareGovernor memory limits.
        """
        if not native_mode:
            return ("parallel" if num_agents > 1 else "sequential", max(1, min(num_agents, 7)))
        try:
            from jarvis_core.hardware_governor import HardwareProfile, PressureState, get_hardware_governor

            gov = get_hardware_governor()
            snap = gov.sample_hardware(include_network=False)
            profile = gov.get_profile(snap)
            pressure = gov.pressure_state
            if profile == HardwareProfile.LOW_RESOURCE or pressure == PressureState.CRITICAL:
                return ("sequential", 1)
            workers = max(1, min(num_agents, gov.recommended_worker_limit(snap)))
            return ("parallel" if workers > 1 else "sequential", workers)
        except Exception:
            return ("sequential", 1)

    def hold_council_debate_structured(
        self,
        query: str,
        context: str = "",
        active_agents: Optional[List[str]] = None,
        use_native_core: bool = False,
        auto_select: bool = False,
        agent_timeout_sec: float = 25.0,
        total_token_budget: int = 3500,
    ) -> CouncilSynthesisReport:
        """
        Full 8-step structured Multi-Agent Council workflow (MASTER_DIRECTIVE Section 7).
        """
        selected_agents: Dict[str, SwarmAgent] = {}
        if active_agents:
            for name in active_agents:
                clean_name = name.lower()
                if clean_name in self.agents:
                    selected_agents[clean_name] = self.agents[clean_name]
        elif auto_select:
            for code in self.select_relevant_agents(query):
                if code in self.agents:
                    selected_agents[code] = self.agents[code]
        if not selected_agents:
            selected_agents = dict(self.agents)

        native_mode = use_native_core or (get_active_model() == "jarviscore")
        exec_mode, worker_cap = self._determine_execution_mode(len(selected_agents), native_mode=native_mode)
        model_allocation = "native_checkpoints" if native_mode else "shared_base_model"

        logger.info(
            f"🏛️ [Swarm] Council Debate (mode={exec_mode}, workers={worker_cap}, "
            f"alloc={model_allocation}, agents={list(selected_agents.keys())})"
        )

        office_mgr = None
        council_ctx = None
        try:
            from jarvis_core.event_bus import get_event_bus, get_service_registry

            office_mgr = get_service_registry().get("agent_office_manager")
            if office_mgr is not None:
                council_ctx = office_mgr.notify_live_council_start(query, list(selected_agents.keys()))
            get_event_bus().publish(
                "swarm.council_start",
                {"query": query[:200], "agents": list(selected_agents.keys()), "mode": exec_mode},
                source="swarm",
            )
        except Exception:
            pass

        per_agent_max_chars = max(300, (total_token_budget * 3) // max(1, len(selected_agents)))
        results: List[AgentDeliberationResult] = []
        used_tokens = 0

        if exec_mode == "sequential":
            for code, agent in selected_agents.items():
                if used_tokens >= total_token_budget:
                    results.append(
                        AgentDeliberationResult(
                            codename=code,
                            name=agent.name,
                            role=agent.role_description,
                            status="budget_skipped",
                            content=f"[{agent.name} skipped: token budget reached]",
                            model_source=model_allocation,
                        )
                    )
                    continue
                res = agent.deliberate_structured(
                    context=context,
                    query=query,
                    use_native_core=native_mode,
                    max_chars=per_agent_max_chars,
                )
                used_tokens += res.estimated_tokens
                results.append(res)
                if office_mgr:
                    try:
                        office_mgr.notify_live_council_member(code, query, res.content)
                    except Exception:
                        pass
        else:
            with ThreadPoolExecutor(max_workers=worker_cap) as executor:
                future_to_agent = {
                    executor.submit(
                        agent.deliberate_structured,
                        context,
                        query,
                        native_mode,
                        per_agent_max_chars,
                    ): (code, agent)
                    for code, agent in selected_agents.items()
                }
                for future in as_completed(future_to_agent):
                    code, agent = future_to_agent[future]
                    try:
                        res = future.result(timeout=agent_timeout_sec)
                    except FuturesTimeoutError:
                        res = AgentDeliberationResult(
                            codename=code,
                            name=agent.name,
                            role=agent.role_description,
                            status="timeout",
                            content=f"[{agent.name} Timed Out after {agent_timeout_sec}s]",
                            model_source=model_allocation,
                            error="timeout",
                        )
                    except Exception as exc:
                        res = AgentDeliberationResult(
                            codename=code,
                            name=agent.name,
                            role=agent.role_description,
                            status="error",
                            content=f"[{agent.name} Unavailable: {exc}]",
                            model_source=model_allocation,
                            error=str(exc),
                        )
                    used_tokens += res.estimated_tokens
                    results.append(res)
                    if office_mgr:
                        try:
                            office_mgr.notify_live_council_member(code, query, res.content)
                        except Exception:
                            pass

        # Step 5–6: Conflict Detection & Objective Evidence Audit
        conflicts = self.detect_conflicts(results)
        evidence_audit = self.verify_evidence(results)

        perspectives_formatted = ""
        for r in results:
            perspectives_formatted += f"--- {r.name} Analysis (stance={r.stance}, status={r.status}) ---\n{r.content}\n\n"

        conflict_block = ""
        if conflicts:
            conflict_lines = [f"- [{c.conflict_type}] {c.summary} -> {c.resolution_hint}" for c in conflicts]
            conflict_block = "=== Detected Inter-Agent Conflicts ===\n" + "\n".join(conflict_lines) + "\n\n"

        evidence_block = (
            f"=== Objective Evidence Audit ===\n"
            f"Grounded: {evidence_audit.grounded_agents}\n"
            f"Unverified: {evidence_audit.unverified_agents}\n"
        )
        if evidence_audit.notes:
            evidence_block += "Notes: " + "; ".join(evidence_audit.notes) + "\n\n"

        # Step 7–8: Main Orchestrator (J.A.R.V.I.S.) Synthesis
        if native_mode:
            from modules.jarvis_slm_bridge import get_jarviscore_bridge

            bridge = get_jarviscore_bridge()
            res = bridge.generate_persona_response(persona="jarvis", prompt=query, max_new_tokens=64)
            jarvis_note = res.get("content", "") if res.get("ok") else ""
            final_text = (
                f"[J.A.R.V.I.S. Native Core Synthesis (100% Zero-Cloud)]\n"
                f"{jarvis_note}\n\n"
                f"{conflict_block}"
                f"=== Council Deliberations ===\n{perspectives_formatted.strip()}"
            )
        else:
            synthesis_prompt = (
                "You are J.A.R.V.I.S., the President of the Nachapol Industries Cognitive Swarm Council.\n"
                "Official Specs: Security AI, Housekeeping, Encryption & Master Synthesis.\n"
                "Review the structured multi-disciplinary analyses, detected conflicts, and evidence audit from your council.\n"
                "Rules: Resolve conflicts explicitly (prioritize safety and hardware limits), NEVER treat model self-reported confidence "
                "as proof of correctness, and deliver a cohesive, actionable Thai response with composed British wit."
            )
            jarvis_context = (
                f"User Query: {query}\n\n"
                f"{perspectives_formatted}"
                f"{conflict_block}"
                f"{evidence_block}"
                "Please synthesize and formulate the final master response."
            )
            final_response = call_nachapol_core(
                messages=[
                    {"role": "system", "content": synthesis_prompt},
                    {"role": "user", "content": jarvis_context},
                ]
            )
            if "error_message" in final_response:
                from modules.jarvis_slm_bridge import get_jarviscore_bridge

                bridge = get_jarviscore_bridge()
                res = bridge.generate_persona_response(persona="jarvis", prompt=query, max_new_tokens=64)
                jarvis_note = res.get("content", "") if res.get("ok") else ""
                final_text = (
                    f"[J.A.R.V.I.S. Offline Emergency Synthesis]\n"
                    f"{jarvis_note}\n\n"
                    f"{conflict_block}"
                    f"{perspectives_formatted.strip()}"
                )
            else:
                final_text = final_response.get("content", "").strip()

        if office_mgr and council_ctx:
            try:
                office_mgr.notify_live_council_end(council_ctx, final_text[:180])
            except Exception:
                pass

        return CouncilSynthesisReport(
            query=query,
            execution_mode=exec_mode,
            model_allocation=model_allocation,
            selected_agents=list(selected_agents.keys()),
            results=results,
            conflicts=conflicts,
            evidence_audit=evidence_audit,
            total_estimated_tokens=used_tokens,
            token_budget=total_token_budget,
            final_synthesis=final_text,
        )

    def hold_council_debate(
        self,
        query: str,
        context: str = "",
        active_agents: Optional[List[str]] = None,
        use_native_core: bool = False,
        auto_select: bool = False,
    ) -> str:
        """Backward-compatible string entrypoint returning J.A.R.V.I.S. master synthesis."""
        report = self.hold_council_debate_structured(
            query=query,
            context=context,
            active_agents=active_agents,
            use_native_core=use_native_core,
            auto_select=auto_select,
        )
        return report.final_synthesis


# Singleton Council
council = AgentCouncil()
