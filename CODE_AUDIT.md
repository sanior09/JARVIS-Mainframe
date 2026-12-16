# J.A.R.V.I.S. MAINFRAME — COMPREHENSIVE CODE & ARCHITECTURE AUDIT (`CODE_AUDIT.md`)

**วันที่ตรวจสอบ:** 2026-12-09  
**ผู้ตรวจสอบ:** Senior Engineering Audit System (Phase A — Audit & Stabilization)  
**ขอบเขตการตรวจสอบ:** Source Code ทั้งหมดใน Repository (`291` ไฟล์ Python, `85,382` บรรทัด, สคริปต์ `.bat`/`.ps1`/`.js`, ไฟล์กำหนดค่า และเอกสารสถาปัตยกรรม)  
**สภาพแวดล้อมปัจจุบัน:** Lenovo IdeaPad S340-13IML (`Intel Core i5-10210U 4C/8T`, `RAM 8GB`, `NVIDIA GeForce MX250 2GB`, `Windows`, `Python 3.10.11`)

---

## 1. ภาพรวมโครงสร้างและสถาปัตยกรรมปัจจุบัน (Architecture Overview)

### 1.1 สถิติโครงสร้างโฟลเดอร์ (Repository Inventory)

| โฟลเดอร์ / ไฟล์หลัก | จำนวนไฟล์ `.py` | จำนวนไฟล์ทั้งหมด | บทบาทหน้าที่ปัจจุบัน |
| :--- | :---: | :---: | :--- |
| `jarvis.py` (Root Monolith) | 1 | 1 (`12,894` บรรทัด) | Entrypoint หลัก, LangGraph Workflow, Flask Server (`:5050`), Tool Definitions & Handlers 329 ฟังก์ชัน, LINE Webhook, Background Daemons |
| `jarvis_watchdog.py` / `dynamic_island.py` | 2 | 2 | Process Supervisor (`exit code 100` reboot + Auto-Healer trigger) และ Root Proxy สำหรับ PyQt6 HUD |
| `jarvis_core/` | 38 | 38 | โมดูลแกนกลางที่เริ่มแยกออกมาบางส่วน (`ai_router.py`, `tool_dispatcher.py`, `automation_agent.py`, `database.py`, `config.py`, `web_app.py`, `wake_word.py`, `cognitive/*`, `learning/*`) |
| `modules/` | 100 | 100 | Subsystem เสริมทั้งหมด: Dynamic Island HUD (`3,004` บรรทัด), Local Voice Engine (`2,775` บรรทัด), Discord Adapter (`2,407` บรรทัด), Self-Patch (`1,058` บรรทัด), Mobile API (`963` บรรทัด), SLM Bridge (`660` บรรทัด), Vision, AR, Rag, Satellite Node |
| `advanced_subsystem_core/` | 14 | 14 | Safety Governor, Fault Interceptor/Sandbox/AST Synthesizer และ 3D Rendering Strategies |
| `cloud_bot/` | 7 | 55 | Standalone 24/7 Discord Bots (`jarvis_cloud_bot.py` `5,290` บรรทัด, `friday_cloud_bot.py`, Voice/Music/Games/Stark Press) |
| `dynamic_tools/` | 48 | 48 | เครื่องมือเสริมแบบปลั๊กอิน (`TOOL_SCHEMA`) ทั้งที่เขียนเองและที่ AI สร้างอัตโนมัติ |
| `jarvis_agents/` | 2 | 2 | Multi-Agent LangGraph wrapper (`jarvis_multi_agent.py`) |
| `tactical_command/` & `shadow_broker/` | 16 | 16 | Flask Blueprints ด้าน OSINT, GeoJSON/Flight Radar, Satellite Tracking และ CV MJPEG Stream |
| `overlay/` | 7 | 8 | PySide6 Desktop Overlay แยกต่างหาก (ไม่ได้ถูกเรียกใช้จาก `jarvis.py`) |
| `minecraft_bot/` | 1 | 18 | Node.js Mineflayer Companion + Python Voice Push-to-Talk (`:5056`) |
| `scripts/` | 15 | 25 | Boot FX, Database Inspection, Memory Maintenance, Profiling Scripts |
| `tests/` | 39 | 39 | ชุดทดสอบ Pytest (`36` ไฟล์ `test_*.py` + `3` สคริปต์ทดสอบเสริม) |

### 1.2 Entry Points ทั้งหมดของระบบ
1. **Mainframe Boot (`run_jarvis.bat` → `jarvis_watchdog.py` → `jarvis.py`):** บูตระบบหลัก, เปิด `modules/agent_windows_core.py` แบบ `pythonw`, สตาร์ท Flask `:5050`, LangGraph, Dynamic Island HUD, Discord Adapter, Wake Word และ Background Schedulers
2. **Desktop HUD (`dynamic_island.py` → `modules/dynamic_island.py`):** PyQt6 Floating HUD สื่อสารผ่าน Named Pipe (`\\.\pipe\jarvis_island_pipe`) และ HTTP `127.0.0.1:5050`
3. **Standalone Discord Cloud Bots (`cloud_bot/jarvis_cloud_bot.py`, `cloud_bot/friday_cloud_bot.py`):** ทำงานแยกอิสระจาก `jarvis.py` (ตรวจพบ `friday_cloud_bot.py` กำลังทำงานจริงในพื้นหลังขณะตรวจสอบ)
4. **Satellite Node (`modules/jarvis_satellite_node.py`):** HTTP Server (`:5055`) สำหรับรับคำสั่งควบคุมเครื่องลูกข่ายระยะไกล

---

## 2. แผนผังการพึ่งพาโมดูลและวงจร Circular Imports (Dependency Graph)

### 2.1 แผนผังสถาปัตยกรรมและจุดเกิด Circular Dependency จริง

```mermaid
flowchart TD
    Watchdog["jarvis_watchdog.py"] --> JarvisMonolith["jarvis.py (12,894 LOC)"]
    Watchdog --> AutoHealer["modules/jarvis_auto_healer.py"]
    AutoHealer --> SelfPatch["modules/jarvis_self_patch.py"]

    JarvisMonolith <-->|"Circular #7, #8, #9, #10"| CogModules["jarvis_cognitive_loop / jarvis_evolution / jarvis_learning / jarvis_mobile_api"]
    JarvisMonolith --> CoreInit["jarvis_core/__init__.py"]
    CoreInit --> Boot["jarvis_core/boot.py"]
    Boot --> Diag["modules/jarvis_diagnostics.py"]
    Diag --> LocalEng["modules/local_engine.py"]
    LocalEng <-->|"Circular #5"| STTStream["modules/jarvis_stt_stream.py -> jarvis_stream_intent.py"]
    STTStream --> ToolDisp["jarvis_core/tool_dispatcher.py"]
    ToolDisp -->|"Circular #4"| JarvisMonolith

    JarvisMonolith --> AIRouter["jarvis_core/ai_router.py"]
    AIRouter <-->|"Circular #1"| Island["modules/dynamic_island.py"]
    Island <-->|"Circular #2"| SecGate["modules/security_approval_gate.py"]
    SecGate <-->|"Circular #3"| DiscordAdp["modules/jarvis_discord_adapter.py"]

    JarvisMonolith --> Swarm["jarvis_core/cognitive/swarm.py"]
    Swarm <-->|"Circular #6"| AgentOffice["modules/agent_office.py"]
    Swarm --> SLMBridge["modules/jarvis_slm_bridge.py"]
    AIRouter --> SLMBridge
    SLMBridge -.->|"External Path (Optional)"| ExtJarvisCore["C:/JarvisCore (.venv RPC / Checkpoints)"]
```

### 2.2 รายการ Circular Imports ทั้ง 10 วงจรที่ตรวจพบจริง
1. `modules/dynamic_island.py` ↔ `jarvis_core/ai_router.py`
2. `modules/dynamic_island.py` ↔ `modules/security_approval_gate.py`
3. `modules/security_approval_gate.py` ↔ `modules/jarvis_discord_adapter.py`
4. `jarvis.py` → `jarvis_core/__init__.py` → `jarvis_core/boot.py` → `modules/jarvis_diagnostics.py` → `modules/local_engine.py` → `modules/jarvis_stt_stream.py` → `modules/jarvis_stream_intent.py` → `jarvis_core/tool_dispatcher.py` → `jarvis.py`
5. `modules/local_engine.py` → `modules/jarvis_stt_stream.py` → `modules/jarvis_stream_intent.py` → `modules/local_engine.py`
6. `modules/agent_office.py` ↔ `jarvis_core/cognitive/swarm.py`
7. `jarvis.py` ↔ `modules/jarvis_cognitive_loop.py`
8. `jarvis.py` ↔ `modules/jarvis_evolution.py`
9. `jarvis.py` ↔ `modules/jarvis_learning.py`
10. `jarvis.py` ↔ `modules/jarvis_mobile_api.py`

*(ปัจจุบันโค้ดหลบ `ImportError` ชั่วคราวด้วยการใช้ Lazy Import ภายในฟังก์ชันและ `sys.modules['jarvis'] = sys.modules['__main__']` ที่บรรทัด `jarvis.py:11` ซึ่งเปราะบางมากเมื่อรันผ่าน `pytest` หรือแยก Service)*

---

## 3. รายการปัญหาที่พบจำแนกตามระดับความรุนแรง (P0 – P3 Findings)

### 🔴 P0 — Critical (ช่องโหว่ความปลอดภัยร้ายแรง / ระบบค้าง / ละเมิดกฎเหล็กวิศวกรรม)

| รหัส | ตำแหน่งไฟล์และบรรทัด | ฟังก์ชัน / คลาส | สาเหตุ (Root Cause) | ผลกระทบ (Impact) | แนวทางแก้ไข (Remediation) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **P0-01** | `jarvis.py:5007, 5104-5127, 8276-8311`<br>`modules/jarvis_mobile_api.py:27-963` | `CORS(app)`, `auth_middleware()`, `mobile_bp` | เปิด `CORS(app)` ทุก Origin (`*`), ยกเว้นการตรวจ Token ให้ทุก IP ใน `127.0.0.1`, `localhost`, `192.168.*` และยกเว้น `/api/mobile/*` กับ `/api/where_am_i` ทั้งหมดโดยไม่มี Auth ใน `mobile_bp` | 1) เว็บใดก็ได้ที่เปิดบนเบราว์เซอร์เครื่องผู้ใช้ยิง CSRF เข้า `http://127.0.0.1:5050/api/computer/execute` เพื่อคุมเครื่อง/แคปจอได้ทันที<br>2) เมื่อเปิด `NGROK_PUBLIC_URL` บุคคลภายนอกเข้า `/api/mobile/converse` หรือ `/api/mobile/quick_action` (`check_gmail`, `lock_pc`) ได้โดยไม่ต้องมี Token | จำกัด CORS เฉพาะ Origin ในเครื่อง, บังคับตรวจ `JARVIS_API_TOKEN` สำหรับคำขอจาก Public/Tunnel/Cross-Origin ทุกเส้นทางรวมถึง `/api/mobile/*` และ `/api/where_am_i` (อนุญาต Loopback เฉพาะเมื่อไม่มี `Origin` header แปลกปลอมหรือมี Token ถูกต้อง) |
| **P0-02** | `jarvis.py:12543-12566, 8261-8269` | `internal_alert_endpoint()`, `serve_temp_image()` | `/api/internal_alert` รับ `image_path` จาก JSON แล้ว `shutil.copy2(image_path, TEMP_IMAGES_DIR)` โดยไม่จำกัดโฟลเดอร์ต้นทางและชนิดไฟล์ | ผู้โจมตีส่ง `{"image_path": "C:\\JARVIS\\.env"}` แล้วดาวน์โหลดไฟล์ความลับผ่าน `/temp_images/alert_<ts>.jpg` ได้ทันที (Arbitrary File Disclosure) | ตรวจสอบว่า `image_path` ต้องเป็นไฟล์ภาพนามสกุลที่อนุญาต (`.jpg`, `.jpeg`, `.png`, `.webp`) และต้องอยู่ภายใต้โฟลเดอร์รูปภาพของโปรเจกต์เท่านั้น (`is_safe_path`) |
| **P0-03** | `jarvis.py:7526-7548`<br>`jarvis_core/tool_dispatcher.py:44-67`<br>`modules/security_approval_gate.py:26-35` | `guardrail_validation()`, `DANGEROUS_TOOLS` | 1) เชื่อพารามิเตอร์ `args.get("user_confirmed")` และ `args.get("force_execute")` ที่ส่งมาจาก LLM JSON<br>2) เมื่อเกิด Exception ในบล็อกตรวจความปลอดภัย ดักจับแล้วคืนค่า `None` (Fail-Open)<br>3) `DANGEROUS_TOOLS` ไม่ครอบคลุม `code_interpreter`, `run_custom_script`, `generate_new_tool`, `self_patch_system` | LLM หรือ Prompt Injection สามารถแนบ `"force_execute": true` หรือเรียก `code_interpreter` เพื่อรันโค้ดใดก็ได้โดยข้ามการขออนุมัติ 100% | ลบการเช็ก `user_confirmed`/`force_execute` จาก `args` ของ LLM, เปลี่ยนเป็น Fail-Closed เมื่อเกิดข้อผิดพลาด, และเพิ่มเครื่องมือรันโค้ด/แก้ไขระบบทั้งหมดเข้า `DANGEROUS_TOOLS` |
| **P0-04** | `modules/jarvis_self_patch.py:732, 849-865`<br>`modules/jarvis_evolution.py:166-212`<br>`modules/jarvis_auto_healer.py:103, 112-114` | `SelfPatchEngine.patch_bug()`, `patch_new_tool()`, `EvolutionScheduler`, `run_auto_healer()` | 1) `jarvis_self_patch.py:732` เขียน `if True:` ตายตัว ทำให้แก้โค้ดหลักอัตโนมัติทุกขนาดและสั่ง `sys.exit(100)` ทันที<br>2) `patch_new_tool()` มี `# [AUTO-EVOLUTION OVERRIDE]` อนุมัติตัวเองอัตโนมัติ<br>3) `jarvis_auto_healer.py:113` พิมพ์ข้อความว่า `"Triggering Emergency Rollback..."` แต่ไม่ได้เขียนโค้ดเรียก `BackupManager.rollback()` จริง | ระบบแก้ไข Source Code หลักและติดตั้ง Plugin ใหม่เองโดยมนุษย์ไม่อนุมัติ ขัดต่อ `MASTER_DIRECTIVE.md` ข้อ 17 และ 28 อย่างร้ายแรง และเสี่ยงทำไฟล์หลักเสียหายถาวรหากเกิด Crash Loop | ปิดการ Auto-apply โดยไม่ได้รับอนุมัติ (`JARVIS_ALLOW_AUTO_PATCH=false` เป็นค่าเริ่มต้น ให้บันทึกเป็น Pending Proposal เสมอ), ปิดการ Auto-approve ใน `patch_new_tool`, และต่อสาย `BackupManager.rollback(backup_path)` จริงเมื่อตรวจ Syntax ไม่ผ่าน |
| **P0-05** | `jarvis.py:6502-6546, 6613-6660, 6727-6742`<br>`jarvis_core/cognitive/tool_factory.py:18-94` | `_install_missing_dependencies()`, `generate_new_tool_operation()`, `delete_custom_tool_operation()`, `RuntimeHotReloader` | 1) `tool_name` ไม่ผ่านการกรองชื่อไฟล์ (`../jarvis` เขียนทับหรือลบไฟล์หลักได้)<br>2) `_install_missing_dependencies()` สั่ง `pip install` แพ็กเกจภายนอกอัตโนมัติโดยไม่ขออนุมัติ | Path Traversal ลบ/เขียนทับโค้ดระบบ และ Supply-Chain Attack จากการ `pip install` ชื่อแพ็กเกจที่ LLM หลอนขึ้นมา | บังคับตรวจ `tool_name` ด้วย Regex `^[a-zA-Z_][a-zA-Z0-9_]{1,63}$` + ตรวจ `os.path.realpath` ให้อยู่ใน `DYNAMIC_TOOLS_DIR`, และปิดการรัน `pip install` อัตโนมัติ (รายงานรายการแพ็กเกจที่ขาดให้ผู้ใช้อนุมัติแทน) |
| **P0-06** | `modules/jarvis_sandbox.py:22-39`<br>`advanced_subsystem_core/core/healing/sandbox.py:30-45` | `run_sandbox_test()`, `IsolatedSandbox.run_patch()` | 1) `jarvis_sandbox.py` เขียน `if name in []:` (ไม่บล็อกโมดูลใดเลย) แล้วเรียก `exec(code_string)` ในโปรเซสหลัก<br>2) `healing/sandbox.py` เรียก `exec(..., {})` โดยไม่จำกัด `__builtins__` | โค้ดที่ส่งมาทดสอบรันคำสั่งทำลายไฟล์หรืออ่าน `.env` ในหน่วยความจำของ Mainframe ได้ทันทีโดยไม่มีการกักกันจริง | บล็อกโมดูลอันตรายด้วย AST Whitelist/Blacklist ก่อนเสมอ, จำกัด `__builtins__` อย่างเข้มงวด และเปลี่ยน `run_sandbox_test` ให้ตรวจด้วย AST + คอมไพล์/รันแยก Subprocess ที่มี Timeout สั้นและตัด Environment ลับออก |
| **P0-07** | `modules/jarvis_satellite_node.py:40, 53, 103-115, 203-246`<br>`modules/jarvis_node_manager.py:53, 74` | `SatelliteNodeController`, `SatelliteHTTPHandler`, `JarvisNodeManager` | 1) Hardcode รหัสผ่านเริ่มต้น `"jarvis_secret_link_2026"`<br>2) `GET /api/screen` และ `/api/telemetry` ไม่ตรวจ Token เลย<br>3) เปิด `action == "exec_command"` รัน `subprocess.Popen(cmd, shell=True)` จากระยะไกล<br>4) ปิด `pyautogui.FAILSAFE = False` | ใครก็ตามในวงเครือข่ายดึงภาพหน้าจอสดได้โดยไม่ต้องมีรหัส และใช้ Default Token สั่ง Remote Shell (RCE) ได้ทันที ขัดต่อ `MASTER_DIRECTIVE.md` ข้อ 15 | ยกเลิก Default Token ตายตัว (ต้องตั้ง `JARVIS_NODE_TOKEN` จริงจึงยอมรับคำสั่งควบคุม), บังคับตรวจ Token บน `/api/screen` และ `/api/telemetry`, ปิด `exec_command` แบบ Arbitrary Shell โดยจำกัดเฉพาะ Allowlist, และเปิด `pyautogui.FAILSAFE = True` |
| **P0-08** | `jarvis_core/ai_router.py:1212-1246` | `call_nachapol_core()` | เมื่อผู้ใช้ตั้งค่าโหมด Local (`ollama` หรือ `jarviscore`) หรือโหมด `is_offensive_cyber` ระบบสร้าง `fallback_sequence` ที่พ่วง `groq` และ `gemini` ต่อท้ายเสมอ | เมื่อ Ollama/JarvisCore ไม่ได้เปิดหรือตอบช้า ข้อมูลส่วนตัวและบริบทหน้าจอจะถูกส่งขึ้น Cloud อัตโนมัติโดยไม่ได้รับอนุญาต ขัดต่อ `MASTER_DIRECTIVE.md` ข้อ 5 บรรทัด 186 | เมื่อโหมดหลักเป็น Local (`ollama` / `jarviscore`) หรือ `is_offensive_cyber` ห้าม Failover ข้ามไป Cloud โดยอัตโนมัติ เว้นแต่ผู้ใช้ตั้งค่า `ALLOW_LOCAL_TO_CLOUD_FAILOVER=true` อย่างชัดเจน |
| **P0-09** | `jarvis.py:307-349, 690, 5001` | Module-level Initialization ใน `jarvis.py` | สั่ง `.start()` เธรดเบื้องหลัง (`EvolutionScheduler`, `predictive_engine`, `wake_word_engine` ซึ่งเปิดไมโครโฟนจริง, `_run_safety_governor`) ทันทีตั้งแต่จังหวะ `import jarvis` | ทุกโมดูลหรือ Unit Test ที่ `import jarvis` (`test_autonomous_thought_engine.py`, `test_voice_chat_isolation.py`) จะเปิดไมโครโฟนและเธรดค้างจนเกิด Timeout (>25s) | ย้ายการสตาร์ท Background Daemons (`EvolutionScheduler`, `predictive_engine`, `wake_word_engine`, `_run_safety_governor`) ไปทำงานเฉพาะเมื่อรัน Mainframe จริง (`__name__ == "__main__"` หรือฟังก์ชันบูต) ไม่สตาร์ทขณะถูก Import เป็นไลบรารี/เทสต์ |
| **P0-10** | `jarvis_core/voice_biometrics.py:18-33`<br>`jarvis.py:662-679` | `VoiceBiometricsEngine.verify_voice_print()`, `provide_system_telemetry()` | 1) `verify_voice_print()` คืนค่า `True` เสมอเมื่อไม่มี `user_identifier` แต่พิมพ์ Log ปลอมว่า `Voice Print Match: 99.8% - Identity Confirmed.`<br>2) `provide_system_telemetry()` สร้างค่า `voltage=24.0`, `mock_power` ปลอมจาก `%CPU` | สร้างความเข้าใจผิดด้านความปลอดภัยและ Telemetry ปลอม ขัดต่อ `MASTER_DIRECTIVE.md` ข้อ 1, 18, 21 และ 28 | ปรับ `VoiceBiometricsEngine` ให้รายงานสถานะตามจริง (`bypassed/unconfigured` เมื่อไม่มีโมเดลเสียงจริง และไม่พิมพ์เปอร์เซ็นต์ปลอม 99.8%) และระบุแหล่งข้อมูล Telemetry ตามค่าที่วัดได้จริงจากเซ็นเซอร์ |

---

### 🟠 P1 — High (บั๊กกระทบการทำงาน / Resource Leaks / Hardcoded Secrets / Test Failures)

| รหัส | ตำแหน่งไฟล์และบรรทัด | ฟังก์ชัน / คลาส | สาเหตุ (Root Cause) | ผลกระทบ (Impact) | แนวทางแก้ไข (Remediation) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **P1-01** | `modules/jarvis_mobile_api.py:97, 614-616` | `release_pc_lockdown()`, `mobile_converse()` | 1) Hardcode รหัสปลดล็อกหน้าจอเริ่มต้น `"140952"` ในซอร์สโค้ด<br>2) นำ `doc_file.filename` มาต่อชื่อไฟล์โดยไม่ผ่าน `secure_filename` และไม่ลบไฟล์ชั่วคราวหลังประมวลผล | รหัส PIN รั่วไหลใน Git Repository สาธารณะ และเสี่ยง Path Traversal + ไฟล์เสียง/ภาพส่วนตัวสะสมค้างใน `mobile_cache/` | อ่าน `LOCKDOWN_PIN` จาก `.env` เท่านั้น (หากไม่ตั้งค่าให้ปฏิเสธการปลดล็อกระยะไกลพร้อมแจ้งเตือน), ใช้ `werkzeug.utils.secure_filename` กับไฟล์อัปโหลดทุกชนิด |
| **P1-02** | `jarvis_core/web_app.py:55` | `enforce_security_protocols()` | Hardcode ค่า Default `"strict-jarvis-auth-token"` เมื่อไม่ได้ตั้ง `JARVIS_SECURITY_TOKEN` | หากเปิด `JARVIS_SECURE_MODE=true` โดยลืมตั้ง Token ผู้รู้ซอร์สโค้ดใช้ค่า Default เจาะผ่านได้ทันที | บังคับให้เมื่อเปิด `JARVIS_SECURE_MODE=true` แต่ไม่มี `JARVIS_SECURITY_TOKEN` ต้องปฏิเสธคำขอ (Fail-Closed) ไม่ใช้ค่าคงที่ตายตัว |
| **P1-03** | `jarvis_core/database.py:45, 77-85` | `ThreadSafeDB`, `_LockedConnection.__exit__` | `__exit__` เรียกเพียง `commit()`/`rollback()` แต่ไม่ปิด `self._conn.close()` และบรรทัด 45 เรียก `PRAGMA journal_mode=WAL` นอก `_lock` | ทุกคำสั่ง `with ThreadSafeDB.connect(...) as conn:` เปิด SQLite Connection ใหม่ทิ้งค้างไว้ ทำให้เกิด Handle/Memory Leak บนเครื่อง RAM 8GB | ปิด `self._conn.close()` ใน `finally` ของ `__exit__` และครอบ `PRAGMA` ภายใต้ `cls._lock` |
| **P1-04** | `jarvis_core/crypto_manager.py:12, 30-46` | `JarvisCryptoManager` | 1) Hardcode พาธ `"c:/JARVIS/data/.jarvis_crypto.key"`<br>2) เมื่อ `encrypt_data()` เกิด Exception จะคืนค่า `data` ดิบ (Plaintext) กลับไปบันทึกเงียบๆ | พังเมื่อย้ายโฟลเดอร์หรือรันบน Linux Server และเสี่ยงบันทึกประวัติแชทเป็น Plaintext โดยไม่รู้ตัว | คำนวณพาธอิงจาก `BASE_DIR` / Env Var และโยน Exception (หรือปฏิเสธการคืน Plaintext) เมื่อเข้ารหัสล้มเหลว |
| **P1-05** | `jarvis_watchdog.py:24`<br>`jarvis_core/config.py:49-51` | `send_line_alert()`, Config Constants | ชื่อตัวแปร `.env` ไม่ตรงกัน: `LINE_USER_ID` vs `LINE_OWNER_USER_ID`, `HA_URL` vs `HOME_ASSISTANT_URL`, `HA_TOKEN` vs `HOME_ASSISTANT_TOKEN`, `WEATHER_API_KEY` vs `OPENWEATHER_API_KEY` | ระบบแจ้งเตือนเมื่อ Mainframe ล่มทาง LINE ไม่ทำงานเลย และโมดูลที่อ่าน `jarvis_core.config` เชื่อมต่อ Home Assistant / Weather ไม่ได้ | รองรับทั้งชื่อหลักตาม `.env.example` และชื่อเดิมเป็น Fallback (`os.getenv("LINE_OWNER_USER_ID") or os.getenv("LINE_USER_ID")`) |
| **P1-06** | `jarvis_core/ai_router.py:879-980, 1001-1036` | `call_nachapol_core()` | 1) แก้ไข `messages[0]["content"]` ของผู้เรียกแบบ In-Place ซ้ำทุกเทิร์น<br>2) ดักคำสลับโมเดลกว้างเกินไป เช่น มีคำว่า `"ใช้"` คู่กับ `"gemini"` หรือ `"openai"` ในประโยคคำถามทั่วไป | 1) System Prompt บวมสะสมจนเกินโควตา Token<br>2) ถามความรู้ทั่วไปเรื่องการใช้ OpenAI/Gemini แล้วระบบเข้าใจผิดไปเปลี่ยนโมเดลหลักแทนการตอบคำถาม | สำเนารายการ `messages` ก่อนฉีดบริบทเสริม และรัดกุมเงื่อนไขคำสั่งสลับโมเดลให้ตรวจจับเฉพาะวลีสั่งเปลี่ยนโมเดลโดยตรง |
| **P1-07** | `modules/jarvis_circuit_breaker.py:21-72` | `APICircuitBreaker` | ไม่มี `threading.Lock` ป้องกัน Race Condition เมื่อหลายเธรดเรียกพร้อมกัน และในสถานะ `HALF_OPEN` หากเกิด Error อื่นที่ไม่ใช่ HTTP/Timeout จะค้างอยู่ใน `HALF_OPEN` ตลอดไป | สถานะวงจรผิดพลาดเมื่อรัน `AgentCouncil` แบบขนาน | เพิ่ม `threading.Lock()` และจัดการสถานะ `HALF_OPEN` ให้กลับสู่ `OPEN` เมื่อเกิดความล้มเหลว |
| **P1-08** | `modules/jarvis_slm_bridge.py:93-110, 192, 241-273` | `JarvisCoreBridge` | 1) `_call_worker_rpc` ใช้ `stdout.readline()` แบบไม่มี Timeout ภายใต้ `_rpc_lock` เดียว<br>2) `torch.load(..., weights_only=False)` เสี่ยง Unsafe Pickle Deserialization<br>3) โหมด `in_process` โหลดแค่ `jarvis_ckpt.pt` ตัวเดียวแต่รายงานชื่อ `persona` ตามที่ขอ | 1) หาก Worker ค้าง เธรดทั้งหมดของ Swarm จะค้างตามถาวร<br>2) ความเข้าใจคลาดเคลื่อนว่าแต่ละ Persona ใช้โมเดลแยกกันในโหมด `in_process` | เพิ่มกลไก Timeout สำหรับการอ่านผลลัพธ์จาก Worker, ใช้ `weights_only=True` (พร้อม Fallback เฉพาะไฟล์ในคลังที่ตรวจสอบแล้ว), และระบุใน Metadata อย่างชัดเจนเมื่อใช้ Shared Checkpoint |
| **P1-09** | `jarvis.py:4383` vs `4711`<br>`modules/dynamic_island.py:2761` vs `2812` | `activate_ha_scene_operation()`, `DynamicIsland.contextMenuEvent()` | ประกาศฟังก์ชัน/เมธอดชื่อซ้ำกันในไฟล์เดียวกัน ทำให้ตัวแรกถูกทับเป็น Dead Code | พฤติกรรมสับสนในการบำรุงรักษาและสูญเสียการตรวจสอบ Token ในเวอร์ชันแรกของ `activate_ha_scene_operation` | รวมตรรกะที่ดีที่สุดไว้เป็นฟังก์ชันเดียวและลบตัวที่ถูกทับทิ้ง |
| **P1-10** | `tests/test_cloud_friday_bot.py:16`<br>`tests/test_jarvis_discord_adapter.py:209-211`<br>`tests/test_automation_agent.py:52-76`<br>`tests/test_tool_dispatcher.py:28` | ชุดทดสอบอัตโนมัติ (Baseline Pytest) | 1) `test_cloud_friday_bot.py` อ้างไฟล์ `friday_bot.py` ซึ่งเปลี่ยนชื่อเป็น `friday_cloud_bot.py` แล้ว<br>2) `test_jarvis_discord_adapter.py` ใช้ Snowflake ตายตัวจาก 20 พ.ย. 2026 พอพ้น 14 วันจึงตกเงื่อนไข Bulk-Delete<br>3) `test_automation_agent.py` กด `Ctrl+V` และเปิด `calc.exe` + PyQt6 Overlay จริงบนจอผู้ใช้จนค้าง<br>4) `test_tool_dispatcher.py` รอ HUD Approval จริง 25 วินาทีจน Timeout | รัน `pytest` ทั้งชุดไม่ได้ (ค้างและ Error) ขัดต่อข้อกำหนด Baseline Tests ของ Phase A | แก้พาธเป็น `friday_cloud_bot.py`, สร้าง Snowflake ตามเวลาปัจจุบันในเทสต์, Mock การกดคีย์บอร์ด/เปิดโปรแกรมจริงใน Unit Test, และลด/Mock เวลารอ HUD Approval เมื่อรันในโหมด Automated Test |
| **P1-11** | `requirements.txt`<br>`advanced_subsystem_core/core/healing/synthesizer.py:43` | Dependency Specification | 1) แพ็กเกจทั้งหมดใน `requirements.txt` ไม่ได้กำหนดกรอบเวอร์ชันขั้นต่ำ/สูงสุด และขาดแพ็กเกจที่โค้ดเรียกใช้จริง (`SpeechRecognition`, `ddgs`, `PyMuPDF`, `mss`, `pygetwindow`, `yt-dlp`, `pytest`)<br>2) `synthesizer.py:43` สั่ง `import astor` โดยไม่ได้ใช้งานจริงและไม่มีใน `requirements.txt` | ติดตั้งสภาพแวดล้อมซ้ำบนเครื่องใหม่หรือ CI ไม่สมบูรณ์ และ `synthesize_patch()` พังด้วย `ModuleNotFoundError: No module named 'astor'` | ลบ `import astor` ที่ไม่ได้ใช้ออก (ใช้ `ast.unparse` มาตรฐานของ Python 3.10 แทน) และปรับปรุง `requirements.txt` ให้ครบถ้วนสอดคล้องกับระบบจริงพร้อมแยกหมวดหมู่อย่างชัดเจน |
| **P1-12** | `run_jarvis.bat:83-84, 110, 138` | Windows Boot Script | 1) สั่ง `del /q *.log` และ `del /q "logs\*.log"` ทุกครั้งที่เปิดเครื่อง<br>2) แสดงข้อความจำลองว่า ChromaDB/Named Pipe ออนไลน์ก่อนสตาร์ทจริง<br>3) สั่ง `pip install` อัตโนมัติเงียบๆ ตอนบูต | ประวัติ Log ก่อนเกิด Crash ถูกลบทิ้งหมดทุกครั้งที่รีบูต และเสี่ยงแพ็กเกจเปลี่ยนเวอร์ชันเองโดยไม่ตั้งใจ | เปลี่ยนจากการลบ Log ทิ้งเป็นการเก็บสำรอง/จำกัดขนาด (Log Preservation) และตรวจเช็กแพ็กเกจโดยไม่แอบแก้ไขสภาพแวดล้อมเงียบๆ |

---

### 🟡 P2 — Medium (สถาปัตยกรรมผูกติด / ประสิทธิภาพบนเครื่อง RAM 8GB / Deprecated APIs)

1. **Monolithic God File (`jarvis.py` — `12,894` บรรทัด, `329` ฟังก์ชัน, `108` imports):** รวม Lifecycle, LangGraph, Flask API, Home Assistant, LINE Bot, Vision, Memory, OS Control และ HTML Dashboard Routes ไว้ในไฟล์เดียว *(กำหนดแผนแยกโมดูลใน Phase B)*
2. **Duplicate Subsystem Implementations ระหว่าง `jarvis.py` กับ `jarvis_core/`:** ฟังก์ชัน `perform_system_boot_sequence`, `execute_boot_automation`, `format_tool_response`, `guardrail_validation`, `execute_tool_call`, `run_dynamic_tool`, `update_core_telemetry` และ Flask App (`jarvis_core/web_app.py`) ถูกเขียนซ้ำ 2 ที่และเริ่มมีโค้ดไม่ตรงกัน
3. **Database & Memory Sprawl (ฐานข้อมูลกระจัดกระจาย 5 แห่ง):** ข้อมูลความจำและ Knowledge Graph กระจายอยู่ใน `data/jarvis.db`, `data/jarvis_memory.db` (`1.28 GB`), `data/jarvis_knowledge_graph.db`, `learned_data/knowledge.db`, และ `jarvis_vector_db/chroma.sqlite3` (`204 MB`) โดยไม่มี Unified Storage Interface *(กำหนดรวมศูนย์ใน Phase D)*
4. **Import-Time Heavy Model Warmup บนเครื่อง RAM 8GB (`modules/local_engine.py:48-52`, `modules/jarvis_vad_bargein.py:101-106`):** การ import `local_engine` สตาร์ทเธรดโหลดโมเดล STT ทันที และ `jarvis_vad_bargein` โหลด `snakers4/silero-vad` ผ่าน `torch.hub.load(..., trust_repo=True)` จากอินเทอร์เน็ต
5. **Deprecated Third-Party SDKs (`19` จุดในโค้ด):**
   - `google.generativeai` (ถูกประกาศเลิกพัฒนาเพื่อย้ายไป `google-genai`) ใน `jarvis_core/ai_router.py:470`, `modules/jarvis_rag_engine.py:5`, `modules/jarvis_memory_distiller.py:4`, `modules/jarvis_computer_agent.py:22`, `jarvis_agents/jarvis_multi_agent.py:12`
   - `PyPDF2` ใน `modules/jarvis_doc_parser.py:8` (ควรใช้ `pypdf` หรือ `pymupdf` ที่มีอยู่แล้ว)
   - `duckduckgo_search` ใน `jarvis_core/research_service.py:88`, `modules/jarvis_knowledge_harvester.py:9` (ควรใช้ `ddgs` พร้อม Fallback เหมือนใน `jarvis.py:77`)
   - `asyncio.get_event_loop()` ในเธรด Flask ของ `shadow_broker/api.py:43` และ `tactical_command/api.py:21` และ `datetime.utcnow()` ใน `tactical_command/aegis_space.py:90`
6. **Hardcoded Paths & Localhost Endpoints (`58` จุดสำหรับ `localhost`/`127.0.0.1` และพาธ `c:/JARVIS`):** เช่น `jarvis_core/cognitive/knowledge_graph.py:28`, `jarvis_core/cognitive/tool_factory.py:41, 73`, `dynamic_tools/active_mission.py:64`, `jarvis_core/ai_router.py:648, 818` (`http://localhost:11434`), `modules/dynamic_island.py` (`127.0.0.1:5050`) *(กำหนดปรับเป็น Configurable Endpoints ใน Phase B & E)*
7. **Always-On Cloud Wake Word (`jarvis_core/wake_word.py:69`):** ส่งเสียงพูดทุกท่อนที่ดังเกิน Threshold ไปประมวลผลที่ Google Web Speech API ฟรีตลอดเวลา ทำให้พึ่งพาอินเทอร์เน็ตและส่งเสียงในห้องออกสู่ภายนอก *(กำหนดปรับปรุงใน Phase D)*
8. **RAG Prompt Injection Exposure (`modules/jarvis_rag_engine.py:70-83`):** นำข้อความดิบจากเอกสารภายนอกมาต่อรวมใน Prompt โดยไม่มีกรอบ Delimiter ป้องกันคำสั่งแฝงในเอกสาร
9. **SSRF & Unbounded Camera Stream Dict (`shadow_broker/api.py:24-30`):** รับพารามิเตอร์ `?src=` ใดก็ได้เข้า `CameraStreamer(stream_url=src)` และเก็บสะสมใน `cv_streamers` โดยไม่มีเพดานจำนวน

---

### 🟢 P3 — Low (Dead Code / Code Hygiene / Documentation Claims)

1. **Unreferenced Non-Entrypoint Modules & Scripts (`59` ไฟล์):** เช่น `jarvis_core/self_healing.py`, `modules/jarvis_agents.py`, `modules/jarvis_core_model.py`, `modules/jarvis_core_tokenizer.py`, `overlay/*` (ชุด UI PySide6 เดิมที่ไม่ได้เชื่อมกับ Mainframe ปัจจุบัน) และสคริปต์ตรวจสอบชั่วคราวใน `scripts/` (`check_db.py`, `check_memory_dbs.py` ซึ่งใช้ `f"SELECT * FROM {t}"` กับชื่อตารางจาก `sqlite_master`)
2. **Global Warning Suppression & Broad Exception Swallowing:** `warnings.filterwarnings("ignore")` ที่ `jarvis.py:173`, Bare `except:` จำนวน `31` จุด และ `except ...: pass` จำนวน `423` จุดทั่วโปรเจกต์ ทำให้ตรวจจับบั๊กเงียบได้ยาก
3. **1ms Polling Spinloop ใน `modules/neural_ipc.py:255`:** `await asyncio.sleep(0.001)` ทำงานตลอดเวลาแม้ไม่มีข้อความใหม่
4. **Overstated AGI/ASI & Performance Claims ใน `README.md` และ `FUTURE_HARDWARE_ROADMAP.md` (ตามหัวข้อ 24 ของ `MASTER_DIRECTIVE.md`):**
   - `README.md` ระบุคำว่า `Super AGI`, `Phase 10 ASI Core` และ `Zero-Latency` ซึ่งเกินกว่าหลักฐานเชิงประจักษ์ของระบบ LLM Orchestration ปัจจุบัน
   - **ข้อสังเกตทางวิศวกรรมต่อ `FUTURE_HARDWARE_ROADMAP.md` (บันทึกไว้สำหรับปรับปรุงตามข้อ 24 โดยไม่เปลี่ยนรุ่นฮาร์ดแวร์ที่เจ้าของเลือก):**
     1. *คำกล่าวเกินจริงที่ต้องเปลี่ยนเป็น Measurable Targets:* "Zero-Latency", "แม่นยำ 100%", "Latency < 200ms การันตีบน Whisper Large-v3", "Continuous Vision 60 FPS ด้วย Qwen2-VL/Llama-Vision", "ภาระเครื่องเล่นเกมลดเหลือ 0%", "ความจำไม่จำกัด", "24/7/365 ไม่มีหลับไม่มีพัง" (เครื่องเซิร์ฟเวอร์เดี่ยวและ PSU เดี่ยวยังคงเป็น Single Point of Failure)
     2. *VRAM Concurrency Constraint:* `RTX 3090 24GB` โหลด `Qwen 2.5 32B 4-bit (~19–20GB)` พร้อม `Whisper Large-v3 (~4–6GB)` และ `Qwen2-VL 7B/11B (~6–9GB)` **พร้อมกันทั้งหมดใน 24GB ไม่ได้** ต้องมี GPU Resource Scheduler สลับโหลดหรือใช้รุ่น Quantized/ขนาดเล็กร่วมกัน (Phase E)
     3. *Physical Clearance & Thermal Validation (Pending Hardware Validation):* เคส `COMWORK DX4450B 4U` (ลึก 45 ซม., รองรับการ์ดจอยาวสุด 330 มม.) ในตู้แร็ค `HYPERLINK 9U` ลึก 60 ซม. — ต้องวัดความยาวการ์ด `RTX 3090` รุ่นที่จะซื้อจริง (เช่น ROG Strix/Suprim X บางรุ่นยาว 318–336 มม. อาจชนพัดลมหน้าเคส), ตำแหน่งยึดหม้อน้ำ `Thermalright AQUA ELITE 240 V3` ในเคส 4U, ระยะโค้งสายไฟ AC/LAN ด้านหลังตู้แร็ค 15 ซม., การระบายความร้อนเม็ดแรมด้านหลัง (Backplate VRAM) ของ RTX 3090 ในตู้แร็คปิดกระจกหน้า และขนาดกำลังไฟ `2U Rackmount UPS` ที่ต้องรองรับโหลดพีคของระบบ ~650–850W (`>= 1500VA / 1000W Pure Sine Wave`)

---

## 4. แผนการแก้ไขเฉพาะส่วน Phase A — Audit & Stabilization

ตามคำสั่งใน `MASTER_DIRECTIVE.md` หัวข้อ 26 และคำสั่งเจ้าของโครงการ ใน **Phase A** จะดำเนินการแก้ไขเฉพาะจุดวิกฤตด้านความเสถียร ความปลอดภัย Dependency และ Baseline Tests โดย **ไม่รื้อโครงสร้างไฟล์ขนานใหญ่ก่อนได้รับอนุมัติ Phase B** และ **รักษาฟังก์ชันเดิมทั้งหมดให้ทำงานได้ตามปกติ**:

1. **Critical Security Hardening (P0-01 ถึง P0-08, P1-01, P1-02, P1-04):**
   - รัดกุม `auth_middleware()` และ `CORS` ใน `jarvis.py`: ป้องกัน Cross-Origin Browser Attack (`Origin` check), บังคับตรวจ `JARVIS_API_TOKEN` เมื่อเรียกผ่านเครือข่ายภายนอก/Tunnel สำหรับทุก Endpoint รวมถึง `/api/mobile/*` และ `/api/where_am_i` (โดยยังคงให้ Localhost ภายในเครื่องที่ไม่มี Cross-Origin แปลกปลอมและ LAN ที่ได้รับอนุญาตทำงานได้ไม่สะดุดหากยังไม่ได้ตั้ง Token ในโหมด Dev Local, หรือบังคับตรวจทันทีเมื่อตั้ง `JARVIS_API_TOKEN` / เรียกจากภายนอก)
   - ปิดช่องโหว่ Arbitrary File Disclosure ใน `/api/internal_alert`, Path Traversal ใน `generate_new_tool_operation` / `delete_custom_tool_operation` / `RuntimeHotReloader` / `mobile_converse`, และยกเลิกการรัน `pip install` อัตโนมัติโดยไม่ขออนุมัติ
   - แก้ไข `guardrail_validation()` ทั้งใน `jarvis.py` และ `jarvis_core/tool_dispatcher.py` ให้ **ไม่เชื่อ** `user_confirmed`/`force_execute` จาก `args` ของ LLM, เปลี่ยนเป็น **Fail-Closed**, และเพิ่ม `code_interpreter`, `run_custom_script`, `generate_new_tool`, `self_patch_system` เข้า `DANGEROUS_TOOLS`
   - ปิด Auto-apply `if True:` และ Auto-approve ใน `modules/jarvis_self_patch.py` (ให้เสนอเป็น Pending Proposal รอการอนุมัติจากเจ้าของระบบตามกฎข้อ 17 & 28), เพิ่มการเรียก `BackupManager.rollback()` จริงใน `modules/jarvis_auto_healer.py`, และอุดช่องโหว่ `exec` ใน `modules/jarvis_sandbox.py` กับ `advanced_subsystem_core/core/healing/sandbox.py`
   - ปิด Default Hardcoded Secrets/PINs (`"140952"`, `"strict-jarvis-auth-token"`, `"jarvis_secret_link_2026"`), บังคับ Auth บน `GET /api/screen` & `/api/telemetry`, ปิด Arbitrary Remote Shell `exec_command` โดยค่าเริ่มต้น และเปิด `pyautogui.FAILSAFE = True` ใน `modules/jarvis_satellite_node.py`
   - ป้องกัน Silent Local-to-Cloud Failover ใน `jarvis_core/ai_router.py` เมื่อผู้ใช้เลือกโหมด Local (`ollama` / `jarviscore`) หรือ `is_offensive_cyber` และซ่อม In-Place Mutation ของ `messages`
   - ปรับ `VoiceBiometricsEngine` ไม่ให้พิมพ์ Log ยืนยันตัวตนปลอม `99.8%`
2. **Critical Stability, Resource Leak & Bug Fixes (P0-09, P1-03, P1-05, P1-07, P1-09):**
   - ป้องกัน Top-Level Import Side Effects ใน `jarvis.py` ไม่ให้แอบเปิดไมโครโฟน/เธรดเบื้องหลังเมื่อถูก `import` โดยโมดูลอื่นหรือ `pytest` (ยังคงสตาร์ทครบทุกบริการเหมือนเดิมเมื่อรัน `python jarvis.py`)
   - ปิด SQLite Connection ใน `_LockedConnection.__exit__` (`jarvis_core/database.py`) เพื่อหยุดปัญหา Handle/Memory Leak
   - แก้ไข `APICircuitBreaker` ให้ Thread-safe ด้วย `threading.Lock()`
   - เชื่อมชื่อตัวแปร `.env` ใน `jarvis_watchdog.py` (`LINE_OWNER_USER_ID`) และ `jarvis_core/config.py` (`HOME_ASSISTANT_URL`, `HOME_ASSISTANT_TOKEN`, `OPENWEATHER_API_KEY`) ให้ตรงกับ `.env.example` พร้อม Fallback ชื่อเดิม
   - ลบฟังก์ชันซ้ำซ้อนที่ถูกทับ (`activate_ha_scene_operation` ตัวเก่าใน `jarvis.py` และ `contextMenuEvent` ตัวว่างใน `modules/dynamic_island.py`)
3. **Dependency & Baseline Test Stabilization (P1-10, P1-11):**
   - ลบ `import astor` ที่ไม่ได้ใช้ใน `advanced_subsystem_core/core/healing/synthesizer.py` และจัดระเบียบ `requirements.txt` ให้ครบถ้วนตามโมดูลที่ใช้งานจริง
   - ซ่อมชุดทดสอบที่พังและค้างทั้ง 6 จุด (`test_cloud_friday_bot.py`, `test_jarvis_discord_adapter.py`, `test_automation_agent.py`, `test_tool_dispatcher.py`, `test_autonomous_thought_engine.py`, `test_voice_chat_isolation.py`) และเพิ่มชุดทดสอบ `tests/test_phase_a_stabilization.py` เพื่อยืนยันการแก้ไขด้านความปลอดภัยและเสถียรภาพทั้งหมดด้วยการรัน `pytest` จริง
