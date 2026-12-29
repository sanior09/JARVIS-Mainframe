# J.A.R.V.I.S. Operations & Memory Playbook

## 1. Memory Architecture (4 Clean Layers)
- **ChromaDB (`jarvis_vector_db/`):**
  - `personal_memories`: personal profile, owner context, private notes.
  - `jarvis_document_brain`: technical docs, PDFs, DOCX, Markdown, source code, datasheets.
  - `research_notes`: research papers, trending news, market surveys, reports.
- **SQLite (`data/`):**
  - `jarvis.db`: `user_profile`, `memories`, `episodic_memory`, `knowledge_graph`, `mobile_chat_threads`, `mobile_chat_messages`.
  - `jarvis_knowledge_graph.db`: strict high-signal `triplets` (auto-filters questions, commands, and system directives).
  - `jarvis_tiered_memory.db`: compacted `daily_summary` & `weekly_summary` records.
  - `jarvis_checkpoints.sqlite`: LangGraph conversation checkpoints.
  - `memory_core.db`: hardware telemetry history.

## 2. Automatic File Drop Folders (Zero Manual Scan)
When `jarvis.py` is running, `jarvis_auto_ingest.py` polls every **30 seconds** (near-zero CPU/RAM) and auto-routes new/updated files into the right ChromaDB bucket:
- `learned_data\`
- `docs\`
- `data\trending_news\`

Supported extensions: `.txt`, `.md`, `.pdf`, `.docx`, `.py`, `.js`, `.html`, `.css`, `.json` (max 50 MB; ignores `.tmp`, `.part`, `.crdownload`, `~$*`).

## 3. Daily Health & Verification Endpoints
- **Health JSON:** `GET /api/health` (uptime, RAM%, DB sizes, watcher alive, provider status, recent fallbacks).
- **Liveness JSON:** `GET /api/status`.
- **Memory Summaries:** `GET /api/memory/summary` and `POST /api/memory/summary` (`{"period": "daily" | "weekly" | "both"}`).
- **Automated Smoke Test Suite:** `pytest tests/test_daily_reliability_smoke.py -v` (fast offline check, zero API quota).

## 4. Core Reliability & Fallback Modules
- `jarvis_core/reliability.py`: live provider state (`ok`/`degraded`/`down`), latency, failover ring buffer.
- `jarvis_core/media_generator.py`: magic-byte validation + image fallback chain (Pollinations Flux -> Default -> optional Gemini Imagen).
- `jarvis_core/rag_ingest.py`: lazy-loaded Omni-Reader + Chroma bucket router + multi-bucket search.
- `jarvis_core/health_diagnostics.py`: lazy-loaded RAM/DB/provider payload builder.
- `jarvis_core/memory_summarizer.py`: deterministic Daily/Weekly memory compaction into `jarvis_tiered_memory.db`.
