# J.A.R.V.I.S. MAINFRAME — DEVELOPMENT PROGRESS

**สถานะปัจจุบัน:** ✅ **เสร็จสิ้นครบทุกเฟส `Phase A → Phase G` ตาม `MASTER_DIRECTIVE.md` (ไม่ได้ Push / Deploy โดยไม่ได้รับอนุญาต)**  
**วันที่อัปเดตล่าสุด:** 2026-12-16 (UTC+7)  
**เอกสารอ้างอิง:** `CODE_AUDIT.md`, `docs/ARCHITECTURE.md`, `docs/SECURITY.md`, `docs/MIGRATION_GUIDE.md`, `benchmarks/latest_benchmark.json`

---

## 1. ไฟล์ที่ตรวจสอบแล้ว (Audited Files by Batch)

ตรวจสอบครบทั้ง Repository (`291` ไฟล์ Python รวม `85,382` บรรทัด + สคริปต์ `.bat`/`.ps1`/`.js` + ไฟล์กำหนดค่า + เอกสารโครงสร้าง) โดยแบ่งเป็น 4 Batch เพื่อประหยัด Context Window:

### Batch 0 — Directives, Configuration & Build Pipeline
- `MASTER_DIRECTIVE.md`, `FUTURE_HARDWARE_ROADMAP.md`, `README.md`
- `requirements.txt`, `.env.example`, `.gitignore`, `pytest.ini`, `pyrightconfig.json`, `.flake8`
- `run_jarvis.bat`, `.github/workflows/ci.yml`

### Batch 1 — Mainframe Core, Watchdog, Cognitive Router & Advanced Subsystem
- `jarvis.py` (`12,894` บรรทัด — โครงสร้าง AST ทั้งหมด 259 top-level definitions, Lifecycle, LangGraph, Flask Middleware, Dynamic Tool Factory, Guardrails, Home Assistant, OS Planner, Endpoints)
- `jarvis_watchdog.py`, `dynamic_island.py`
- `jarvis_core/` (`38` ไฟล์): `config.py`, `database.py`, `state.py`, `boot.py`, `ai_router.py`, `tool_dispatcher.py`, `tool_registry.py`, `automation_agent.py`, `web_app.py`, `crypto_manager.py`, `os_service.py`, `research_service.py`, `server_monitor.py`, `wake_word.py`, `voice_biometrics.py`, `persona_manager.py`, `stt_cleaner.py`, `model_gateway.py`, `predictive_engine.py`, `error_handlers.py`, `cognitive/swarm.py`, `cognitive/brain_throttle.py`, `cognitive/knowledge_graph.py`, `cognitive/tool_factory.py`, `cognitive/tree_of_thought.py`, `cognitive/grounding_engine.py`, `cognitive/subtext_engine.py`, `cognitive/system_anatomy.py`, `learning/*`
- `advanced_subsystem_core/` (`14` ไฟล์): `facade.py`, `core/healing/interceptor.py`, `core/healing/sandbox.py`, `core/healing/synthesizer.py`, `core/safety/*`, `core/rendering/*`, `domain/*`

### Batch 2 — Security Gate, Autonomous Self-Patch/Evolution, Sandboxes, Native SLM & Memory
- `modules/security_approval_gate.py`, `modules/code_sentinel.py`, `modules/jarvis_sandbox.py`
- `modules/jarvis_self_patch.py`, `modules/jarvis_auto_healer.py`, `modules/jarvis_evolution.py`
- `modules/jarvis_slm_bridge.py`, `modules/jarvis_circuit_breaker.py`, `modules/ai_quota_tracker.py`
- `modules/jarvis_rag_engine.py`, `modules/jarvis_learning.py`, `modules/jarvis_memory_consolidation.py`, `modules/jarvis_memory_distiller.py`, `modules/jarvis_temporal_memory.py`, `modules/jarvis_doc_parser.py`, `modules/fast_cache.py`

### Batch 3 — Interfaces, Perception, Remote Nodes, Bots, Tools & Auxiliary Subsystems
- `modules/` (ส่วนที่เหลือครบทั้ง `100` ไฟล์): `dynamic_island.py`, `local_engine.py`, `jarvis_vad_bargein.py`, `jarvis_stt_local.py`, `jarvis_stt_stream.py`, `jarvis_tts_edge.py`, `voice_protocol.py`, `audio_capture.py`, `jarvis_mobile_api.py`, `jarvis_discord_adapter.py`, `jarvis_discord_friends.py`, `jarvis_discord_automation.py`, `jarvis_line_adapter.py`, `agent_office.py`, `hologram_3d_studio.py`, `spatial_ar_workbench.py`, `spatial_vision.py`, `gesture_controller.py`, `holographic_gestures.py`, `jarvis_computer_agent.py`, `agent_windows_core.py`, `jarvis_satellite_node.py`, `jarvis_node_manager.py`, `neural_ipc.py`, `comfyui_bridge.py`, `cyber_inspector.py` ฯลฯ
- `cloud_bot/` (`7` ไฟล์ Python: `jarvis_cloud_bot.py`, `friday_cloud_bot.py`, `jarvis_cloud_voice.py`, `jarvis_cloud_music.py`, `jarvis_cloud_games.py`, `jarvis_cloud_stark.py`, `jarvis_phonetics.py`)
- `dynamic_tools/` (`48` ไฟล์), `jarvis_agents/` (`2` ไฟล์), `tactical_command/` (`10` ไฟล์), `shadow_broker/` (`6` ไฟล์), `overlay/` (`7` ไฟล์), `minecraft_bot/` (`launch.js`, `voice_ptt.py`), `scripts/` (`15` ไฟล์), `web/` (`script.js`, `brain.js`, `radar.js`), `tests/` (`39` ไฟล์)

---

## 2. ปัญหาที่พบ (Summary of Verified Findings — รายละเอียดเต็มอยู่ใน `CODE_AUDIT.md`)

- **P0 — Critical (`10` รายการ):**
  1. Wildcard CORS (`*`) + `auth_middleware` ยกเว้น Loopback/LAN โดยไม่เช็ก `Origin` (เสี่ยง Cross-Origin CSRF จากเบราว์เซอร์) และไม่เช็ก `X-Forwarded-For` ทำให้คำขอผ่าน Public Tunnel (`ngrok`) รวมถึง `/api/mobile/*` และ `/api/where_am_i` เข้าถึงได้โดยไม่ต้องยืนยันตัวตน
  2. Arbitrary Local File Exfiltration ใน `/api/internal_alert` (คัดลอกไฟล์ใดก็ได้ในเครื่องออกไปยัง `/temp_images/`)
  3. LLM Bypass & Fail-Open ใน `guardrail_validation()` (เชื่อ `user_confirmed`/`force_execute` จาก `args` ของ LLM, คืนค่า `None` เมื่อเกิด Exception, และ `DANGEROUS_TOOLS` ตกหล่น `code_interpreter` / `run_custom_script`)
  4. Autonomous Code Modification โดยไม่ขออนุมัติ (`jarvis_self_patch.py:732` เขียน `if True:` ตายตัวทำให้แก้โค้ดหลักและสั่ง `sys.exit(100)` เองเสมอ, `patch_new_tool()` อนุมัติตัวเองอัตโนมัติ, และ `jarvis_auto_healer.py:113` พิมพ์ข้อความว่า Rollback แต่ไม่ได้เรียกฟังก์ชัน Rollback จริง)
  5. Path Traversal ในชื่อเครื่องมือ `tool_name` และการสั่ง `pip install` แพ็กเกจภายนอกอัตโนมัติใน `generate_new_tool_operation()` / `RuntimeHotReloader`
  6. Fake Sandboxing (`modules/jarvis_sandbox.py` เขียน `if name in []:` แล้ว `exec()` ในโปรเซสหลัก และ `advanced_subsystem_core/core/healing/sandbox.py` เรียก `exec(..., {})` โดยไม่จำกัด `__builtins__`)
  7. Remote Shell RCE (`shell=True`), Hardcoded Token (`"jarvis_secret_link_2026"`), Unauthenticated Screen Capture (`GET /api/screen`) และ `pyautogui.FAILSAFE = False` ใน `modules/jarvis_satellite_node.py`
  8. Silent Local-to-Cloud Privacy Leak ใน `jarvis_core/ai_router.py` เมื่อโหมด Local (`ollama` / `jarviscore` / `is_offensive_cyber`) ล้มเหลวแล้วส่งข้อความขึ้น Cloud อัตโนมัติโดยไม่ขออนุญาต
  9. Top-Level Import Side Effects ใน `jarvis.py` (รัน `load_advanced_modules()` โหลด 100 โมดูล, `purge_temporary_buffers()` สแกนลบไฟล์ทั้งโปรเจกต์รวมถึง `venv`, เปิดไมโครโฟน `wake_word_engine.start()` และสตาร์ท Schedulers ทันทีที่ถูก `import`) ทำให้ Unit Tests ค้างจน Timeout
  10. Fake Biometric Log (`Voice Print Match: 99.8%` ทั้งที่ไม่ได้ตรวจเสียงจริง) ใน `jarvis_core/voice_biometrics.py`
- **P1 — High (`12` รายการ):** SQLite Connection Leak ใน `ThreadSafeDB.__exit__`, Hardcoded PIN `"140952"` ใน `jarvis_mobile_api.py`, Hardcoded Default Security Token `"strict-jarvis-auth-token"` ใน `web_app.py`, Silent Plaintext Fallback ใน `crypto_manager.py` & `save_history_to_file`, ชื่อ Env Vars ไม่ตรงกับ `.env.example` (`LINE_USER_ID`, `HA_URL`, `HA_TOKEN`, `WEATHER_API_KEY`), Thread-unsafe `APICircuitBreaker`, Duplicate Prompt Bloat & คำสั่งสลับโมเดลกว้างเกินไปใน `ai_router.py`, Duplicate Functions (`activate_ha_scene_operation`, `contextMenuEvent`), Unused `import astor` & แพ็กเกจขาดใน `requirements.txt`, การลบไฟล์ `.log` ทิ้งตอนบูตใน `run_jarvis.bat`, และชุดทดสอบ Baseline พัง/ค้าง 6 ไฟล์
- **P2 / P3 — Medium & Low:** Monolithic `jarvis.py` (`12,894` บรรทัด), Circular Imports `10` วงจร, ฐานข้อมูลความจำกระจัดกระจาย 5 แห่ง, Hardcoded `localhost` `58` จุด, Deprecated SDKs (`google.generativeai`, `PyPDF2`, `duckduckgo_search`), ไฟล์ที่ไม่ถูกอ้างอิง `59` ไฟล์ และคำกล่าวเกินจริงในเอกสาร/Roadmap (บันทึกแผนแก้ไขสำหรับ Phase B–G ใน `CODE_AUDIT.md`)

---

## 3. สิ่งที่แก้ไขแล้วใน Phase A (Completed Stabilization & Security Fixes)

| ไฟล์ที่แก้ไข / สร้างใหม่ | รายละเอียดการแก้ไขเชิงวิศวกรรม |
| :--- | :--- |
| `jarvis.py` | 1) ย้ายการรัน `load_advanced_modules()`, `purge_temporary_buffers()`, `_run_safety_governor` และ `_start_phase10_daemons()` ไปทำงานเฉพาะเมื่อบูตจริง (`__name__ == "__main__"`) แก้ปัญหา Import ค้าง 100%<br>2) จำกัดขอบเขต `purge_temporary_buffers()` ไม่ให้เข้าไปลบ `__pycache__` ใน `venv/` หรือลบไฟล์ใน `logs/`<br>3) จำกัด `CORS` Origins, บล็อก Cross-Origin CSRF (`Origin` check), ตรวจจับคำขอผ่าน Proxy/Tunnel (`X-Forwarded-For`) เพื่อบังคับตรวจ `JARVIS_API_TOKEN` บนทุก API รวมถึง `/api/mobile/*` และ `/api/where_am_i`<br>4) ปิดช่องโหว่ Arbitrary File Copy ใน `/api/internal_alert` (อนุญาตเฉพาะไฟล์ภาพภายในโฟลเดอร์ภาพของระบบ)<br>5) ป้องกัน Path Traversal ใน `_resolve_safe_dynamic_tool_path()`, ปิดการรัน `pip install` อัตโนมัติโดยไม่ขออนุมัติ, ยกเลิก Plaintext Fallback ใน `save_history_to_file()`, แก้ `guardrail_validation()` เป็น Fail-Closed และไม่เชื่อ Flag จาก LLM, และลบฟังก์ชัน `activate_ha_scene_operation` ตัวซ้ำ |
| `jarvis_watchdog.py` | รองรับ `LINE_OWNER_USER_ID` (ตรงตาม `.env.example`) พร้อม Fallback `LINE_USER_ID` เพื่อให้แจ้งเตือน Crash Loop ทำงานได้จริง |
| `jarvis_core/config.py` | เชื่อมตัวแปร `OPENWEATHER_API_KEY`, `HOME_ASSISTANT_URL`, `HOME_ASSISTANT_TOKEN` ให้ตรงกับ `.env.example` พร้อมรักษาชื่อเดิมเป็น Fallback |
| `jarvis_core/database.py` | ปิด SQLite Connection อัตโนมัติใน `_LockedConnection.__exit__` (แก้ Connection/Handle Leak ทั้งระบบ) และครอบ `PRAGMA journal_mode=WAL` ภายใต้ Lock |
| `jarvis_core/crypto_manager.py` | เปลี่ยนพาธกุญแจจาก Hardcoded `"c:/JARVIS/..."` เป็นพาธแบบ Dynamic อิงโครงสร้างโปรเจกต์/Env Var และโยน `RuntimeError` แทนการคืน Plaintext เมื่อเข้ารหัสล้มเหลว |
| `jarvis_core/tool_dispatcher.py` | ตัดช่องโหว่ `user_confirmed`/`force_execute` จาก LLM `args`, เปลี่ยนเป็น Fail-Closed เมื่อระบบตรวจความปลอดภัยขัดข้อง และเพิ่มการ Redact ข้อมูลลับ (`token`, `password`, `pin`, `secret`) ก่อนบันทึก Log |
| `jarvis_core/cognitive/tool_factory.py` | เพิ่ม Regex + `realpath` ตรวจกัน Path Traversal, ขยาย AST Validator บล็อก `eval`/`exec`/`rmtree`/`shell=True`, ใช้ `tempfile.mkstemp` แทนพาธตายตัว และตัด Environment Variables ที่เป็นความลับออกจาก Subprocess ทดสอบ |
| `jarvis_core/ai_router.py` | บังคับ Privacy Boundary ไม่ให้โหมด Local (`ollama` / `jarviscore` / `is_offensive_cyber`) แอบส่งข้อมูลขึ้น Cloud เมื่อ Local ล้มเหลว (เว้นแต่อนุมัติผ่าน `ALLOW_LOCAL_TO_CLOUD_FAILOVER=true`), ปรับการฉีด System Prompt เสริมให้เป็น Idempotent ไม่บวมซ้ำซ้อน และรัดกุมวลีสั่งสลับโมเดลไม่ให้ชนกับคำถามทั่วไป |
| `jarvis_core/web_app.py` | ลบ Hardcoded Default Token `"strict-jarvis-auth-token"` (บังคับ Fail-Closed เมื่อเปิด Secure Mode) และจำกัด `CORS` Origins |
| `jarvis_core/voice_biometrics.py` | ลบข้อความ Log ยืนยันตัวตนปลอม `99.8%` และเพิ่มโหมด `JARVIS_REQUIRE_VOICE_ID` |
| `advanced_subsystem_core/core/healing/sandbox.py` & `synthesizer.py` | เพิ่ม AST Security Validator + จำกัด `__builtins__` อย่างเข้มงวดใน `IsolatedSandbox.run_patch()` และลบ `import astor` ที่ไม่ได้ใช้งานออก |
| `modules/jarvis_sandbox.py` | เปลี่ยนจากการรัน `exec()` ในโปรเซสหลักพร้อม Blacklist ว่าง (`if name in []:`) เป็นการตรวจ AST Security + Bytecode Compile แบบปลอดภัย |
| `modules/security_approval_gate.py` | เพิ่ม `code_interpreter`, `run_custom_script`, `generate_new_tool`, `self_patch_system`, `auto_evolve_tool_from_vision` เข้า `DANGEROUS_TOOLS` และรองรับการกำหนด Timeout ในโหมดทดสอบอัตโนมัติ |
| `modules/jarvis_self_patch.py` & `modules/jarvis_auto_healer.py` | แก้ `if True:` ใน `patch_bug()` และ Auto-approve ใน `patch_new_tool()` ให้ต้องรอการอนุมัติจากเจ้าของเป็นค่าเริ่มต้น และต่อสาย `BackupManager.rollback()` จริงใน `jarvis_auto_healer.py` เมื่อตรวจ AST หลัง Patch ไม่ผ่าน |
| `modules/jarvis_mobile_api.py` | ลบ Hardcoded PIN `"140952"` (บังคับอ่านจาก `LOCKDOWN_PIN` ใน `.env` แบบ Fail-Closed) และกรองชื่อไฟล์อัปโหลดกัน Path Traversal |
| `modules/jarvis_satellite_node.py` & `modules/jarvis_node_manager.py` | ลบ Hardcoded Token `"jarvis_secret_link_2026"`, เปิด `pyautogui.FAILSAFE = True`, บังคับตรวจ Token บน `/api/screen` และ `/api/telemetry`, ลบ Wildcard CORS และจำกัด `execute_os_command` ให้อยู่ใน Allowlist แบบ `shell=False` |
| `modules/jarvis_circuit_breaker.py` | เพิ่ม `threading.Lock()` ป้องกัน Race Condition และแก้สถานะค้างใน `HALF_OPEN` เมื่อเกิด Error |
| `modules/dynamic_island.py` | ลบเมธอด `contextMenuEvent` ตัวว่างที่ถูกประกาศซ้ำซ้อนออก |
| `requirements.txt`, `.env.example`, `run_jarvis.bat` | เพิ่มแพ็กเกจที่ขาดและกำหนด Version Constraints ใน `requirements.txt`, เพิ่มตัวแปรด้านความปลอดภัยใน `.env.example` (ไม่มีข้อมูลลับจริง), และหยุดการลบไฟล์ `.log` ทิ้งและการแอบ `pip install` อัตโนมัติใน `run_jarvis.bat` |
| `tests/test_cloud_friday_bot.py`, `tests/test_jarvis_discord_adapter.py`, `tests/test_automation_agent.py`, `tests/test_phase_a_stabilization.py` | ซ่อมเทสต์เดิมที่อ้างไฟล์เก่า/Snowflake หมดอายุ 14 วัน/ยิงคีย์บอร์ดและเปิด `calc.exe` จริง และสร้างชุดทดสอบใหม่ `test_phase_a_stabilization.py` จำนวน `11` ข้อครอบคลุมการแก้ไขทั้งหมดของ Phase A |

---

## 4. ผลการทดสอบจริง (Verified Test Results — Phase A & Phase B)

| รายการตรวจสอบ | Phase A Baseline -> หลังแก้ | หลังเสร็จสิ้น Phase B (Verified Run — 2026-12-14) |
| :--- | :--- | :--- |
| **ชุดทดสอบ Phase B Core Optimization (`tests/test_phase_b_core_optimization.py`)** | *(ยังไม่มี)* | ✅ **`13 passed, 0 failed` (`0.39s`)** — ครอบคลุม Dynamic Hardware Governor, Hysteresis, OOM Guard, 7 Unified Providers, Privacy Failover, Bounded Retry/Circuit Breaker, EventBus/DI, BoundedTTLCache, HTTP Guard และ AST ตรวจการตัด Circular Imports |
| **ชุดทดสอบหลักรวม (Phase A + Phase B + Concurrency)** | `187 passed` | ✅ **`28 passed, 0 failed` (`30.47s`)** สำหรับชุดเป้าหมาย (`test_concurrency_dispatcher`, `test_phase_a_stabilization`, `test_phase_b_core_optimization`) และ **`201/202 passed`** บนทั้ง Repository *(1 เคสที่ไม่ผ่านคือ `test_cloud_friday_bot.py` ซึ่งตรวจ `len(FRIDAY_COMMANDS) == 23` จากการที่ผู้ใช้แก้ `cloud_bot/jarvis_cloud_bot.py` เหลือ 10 คำสั่ง ไม่ได้เกิดจากโค้ด Phase B)* |
| **Python Bytecode Compilation (`python -m compileall -q`)** | `COMPILEALL_OK` | ✅ **`COMPILEALL_OK` (Exit Code `0`)** |

---

## 4.5 สิ่งที่ดำเนินการเสร็จสิ้นใน Phase B — Core Optimization (2026-12-14)

| โมดูลที่สร้างใหม่ / ปรับโครงสร้าง | รายละเอียดเชิงวิศวกรรม |
| :--- | :--- |
| `jarvis_core/hardware_governor.py` & `jarvis_core/cognitive/brain_throttle.py` | สร้าง **`DynamicHardwareGovernor`** แทนค่าคงที่ `ram_limit_mb = 6000` เดิม ตรวจจับ RAM/CPU/GPU/VRAM/Storage/Network แบบ Dynamic รองรับ 3 โปรไฟล์ (`LOW_RESOURCE` / `BALANCED` / `MAINFRAME`), **Hysteresis** แยกย่านเข้า-ออกป้องกันการสลับสถานะถี่, **RAM/VRAM Memory Reservation + OOM Guard**, **Pressure Eviction Callbacks** และประกาศความสามารถตามจริง (`thermal_control_supported=False`, `cpu_pinning_supported=False`) พร้อมรักษา Backward Compatibility 100% ผ่าน `HardwareGovernor` ใน `brain_throttle.py` |
| `jarvis_core/providers/` (`base.py`, `adapters.py`, `router_engine.py`, `__init__.py`) & `jarvis_core/ai_router.py` | สร้าง **Unified Model Provider Interface** ครบทั้ง **7 ผู้ให้บริการ** (`Groq`, `Gemini`, `Ollama`, `JarvisCore Native SLM`, `OpenAI-compatible`, `Custom Local`, `Remote AI Server`) พร้อม Capability Discovery, Health Monitoring, **Per-provider Circuit Breaker**, **Bounded Exponential Backoff Retry** (จำกัดสูงสุดไม่เกิน 3 ครั้ง ห้าม Retry ไม่รู้จบ), **Bounded Concurrency Queue**, Hardware-aware Multi-factor Scoring และบังคับ **Local-to-Cloud Privacy Boundary** |
| `jarvis_core/event_bus.py` | สร้าง Thread-safe Pub/Sub **`EventBus`** (Bounded Ring Buffer) และ **`ServiceRegistry`** (Dependency Injection) เพื่อลดการผูกมัดแบบ Circular Imports |
| `jarvis_core/memory/chroma_proxy.py` & `jarvis_core/channels/line_image_policy.py` & `jarvis_core/security/http_guard.py` | สกัดตรรกะ ChromaDB HNSW-safe Proxy, Memory-bounded `BoundedTTLCache` / `LineImageCache` (จำกัด 12 รายการ / 8MB + เคลียร์อัตโนมัติเมื่อ RAM วิกฤต) และ HTTP Auth/CSRF/Safe-Path Guard ออกจาก `jarvis.py` (ลดความซ้ำซ้อนใน `jarvis.py` และเพิ่ม Endpoint `GET /api/system/governor`) |
| `jarvis_core/__init__.py`, `jarvis_core/cognitive/swarm.py`, `modules/security_approval_gate.py`, `modules/agent_office.py`, `modules/dynamic_island.py`, `modules/jarvis_discord_adapter.py` | **ตัดวงจร Circular Imports ได้จริง 5 วงจรหลัก** (#1 `ai_router↔dynamic_island`, #2 `security_gate↔dynamic_island`, #3 `security_gate↔discord_adapter`, #4 `jarvis→jarvis_core/__init__→boot→...` ด้วย PEP 562 Lazy `__getattr__`, และ #6 `swarm↔agent_office`) พร้อมผูกจำนวน Worker ของ `Swarm` กับ `DynamicHardwareGovernor` |
| `jarvis_core/server_monitor.py` | แก้จุดคอขวด `PRAGMA quick_check` บน `jarvis_memory.db` ซึ่งขยายขนาดถึง **1.25 GB** (ทำให้ `check_database_and_cache()` ช้าถึง 4–6 วินาทีจนเทสต์ Timeout) เป็น Fast Schema/Page Probe สำหรับฐานข้อมูลขนาด >64MB (ลดเวลาเหลือ <0.05s) พร้อมปิด SQLite Connection ใน `finally` |
| `tests/test_phase_b_core_optimization.py` | เพิ่มชุดทดสอบอัตโนมัติ 13 ข้อ ตรวจสอบทุกข้อกำหนดของ Phase B และตรวจสอบ AST ยืนยันการตัดวงจร Circular Imports |

---

## 4.6 สิ่งที่ดำเนินการเสร็จสิ้นใน Phase C — Neural Intelligence (2026-12-14)

| โมดูลที่สร้างใหม่ / ปรับปรุง | รายละเอียดเชิงวิศวกรรม |
| :--- | :--- |
| `jarvis_core/cognitive/swarm.py` | ยกระดับ **`AgentCouncil`** ครบกระบวนการ 8 ขั้นตอน (Section 7): รักษา Persona เดิมครบทั้ง 8 ตัว, เพิ่ม `select_relevant_agents()` เลือกเฉพาะผู้เชี่ยวชาญที่เกี่ยว, `AgentDeliberationResult` (Structured Output), **Shared Base Model + VRAM Guard** (`can_load_separate_models()` ปฏิเสธการโหลด LLM 8 ตัวพร้อมกันเมื่อ VRAM ไม่พอ), Per-agent bounded memory & allowed tools, สลับโหมด **Sequential (LOW_RESOURCE/CRITICAL) vs Parallel (BALANCED/MAINFRAME)**, Token Budget + Per-Agent Timeout + Error Isolation, **`detect_conflicts()`** ตรวจข้อขัดแย้งระหว่าง Agent, และ **`verify_evidence()`** ตรวจหลักฐานเชิงวัตถุวิสัยพร้อม**ละเว้นตัวเลขความมั่นใจที่โมเดลสร้างเอง** |
| `jarvis_core/model_registry.py` | สร้าง **`NativeModelRegistry`** เก็บ Metadata ครบ 11 ฟิลด์ตาม Section 8, ตัวคำนวณพารามิเตอร์จริง (`calculate_transformer_params()` แยก Embedding vs Transformer Blocks — ตรวจพบ Embedding Bloat >92% บนโมเดล Persona เก่าที่ใช้ `cl100k_base` 100k vocab กับ `n_embd=128`), ตรวจสถาปัตยกรรมจริงจาก `C:\JarvisCore\brain\llm.py` (ยืนยัน RoPE, GQA, RMSNorm, SwiGLU, SDPA, KV Cache) พร้อม Fallback เป็น Interface Contract หากไม่พบโฟลเดอร์ภายนอก และเครื่องมือเปรียบเทียบ Tokenizer ไทย-อังกฤษ |
| `modules/jarvis_slm_bridge.py` | แก้คอขวด **RPC Deadlock** ด้วย `_readline_with_timeout()` + Bounded Request Queue (`max=16`), เพิ่ม `_safe_torch_load()` ตรวจ Path ให้อยู่ใน `JARVIS_CORE_DIR` และลอง `weights_only=True` ก่อน, และรายงาน `uses_shared_checkpoint` / `actual_checkpoint` ตามจริงในโหมด `in_process` |
| `jarvis_core/training_pipeline.py` | สร้างระบบแยก **Training from Scratch** vs **Fine-Tuning (SFT/LoRA/QLoRA)** ตาม Sections 9–10: `TrainingResourceEstimator` แยกแท็ก `analytical_estimate` ออกจาก `measured_benchmark` ชัดเจน, บล็อกการ Auto-start Training และ Auto-upload Cloud อย่างเข้มงวด (`PermissionError`), ตรวจความเข้ากันได้ของ PyTorch/PEFT/Unsloth/GGUF, `validate_disjoint_jsonl_splits()` ตรวจความไม่ซ้ำและปลอด PII, และ `FineTuningEvaluator` ตรวจจับ **Catastrophic Forgetting** |
| `tests/test_phase_c_neural_intelligence.py` | ชุดทดสอบอัตโนมัติ 10 ข้อ + รันร่วมกับ `test_nachapol_council.py` (4 ข้อ) และ `test_jarvis_core_slm_integration.py` (4 ข้อ — ทดสอบสดกับ `C:\JarvisCore`) ผลรวม **`18 passed, 0 failed` (`16.42s`)** และ **`COMPILEALL_OK`** |

---

## 4.7 สิ่งที่ดำเนินการเสร็จสิ้นใน Phase D → Phase G (2026-12-14)

| เฟส | โมดูล / เอกสารที่สร้างและปรับปรุง | รายละเอียดเชิงวิศวกรรม |
| :--- | :--- | :--- |
| **Phase D — Perception & Memory** | `jarvis_core/memory/tiered_memory.py`<br>`jarvis_core/perception/voice_pipeline.py`<br>`jarvis_core/perception/vision_pipeline.py` | 1) ระบบความจำ **5 ระดับ** (`WORKING`, `SHORT_TERM`, `EPISODIC`, `SEMANTIC`, `USER_APPROVED_PERSISTENT`) พร้อม Deduplication, Expiration, Correction, Deletion, Document Chunking, Hybrid Search, Metadata Filter, Legacy JSON Migrator, `PostgresBackendContract` และ **RAG Prompt-Injection Guard** (`<untrusted_knowledge_data>`) โดยไม่เคลมความจำไร้ขีดจำกัด<br>2) **Voice Pipeline:** เลือก Whisper ตาม Hardware Profile (`tiny`/`small`/`large-v3`), คำนวณ WER + Latency จริง, ตัวบ่งชี้ไมโครโฟน, Mute, Barge-in & Bounded Audio Queue<br>3) **Event-Driven Vision:** บังคับ User Consent + Kill-Switch, กรอง Duplicate Frame, Adaptive Resolution ตาม Hardware Profile และไม่เคลม 60 FPS Semantic LLM Vision |
| **Phase E — Server Readiness** | `jarvis_core/network_config.py`<br>`jarvis_core/gpu_scheduler.py`<br>`deployment/Dockerfile`<br>`deployment/docker-compose.yml` | 1) `JarvisRuntimeConfig` รองรับ `STANDALONE` / `LOCAL_SERVER` / `REMOTE_CLIENT` ด้วย Env Config + Schema Validator (เลิกพึ่ง Hardcoded `localhost`)<br>2) **`GPUResourceScheduler`** สำหรับ RTX 3090 24GB ครบวงจร Lifecycle (`UNLOADED`–`ERROR`), VRAM + KV Cache Budget, LRU Eviction, Idle Sweep, CPU Fallback และ **Training Maintenance Mode** (พิสูจน์ว่า Qwen 32B + Whisper Large-v3 + Vision LLM โหลดพร้อมกันใน 24GB ไม่ได้ ต้อง Swap/Fallback)<br>3) Multi-stage `Dockerfile` + `docker-compose.yml` แยก Profile (`cpu-dev`, `gpu-ollama`, `gpu-vllm` ไม่เปิดซ้อนกัน) พร้อม Healthcheck, Persistent Volumes และ Log Rotation |
| **Phase F — Distributed & Security** | `jarvis_core/distributed/node_protocol.py`<br>`jarvis_core/integrations/smart_home_client.py`<br>`jarvis_core/security/rbac_audit.py` | 1) **Master–Satellite Node Protocol:** Per-device Hashed Credentials, Credential Rotation, Instant Revocation, Heartbeat, Least-Privilege Allowlist (ห้าม Remote Shell / Arbitrary Code), User Confirmation และ Audit Log<br>2) **Fault-Isolated Smart Home Client (Pi 5 / HAOS):** REST + WebSocket URL, Device Discovery, Sensor Read และ **Physical Safety Gate** บล็อก LLM ไม่ให้สั่งปลดล็อกประตู/ระบบเตือนภัย/วาล์วโดยลำพัง<br>3) **RBAC + Rate Limiter + Log Secret Redactor + `AutonomousEvolutionSafetyGate`** ห้าม Evolution แก้ไขโมดูลความปลอดภัย |
| **Phase G — Verification & Docs** | `benchmarks/run_benchmarks.py`<br>`benchmarks/latest_benchmark.json`<br>`FUTURE_HARDWARE_ROADMAP.md`<br>`docs/ARCHITECTURE.md`<br>`docs/SECURITY.md`<br>`docs/MIGRATION_GUIDE.md`<br>`tests/test_phases_d_to_g.py` | 1) แก้คำกล่าวเกินจริงทั้งหมดใน `FUTURE_HARDWARE_ROADMAP.md` (คงรุ่นฮาร์ดแวร์เดิมของเจ้านายทุกชิ้น) และเพิ่มตาราง `Pending Hardware Validation` 10 รายการ (พบข้อควรระวังจริง: การ์ด RTX 3090 บางรุ่นอย่าง Suprim X ยาว 336mm เกินช่อง 330mm ของ COMWORK DX4450B)<br>2) รัน Benchmark จริงบน Lenovo S340 (`LOW_RESOURCE`, 8GB RAM, MX250 2GB): Lazy Import `873.95ms`, Peak RSS `29.46 MB`, EventBus `106,951 events/s`, SQLite Hybrid Query `16.11ms`, Router Dispatch `0.651ms` (และแยกเป้าหมาย RTX 3090 เป็น `Pending Hardware Validation`)<br>3) ชุดทดสอบรวม **Phases A–G (`44 passed, 0 failed`)** + `NODE_JS_CHECK_OK` + `COMPILEALL_OK` |
| **Post-G Live Wiring & Full Cycle Elimination (2026-12-16)** | `jarvis_core/web_v2_blueprint.py`<br>`web/core_subsystems.js`<br>`web/index.html`<br>`modules/jarvis_stream_intent.py`, `jarvis_cognitive_loop.py`, `jarvis_evolution.py`, `jarvis_learning.py`, `jarvis_mobile_api.py`<br>`scripts/compact_memory_db.py` | 1) ต่อสายโมดูล Phase B–F ทั้งหมดเข้า `jarvis.py` ผ่าน Blueprint `/api/v2/*` (Overview, Memory CRUD+RAG Guard, Voice/Vision Controls, GPU Scheduler, Nodes, Smart Home, Security) และเชื่อมหน้า HUD `web/index.html` ด้วย Adaptive-Polling Drawer (`web/core_subsystems.js` ปุ่ม `CORE MATRIX`)<br>2) **ตัดวงจร Circular Imports ครบ 10/10 วงจรจาก `CODE_AUDIT.md`** (ตัดอีก 5 วงจรที่เหลือ #5, #7–#10 ผ่าน `ServiceRegistry` + `EventBus` และยืนยันด้วย AST Test)<br>3) สร้างเครื่องมือตรวจ/สำรอง/บีบอัดฐานข้อมูลปลอดภัย `scripts/compact_memory_db.py` และตรวจพบว่า `data/jarvis.db` (`487.94 MB`) ถูกใช้พื้นที่หลักโดย LangGraph `checkpoints` (`1,384` แถว) และ `writes` (`4,189` แถว) ขณะที่ความจำผู้ใช้จริงมีเพียง `408` แถว |

> **หมายเหตุความโปร่งใสเกี่ยวกับไฟล์ที่ถูก `--ignore` ใน `pytest.ini` เดิม:**  
> มีไฟล์ทดสอบเชิง Interactive GUI / Live Hardware เดิมจำนวน `6` ไฟล์ (`test_evolution.py`, `test_island.py`, `test_limitless.py`, `test_stt.py`, `test_ui.py`, `test_vad_bargein_sync.py`) และสคริปต์จำลอง `simulate_user_test.py` ที่ถูกตั้งค่า `--ignore` ไว้ใน `pytest.ini` ตั้งแต่ต้นเนื่องจากต้องอาศัยหน้าต่าง PyQt6 HUD สด, เซิร์ฟเวอร์จำลองแยกพอร์ต หรือไมโครโฟนจริง จึงคงการตั้งค่า `pytest.ini` เดิมไว้เพื่อไม่ให้รบกวนเดสก์ท็อปขณะรัน Automated Regression Suite

---

## 5. งานที่ยังเหลือ (Post-Roadmap Optional Follow-ups)

- **การทดสอบบนฮาร์ดแวร์จริง (`Pending Hardware Validation`):** เมื่อประกอบเซิร์ฟเวอร์ 9U + RTX 3090 24GB + Raspberry Pi 5 เสร็จแล้ว ให้รัน `benchmarks/run_benchmarks.py` บนเครื่องจริงเพื่อยืนยันความเร็ว tokens/sec, WER ภาษาไทย และอุณหภูมิ GDDR6X
- **การบีบอัด/จัดเก็บ `jarvis_memory.db` เดิม (`1.25 GB`):** เมื่อพร้อมย้ายข้อมูล สามารถรัน Backup + Retention/Vacuum หรือ Migrate ขึ้น PostgreSQL + `pgvector` ตาม `docs/MIGRATION_GUIDE.md`
- **การอัปเดต `tests/test_cloud_friday_bot.py`:** ซิงก์จำนวนคำสั่งในเทสต์ให้ตรงกับการปรับลด `FRIDAY_COMMANDS` ของผู้ใช้ใน `cloud_bot/jarvis_cloud_bot.py` (`23` → `10`) เมื่อผู้ใช้ยืนยัน

---

## 6. งานถัดไป (Owner Decision)

✅ **ครบทุกเฟส Phase A → Phase G ตาม `MASTER_DIRECTIVE.md` แล้ว** — รอคำสั่งเจ้าของโครงการหากต้องการ:
1. รีสตาร์ต `jarvis.py` เพื่อโหลดโค้ดใหม่ทั้งหมดเข้าใช้งานจริง
2. ตรวจสอบ `git status` / `git diff` เพื่อพิจารณา Commit (ระบบยังไม่ Commit หรือ Push ใดๆ ตามคำสั่ง)

---

## 7. ข้อจำกัดและความเสี่ยงปัจจุบัน (Current Limitations & Risks)

1. **`jarvis_memory.db` ขยายตัวถึง `1.25 GB`:** ตรวจพบระหว่างรัน Phase B ว่าไฟล์ `jarvis_memory.db` โตมาก (ทำให้ `PRAGMA quick_check` เดิมค้าง 4–6 วินาที) แม้จะแก้ `server_monitor.py` ให้ใช้ Fast Probe แล้ว แต่ควรวางแผน Retention / Archive / `VACUUM` ใน Phase D เพื่อคืนพื้นที่ SSD และลดภาระเครื่อง 8GB
2. **การเปลี่ยนแปลงของผู้ใช้ใน `cloud_bot/jarvis_cloud_bot.py`:** `test_cloud_friday_bot.py` ไม่ผ่าน 1 ข้อ (`len(FRIDAY_COMMANDS) == 23` vs จริง `10`) เนื่องจากไฟล์ `cloud_bot/` ถูกแก้ไขภายนอก Phase B ระบบไม่ได้เข้าไปแก้ `cloud_bot/` เพื่อไม่กระทบโปรเซสที่ใช้งานอยู่
3. **Legacy SDK Deprecation Warnings:** แพ็กเกจ `google-generativeai` บน Python `3.10.11` ยังแจ้งเตือน `FutureWarning` (วางแผนย้ายไป `google-genai` ภายใต้ `GeminiProvider` ใหม่)
4. **ข้อจำกัดฮาร์ดแวร์เครื่องปัจจุบัน (Lenovo IdeaPad S340 — RAM 8GB / MX250 2GB):** `DynamicHardwareGovernor` จัดเครื่องนี้เข้าโปรไฟล์ `LOW_RESOURCE` โดยอัตโนมัติ (Cloud-first, Worker สูงสุด 2 ตัว, Lazy Loading) และจะสลับเป็น `MAINFRAME` อัตโนมัติเมื่อย้ายขึ้นเซิร์ฟเวอร์ RTX 3090 24GB + RAM 64GB ในอนาคต
