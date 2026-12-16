# J.A.R.V.I.S. Mainframe — Security Architecture & Controls

## 1. Non-Negotiable Security Guarantees
1. **HTTP / Tunnel / CSRF Protection (`jarvis_core/security/http_guard.py`):**
   - Strict CORS allowlist (no wildcard `*`).
   - Blocks untrusted browser `Origin` headers (`403 Forbidden`).
   - Detects proxied/public tunnel requests (`X-Forwarded-For`, `X-Forwarded-Host`, `Cf-Connecting-Ip`) and enforces `JARVIS_API_TOKEN` across all APIs including `/api/mobile/*`.
   - Case-insensitive header parsing (`X-JARVIS-TOKEN` / `Authorization: Bearer ...`).
2. **Tool Execution & Guardrail Fail-Closed (`jarvis_core/tool_dispatcher.py`, `modules/security_approval_gate.py`):**
   - Ignores LLM-injected `user_confirmed` / `force_execute` arguments.
   - Fails closed on guardrail exceptions; covers `code_interpreter`, `run_custom_script`, `generate_new_tool`, `self_patch_system`.
3. **Local-to-Cloud Privacy Boundary (`jarvis_core/ai_router.py`, `jarvis_core/providers/router_engine.py`):**
   - Local-only or sensitive queries NEVER silently fail over to cloud APIs unless `ALLOW_LOCAL_TO_CLOUD_FAILOVER=true` is explicitly set.
4. **RAG Prompt Injection Isolation (`jarvis_core/memory/tiered_memory.py`):**
   - Retrieved external/knowledge text is sanitized and wrapped inside `<untrusted_knowledge_data>` delimiters separated from system instructions.
5. **Distributed Nodes & Smart Home Physical Safety (`jarvis_core/distributed/node_protocol.py`, `jarvis_core/integrations/smart_home_client.py`):**
   - Per-device hashed credentials with constant-time verification, credential rotation, instant revocation, and least-privilege action allowlist (Remote Shell / Arbitrary Code Execution strictly forbidden).
   - Home Assistant runs in an isolated fault domain (Raspberry Pi 5); autonomous LLM control over physical-safety domains (`lock`, `alarm_control_panel`, `cover`, `garage`, `valve`, `siren`, `security`) is blocked without explicit human confirmation.
6. **Autonomous Evolution Safety (`jarvis_core/security/rbac_audit.py`, `modules/jarvis_self_patch.py`):**
   - Evolution cannot modify protected security modules (`security_approval_gate.py`, `http_guard.py`, `rbac_audit.py`, `node_protocol.py`, `smart_home_client.py`, `crypto_manager.py`, `code_sentinel.py`).
   - Code patches, dependency additions, permission changes, and new plugins require static analysis + isolated tests + explicit owner approval.
7. **Secrets & Privacy (`jarvis_core/crypto_manager.py`, `jarvis_core/security/rbac_audit.py`):**
   - All secrets reside in `.env` (gitignored); `.env.example` holds placeholders only.
   - `redact_secrets()` strips API keys, bearer tokens, and passwords before logging.
   - History encryption refuses silent plaintext fallback on encryption errors.
