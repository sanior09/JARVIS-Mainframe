# J.A.R.V.I.S. Mainframe — Architecture Reference

## 1. Overview
J.A.R.V.I.S. Mainframe (`C:\JARVIS`) uses a modular, hardware-adaptive architecture designed to operate safely on the current **Lenovo IdeaPad S340 (8GB RAM / MX250 2GB VRAM — `LOW_RESOURCE`)** while scaling cleanly to the future **9U Rack Server (i7-12700 / 64GB DDR5 / RTX 3090 24GB — `MAINFRAME`)**.

## 2. Core Subsystems

```mermaid
flowchart TD
    Clients["Clients: Web HUD / LINE OA / Discord / Mobile / Satellite Nodes"] --> HttpGuard["jarvis_core/security/http_guard.py (Auth, CORS, CSRF, RBAC)"]
    HttpGuard --> Mainframe["jarvis.py (Flask API + LangGraph + Observability)"]
    Mainframe --> EventBus["jarvis_core/event_bus.py (EventBus + ServiceRegistry DI)"]
    Mainframe --> Governor["jarvis_core/hardware_governor.py (LOW_RESOURCE / BALANCED / MAINFRAME)"]
    Mainframe --> Router["jarvis_core/providers/ (7 Unified Providers + Circuit Breaker + Privacy Boundary)"]
    Mainframe --> Council["jarvis_core/cognitive/swarm.py (8-Persona AgentCouncil + Conflict & Evidence Audit)"]
    Mainframe --> Memory["jarvis_core/memory/ (5-Tier Memory + RAG Injection Guard + Chroma Proxy)"]
    Mainframe --> Perception["jarvis_core/perception/ (Voice Pipeline + Event-Driven Vision)"]
    Mainframe --> GPUSched["jarvis_core/gpu_scheduler.py (24GB VRAM Lifecycle & Training Mode)"]
    Mainframe --> Nodes["jarvis_core/distributed/node_protocol.py (Per-Device Auth + Allowlist)"]
    Mainframe --> SmartHome["jarvis_core/integrations/smart_home_client.py (Fault-Isolated Pi 5 / HAOS)"]
    Router --> Registry["jarvis_core/model_registry.py & modules/jarvis_slm_bridge.py"]
```

## 3. Module Boundaries
| Package / Module | Responsibility |
|---|---|
| `jarvis_core/hardware_governor.py` | Dynamic RAM/CPU/GPU/VRAM/Storage/Network sensing, 3 profiles, hysteresis, OOM guard, memory reservations, pressure eviction callbacks |
| `jarvis_core/providers/` | Unified `BaseModelProvider` interface + 7 adapters (`Groq`, `Gemini`, `Ollama`, `JarvisCoreSLM`, `OpenAI-compatible`, `CustomLocal`, `RemoteAIServer`), bounded retry, circuit breaker, concurrency queue |
| `jarvis_core/event_bus.py` | Decoupled Pub/Sub `EventBus` & Dependency Injection `ServiceRegistry` (eliminated 5 core circular import cycles) |
| `jarvis_core/cognitive/swarm.py` | 8-persona `AgentCouncil` with specialist selection, shared-base VRAM guard, sequential/parallel execution, conflict detection, and objective evidence audit |
| `jarvis_core/model_registry.py` | Native model metadata registry, exact Transformer parameter calculator, vocab-bloat detector, and `C:\JarvisCore` architecture/checkpoint inspector |
| `jarvis_core/training_pipeline.py` | Separate Scratch vs Fine-Tuning contracts, analytical `TrainingResourceEstimator`, disjoint split validator, and `FineTuningEvaluator` (Catastrophic Forgetting detection) |
| `jarvis_core/memory/` | 5-tier memory (`WORKING`, `SHORT_TERM`, `EPISODIC`, `SEMANTIC`, `USER_APPROVED_PERSISTENT`), hybrid search, RAG prompt-injection isolation, `BoundedTTLCache`, HNSW-safe ChromaDB proxy |
| `jarvis_core/perception/` | Hardware-aware Whisper selection, WER/Latency metrics, mic control/barge-in, and consent-gated event-driven Vision pipeline |
| `jarvis_core/gpu_scheduler.py` | Multi-workload VRAM lifecycle scheduler with LRU eviction, CPU fallback, and Training Maintenance Mode |
| `jarvis_core/network_config.py` | Environment-driven `STANDALONE` / `LOCAL_SERVER` / `REMOTE_CLIENT` runtime configuration |
| `jarvis_core/distributed/` & `jarvis_core/integrations/` | Per-device authenticated Satellite Node protocol & Fault-Domain Isolated Home Assistant client |
| `jarvis_core/security/` | HTTP Auth/CSRF/Safe-Path Guard, RBAC, sliding-window rate limiter, log secret redactor, and `AutonomousEvolutionSafetyGate` |

## 4. Deployment Modes
- **Standalone (`JARVIS_DEPLOYMENT_MODE=standalone`):** Current Lenovo desktop workflow via `jarvis_watchdog.py` -> `jarvis.py`.
- **Local Server (`local_server`):** Containerized via `deployment/Dockerfile` + `deployment/docker-compose.yml` (`cpu-dev`, `gpu-ollama`, or `gpu-vllm` profile).
- **Remote Client (`remote_client`):** Thin client pointing `JARVIS_SERVER_URL` to the 9U server with mandatory `JARVIS_API_TOKEN`.
