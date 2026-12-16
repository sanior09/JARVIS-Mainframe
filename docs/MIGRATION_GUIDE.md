# J.A.R.V.I.S. Mainframe — Hardware & Server Migration Guide

## 1. Current State (Lenovo IdeaPad S340 — `LOW_RESOURCE`)
- Runs in `JARVIS_DEPLOYMENT_MODE=standalone` (`127.0.0.1:5050`).
- `DynamicHardwareGovernor` automatically selects `LOW_RESOURCE`:
  - Cloud-first AI routing (`Groq` / `Gemini`), compact local models (`3B` Q4_K_M / Nano SLM).
  - Sequential Agent Council execution, max 2 background workers, lazy package loading (`jarvis_core/__init__.py`).
  - Bounded `LineImageCache` (max 12 entries / 8MB) with automatic eviction under RAM pressure.

## 2. Migrating to Future 9U Rack Server (`MAINFRAME` — i7-12700 / 64GB DDR5 / RTX 3090 24GB)

### Step 1: Pre-Assembly Physical Validation
Complete the `Pending Hardware Validation` checklist in `FUTURE_HARDWARE_ROADMAP.md` Section 11 (verify RTX 3090 card length <= 330mm for COMWORK DX4450B, 240mm AIO radiator clearance, rack depth/airflow, and Pure Sine Wave UPS sizing).

### Step 2: Configure Environment (`.env`)
```env
JARVIS_DEPLOYMENT_MODE=local_server
JARVIS_SERVER_HOST=0.0.0.0
JARVIS_SERVER_PORT=5050
JARVIS_SERVER_URL=http://<SERVER_LAN_IP>:5050
JARVIS_REQUIRE_LOCAL_AUTH=true
JARVIS_API_TOKEN=<generate-strong-random-token>
OLLAMA_BASE_URL=http://ollama:11434
HOME_ASSISTANT_URL=http://<PI5_LAN_IP>:8123
HOME_ASSISTANT_TOKEN=<ha-long-lived-token>
```
`DynamicHardwareGovernor` will automatically detect >=48GB RAM + >=20GB VRAM and switch to **`MAINFRAME`** (`local_first`, parallel workers, local STT/Vision eligible).

### Step 3: Deploy with Docker Compose (Choose ONE GPU Engine)
```bash
# Option A: Ollama GPU profile
docker compose -f deployment/docker-compose.yml --profile gpu-ollama up -d

# Option B: vLLM GPU profile (do NOT run simultaneously with gpu-ollama on a single 24GB GPU)
docker compose -f deployment/docker-compose.yml --profile gpu-vllm up -d
```

### Step 4: Database & Checkpoint Backup / Restore
- **SQLite / Tiered Memory:** Stop writes or use `sqlite3 jarvis_memory.db ".backup backup_memory.db"` before transferring. Consider compacting legacy `jarvis_memory.db` (~1.25 GB) or migrating to PostgreSQL + `pgvector` using `PostgresBackendContract.SCHEMA_SQL` in `jarvis_core/memory/tiered_memory.py`.
- **ChromaDB & Checkpoints:** Copy `jarvis_vector_db/` and `C:\JarvisCore\models\` while services are stopped so HNSW index files stay consistent.

### Step 5: Connect Lenovo / Gaming PC as Remote Clients or Satellite Nodes
- Set `JARVIS_DEPLOYMENT_MODE=remote_client`, `JARVIS_SERVER_URL=http://<SERVER_LAN_IP>:5050`, and `JARVIS_API_TOKEN` on thin clients.
- Register each PC explicitly in `DistributedNodeRegistry` with per-device credentials and least-privilege allowlists.
