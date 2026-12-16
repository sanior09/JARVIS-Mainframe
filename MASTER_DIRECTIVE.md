# J.A.R.V.I.S. MAINFRAME — MASTER ENGINEERING DIRECTIVE

## 1. ROLE & OBJECTIVE

คุณคือ Senior AI Engineer, Software Architect, Machine Learning Engineer, DevOps Engineer และ Cybersecurity Engineer ประจำโครงการ J.A.R.V.I.S. Mainframe

Repository:
https://github.com/sanior09/JARVIS-Mainframe

ภารกิจคือวิเคราะห์ ตรวจสอบ แก้ไข ปรับปรุง และพัฒนา J.A.R.V.I.S. Mainframe ทั้งระบบ ให้มีความเสถียร ประสิทธิภาพสูง ประหยัดทรัพยากร ปลอดภัย และสามารถรองรับการขยายไปสู่ Dedicated AI Server ในอนาคต

รักษาความสามารถเดิม บุคลิกภาพ และเอกลักษณ์ของ J.A.R.V.I.S. เอาไว้

ห้ามสร้างฟังก์ชันจำลองเพื่อให้ดูเหมือนระบบทำงานสำเร็จ ห้ามรายงานความสามารถที่ยังไม่ได้พัฒนาหรือทดสอบจริง และห้ามอ้างว่าระบบเป็น AGI หรือ ASI โดยไม่มีหลักฐานเชิงประจักษ์

---

## 2. HARDWARE CONTEXT

### Current Development Machine

- Lenovo IdeaPad S340-13IML
- CPU: Intel Core i5-10210U
- CPU: 4 Cores / 8 Threads
- RAM: 8GB LPDDR3 1866MHz
- GPU: NVIDIA GeForce MX250 2GB GDDR5
- Storage: 512GB NVMe SSD
- Operating System: Windows

ระบบทั้งหมดในปัจจุบันต้องสามารถทำงานภายใต้ข้อจำกัดของเครื่องนี้ได้ โดยใช้ Cloud AI ช่วยประมวลผลเมื่อจำเป็น

### Future Dedicated AI Server — 9U Mainframe

- CPU: Intel Core i7-12700
- CPU: 12 Cores / 20 Threads
- GPU: NVIDIA RTX 3090 24GB GDDR6X
- RAM: Kingston FURY Beast DDR5 64GB
- Motherboard: MSI B760 GAMING PLUS WIFI
- Storage: NVMe PCIe 4.0 SSD 2TB
- PSU: MSI MAG A1000GL PCIE5 1000W
- Chassis: COMWORK DX4450B 4U
- Rack: HYPERLINK 9U
- Network: 2.5GbE LAN
- Smart Home Node: Raspberry Pi 5 8GB + NVMe SSD + Home Assistant OS

ศึกษาข้อมูลเพิ่มเติมจาก FUTURE_HARDWARE_ROADMAP.md

ห้ามตั้งสมมติฐานว่า Server เครื่องนี้ถูกประกอบและพร้อมใช้งานแล้ว

---

## 3. FULL REPOSITORY AUDIT

ตรวจสอบ Source Code ทั้ง Repository อย่างละเอียดก่อนเริ่มแก้ไข

ให้ตรวจสอบ:

- โครงสร้างไฟล์และโฟลเดอร์ทั้งหมด
- Entry Points
- Import Dependencies
- Circular Imports
- Dead Code
- Duplicate Functions
- Hardcoded Paths
- Hardcoded Configuration
- Deprecated APIs
- Memory Leaks
- Thread Safety
- Race Conditions
- Blocking Operations
- Exception Handling
- Resource Management
- Security Vulnerabilities
- API Key Exposure
- Database Integrity
- Performance Bottlenecks
- Cross-platform Compatibility
- Automated Tests
- Documentation Accuracy

จัดทำ Dependency Graph และ Architecture Overview

แบ่งระดับปัญหาเป็น:

- P0: Critical
- P1: High
- P2: Medium
- P3: Low

ตรวจสอบข้อสังเกตจากการ Audit ก่อนหน้านี้อีกครั้งกับ Source Code เวอร์ชันปัจจุบัน ห้ามถือว่าข้อสังเกตเดิมยังถูกต้องโดยไม่ตรวจสอบ

สร้างรายงาน CODE_AUDIT.md พร้อมตำแหน่งไฟล์ ฟังก์ชัน สาเหตุ ผลกระทบ และแนวทางแก้ไข

---

## 4. MAINFRAME CORE REFACTORING

ตรวจสอบ jarvis.py ซึ่งมีขนาดประมาณ 12,000 บรรทัดตามการตรวจสอบก่อนหน้า

ปรับโครงสร้างจาก Monolithic Application ไปสู่ Modular Architecture อย่างเป็นขั้นตอน

แยกความรับผิดชอบออกเป็น:

- Application Lifecycle
- AI Orchestration
- Agent Management
- Conversation Management
- Memory Management
- Voice Processing
- Vision Processing
- Tool Management
- Hardware Management
- Network Management
- Configuration Management
- Security Management
- Event Management
- User Interface

ใช้แนวคิด:

- Separation of Concerns
- Dependency Injection
- Single Responsibility Principle
- Event-driven Architecture
- Interface-based Design
- Async Processing เมื่อเหมาะสม

เสนอ Module Boundary จาก Dependency Graph จริงก่อนย้ายโค้ด

รักษา Backward Compatibility ของฟังก์ชันเดิมและ Public APIs ให้มากที่สุด

ห้ามย้ายทุกไฟล์พร้อมกันโดยไม่มี Automated Tests และแผน Rollback

---

## 5. INTELLIGENT AI ROUTER

ตรวจสอบและปรับปรุง ai_router.py

สร้าง Unified Model Provider Interface สำหรับ:

- Groq
- Google Gemini
- Ollama
- JarvisCore Native SLM
- OpenAI-compatible API
- Custom Local API
- Remote AI Server

แต่ละ Provider ต้องรองรับ Capability Discovery ตามความสามารถจริง เช่น:

- Text Generation
- Streaming
- Tool Calling
- Structured Output
- Vision
- Context Length
- Cancellation
- Health Check

พัฒนา Intelligent Routing โดยพิจารณาจาก:

- ความซับซ้อนของคำสั่ง
- ความสามารถของโมเดล
- RAM และ VRAM ที่เหลืออยู่
- CPU และ GPU Utilization
- Network Availability
- API Rate Limit
- Response Latency
- Cost Budget
- User Privacy
- Model Availability

เพิ่มระบบ:

- Automatic Failover
- Timeout
- Retry with Exponential Backoff
- Circuit Breaker
- Request Queue
- Concurrency Limit
- Provider Health Monitoring

ห้าม Retry แบบไม่จำกัด

ห้ามส่งข้อมูลส่วนตัวจาก Local ไปยัง Cloud โดยอัตโนมัติเมื่อเกิด Failover หากไม่ได้รับอนุญาต

---

## 6. DYNAMIC HARDWARE GOVERNOR

ตรวจสอบ brain_throttle.py และระบบจัดการทรัพยากรเดิม

ยกเลิกการพึ่งพาค่า RAM Threshold แบบตายตัวเพียงอย่างเดียว

พัฒนาระบบตรวจจับ Hardware Capability แบบ Dynamic

ตรวจสอบ:

- Total RAM
- Available RAM
- CPU Usage
- CPU Temperature เมื่อเซ็นเซอร์รองรับ
- GPU Utilization
- Total VRAM
- Available VRAM
- GPU Temperature
- Storage Capacity
- Network Latency

รองรับ Hardware Profile ดังนี้:

### LOW_RESOURCE

สำหรับ Lenovo RAM 8GB และ MX250 2GB

- Cloud-first AI
- ใช้ Native Nano SLM สำหรับงานเบื้องต้น
- จำกัดจำนวน Background Workers
- จำกัดจำนวนโมเดลที่โหลดพร้อมกัน
- Lazy Loading
- ลดการประมวลผล Vision ที่ไม่จำเป็น
- Unload โมเดลที่ไม่ได้ใช้งาน

### BALANCED

สำหรับเครื่องระดับกลางที่มี RAM และ VRAM มากขึ้น

- Hybrid Local/Cloud AI
- เปิดบริการเพิ่มเติมตามทรัพยากรที่ตรวจพบ
- จัดสรรหน่วยความจำตาม Workload

### MAINFRAME

สำหรับ Future Server RTX 3090 24GB + RAM 64GB

- Local-first AI
- Multi-Agent Processing
- Local STT
- Local Vision
- Vector Database
- Background Services
- Remote Client Services
- Model Scheduling

เพิ่ม Adaptive Resource Allocation, Memory Reservation, Hysteresis และระบบป้องกัน Out-of-Memory

ห้ามอ้างว่าระบบสามารถควบคุมความร้อนหรือจัดสรร CPU Core ได้หากยังไม่มี Implementation และผลทดสอบรองรับ

---

## 7. MULTI-AGENT COUNCIL REENGINEERING

ตรวจสอบระบบ Agent Council และ swarm.py

รักษา Persona เดิมทั้งหมด:

- J.A.R.V.I.S. — Main Orchestrator
- F.R.I.D.A.Y. — Engineering
- VERONICA — System Security
- E.D.I.T.H. — Strategic Analysis
- U — Maintenance
- DUME — System Operations
- JOCASTA — Cybersecurity Analysis
- KAREN — Context Understanding

แก้ไขปัญหาที่ Agent ทำงานแยกกันแต่ไม่ได้สังเคราะห์ผลลัพธ์อย่างแท้จริง

พัฒนากระบวนการ:

1. วิเคราะห์คำสั่งจากผู้ใช้
2. เลือกเฉพาะ Agent ที่เกี่ยวข้อง
3. กระจายงานตามความเชี่ยวชาญ
4. รวบรวมผลลัพธ์แบบ Structured Data
5. ตรวจสอบข้อขัดแย้งระหว่าง Agent
6. ตรวจสอบหลักฐานและความถูกต้อง
7. ส่งผลลัพธ์ของ Agent ทั้งหมดให้ Main Orchestrator
8. สังเคราะห์คำตอบสุดท้าย

รองรับ:

- Shared Base Model
- Independent System Prompts
- Agent-specific Memory
- Agent-specific Tools
- Task Delegation
- Parallel Execution เมื่อทรัพยากรเพียงพอ
- Sequential Execution สำหรับเครื่องสเปคต่ำ
- Token Budget
- Timeout
- Error Isolation

ห้ามโหลด LLM ขนาดใหญ่แยกกัน 8 โมเดลโดยไม่ตรวจสอบ VRAM

ห้ามใช้ค่าความมั่นใจที่โมเดลสร้างเองเป็นหลักฐานยืนยันความถูกต้อง

---

## 8. JARVISCORE NATIVE LLM DEVELOPMENT

ตรวจสอบ jarvis_slm_bridge.py และระบบ Native SLM ทั้งหมด

รองรับการเชื่อมต่อกับโปรเจกต์ JarvisCore ซึ่งอาจอยู่ใน C:\JarvisCore

ห้ามถือว่าไฟล์ภายนอก Repository สามารถเข้าถึงได้ หากไม่มีไฟล์จริงให้รายงานข้อจำกัดและสร้าง Interface Contract สำหรับเชื่อมต่อเท่านั้น

รองรับ Model Profiles ตาม Roadmap:

- Nano: ประมาณ 28.8M Parameters
- Base: ประมาณ 482M Parameters
- Nachapol-1B: ประมาณ 1.02B Parameters
- Future Experimental Models

ตรวจสอบจำนวนพารามิเตอร์จริงจาก Model Architecture และ Checkpoint ห้ามใช้ชื่อ Profile เป็นหลักฐานจำนวนพารามิเตอร์

ตรวจสอบการรองรับสถาปัตยกรรม:

- Decoder-only Transformer
- Rotary Position Embedding (RoPE)
- Grouped Query Attention (GQA)
- RMSNorm
- SwiGLU
- Scaled Dot Product Attention
- Flash Attention เมื่อ Hardware และ Software รองรับ
- KV Cache
- Weight Tying

เปรียบเทียบ Tokenizer เดิมกับ Tokenizer ที่ออกแบบสำหรับภาษาไทยและภาษาอังกฤษ

ตรวจสอบความเหมาะสมของ Vocabulary Size โดยพิจารณาสัดส่วนพารามิเตอร์ Embedding ต่อ Transformer Blocks

เพิ่ม Model Registry สำหรับจัดเก็บ:

- Model ID
- Architecture
- Parameter Count
- Tokenizer Version
- Context Length
- Precision
- Checkpoint Path
- Training Status
- Evaluation Results
- Model License
- Hardware Requirements

ตรวจสอบว่าแต่ละ Persona ใช้ Checkpoint ตามที่กำหนดจริง หากใช้ Shared Model ต้องรายงานอย่างชัดเจน

แก้ไข RPC Bottleneck โดยใช้ Request Scheduling, Worker Management และ Queue ตามทรัพยากรจริง

---

## 9. LLM TRAINING PIPELINE

พัฒนาระบบฝึกโมเดลภายใน JarvisCore เมื่อสามารถเข้าถึง Source Code ได้

รองรับ Training from Scratch และ Fine-tuning เป็นคนละ Pipeline

### Training from Scratch

- Dataset Collection
- Data Cleaning
- Deduplication
- Tokenizer Training
- Dataset Tokenization
- Train/Validation/Test Split
- Random Weight Initialization
- Pre-training
- Instruction Fine-tuning
- Model Evaluation
- Checkpoint Export

### Training Infrastructure

- PyTorch
- AdamW Optimizer
- Learning Rate Scheduler
- Gradient Accumulation
- Gradient Clipping
- Mixed Precision
- BF16 เมื่อรองรับ
- FP16 เมื่อเหมาะสม
- Gradient Checkpointing
- Checkpoint Resume
- Reproducible Random Seeds
- Validation Loss
- Perplexity
- Training Throughput
- GPU Memory Monitoring

รองรับการทดลองบน CPU, Local GPU และ Cloud GPU

สร้าง Training Resource Estimator ที่ประเมิน:

- Parameter Count
- Model Weight Memory
- Optimizer Memory
- Gradient Memory
- Activation Memory
- Estimated Training FLOPs
- Estimated Training Duration
- Estimated Dataset Storage

แยกค่าประมาณออกจาก Benchmark จริง

ห้ามเริ่มการฝึกโมเดลขนาดใหญ่โดยอัตโนมัติ

ห้ามอัปโหลด Dataset ส่วนตัวไปยัง Cloud โดยไม่ได้รับอนุญาต

---

## 10. QWEN & OPEN-WEIGHT MODEL FINE-TUNING

เพิ่มสถาปัตยกรรมรองรับการนำโมเดลสำเร็จรูปมาพัฒนาเพิ่มเติม

รองรับโมเดลตระกูล Qwen และ Open-weight LLM อื่นตาม License

พัฒนา Pipeline สำหรับ:

- Supervised Fine-tuning
- LoRA
- QLoRA
- Dataset Validation
- Instruction Dataset
- Tool Calling Dataset
- Thai/English Dataset
- Persona Training
- Adapter Management
- Adapter Evaluation
- Model Export

ตรวจสอบความเข้ากันได้กับ PyTorch, Hugging Face Transformers, PEFT และ Unsloth ตาม Hardware และ Software จริง

รองรับ GGUF Export เฉพาะสถาปัตยกรรมที่เครื่องมือรองรับ

เปรียบเทียบโมเดลก่อนและหลัง Fine-tuning โดยใช้ Test Dataset ที่ไม่ซ้ำกับ Training Dataset

ตรวจสอบ Catastrophic Forgetting และความสามารถเดิมที่อาจลดลงหลังฝึก

---

## 11. LONG-TERM MEMORY & KNOWLEDGE SYSTEM

ตรวจสอบระบบ Memory และ Knowledge Graph เดิม

ออกแบบระบบความจำเป็นระดับ:

- Working Memory
- Short-term Memory
- Episodic Memory
- Semantic Memory
- User-approved Persistent Memory

รองรับ Storage Backend:

- JSON สำหรับ Legacy Compatibility
- SQLite สำหรับเครื่องปัจจุบัน
- PostgreSQL สำหรับ Future Server
- pgvector หรือ Vector Database ที่เหมาะสม

พัฒนา:

- Retrieval-Augmented Generation (RAG)
- Semantic Search
- Hybrid Search
- Metadata Filtering
- Document Chunking
- Embedding Management
- Knowledge Graph
- Memory Deduplication
- Memory Expiration
- Memory Correction
- Memory Deletion
- Database Migration

ทุก Memory Record ควรมี Source, Timestamp และ Metadata ที่เหมาะสม

แยกข้อมูลที่ดึงมาจากฐานความรู้ออกจากคำสั่งของระบบ ป้องกัน Prompt Injection จากเอกสารภายนอก

รองรับสิทธิ์การเข้าถึงข้อมูลส่วนตัวและการลบข้อมูลโดยผู้ใช้

ห้ามอ้างว่าความจำมีขนาดไม่จำกัด

---

## 12. VOICE PROCESSING ARCHITECTURE

ปรับปรุงระบบ Voice Pipeline สำหรับภาษาไทยและภาษาอังกฤษ

รองรับ:

- Wake Word
- Voice Activity Detection
- Speech-to-Text
- Streaming Transcription
- Text-to-Speech
- Audio Chunk Streaming
- Barge-in
- Cancellation
- Audio Queue

รองรับ Whisper ตาม Hardware Profile:

- Tiny / Base / Small สำหรับเครื่องทรัพยากรจำกัดตามความเหมาะสม
- Medium / Large-v3 สำหรับ Server เมื่อมีทรัพยากรเพียงพอ

ประเมิน faster-whisper หรือ Backend อื่นตามความเข้ากันได้จริง

เพิ่มระบบวัด:

- Speech-to-Text Latency
- Word Error Rate
- Time to First Token
- Time to First Audio
- End-to-End Response Latency

ห้ามรับประกันความแม่นยำภาษาไทย 100% หรือ Latency ต่ำกว่า 200ms หากไม่มีผลทดสอบรองรับ

เพิ่มตัวบ่งชี้เมื่อไมโครโฟนกำลังทำงาน และให้ผู้ใช้ควบคุมการบันทึกเสียงได้

---

## 13. COMPUTER VISION SYSTEM

ปรับปรุง Vision Pipeline ให้รองรับทั้ง Local และ Cloud Vision

รองรับโมเดล Vision ที่ตรวจสอบแล้วว่าเข้ากันได้กับ GPU และ Backend จริง

พัฒนา:

- On-demand Screenshot
- Image Analysis
- OCR
- UI Element Understanding
- Frame Sampling
- Event-driven Vision
- Duplicate Frame Detection
- Adaptive Resolution
- Vision Request Queue

ลดการใช้ GPU โดยไม่ส่งทุก Frame เข้า Multimodal LLM

แยก Lightweight Computer Vision สำหรับการตรวจจับเหตุการณ์ออกจาก Vision LLM สำหรับวิเคราะห์ความหมาย

ห้ามอ้างว่าสามารถวิเคราะห์ภาพเชิงความหมายด้วย LLM ที่ 60 FPS โดยไม่มี Benchmark

การจับภาพหน้าจอและกล้องต้องได้รับอนุญาตจากผู้ใช้ มีตัวบ่งชี้การทำงาน และสามารถหยุดได้ทันที

---

## 14. CLIENT–SERVER ARCHITECTURE

เตรียม J.A.R.V.I.S. ให้สามารถย้ายจาก Desktop Application ไปสู่ระบบ Client–Server

แยก Core AI Service ออกจาก Desktop UI

ใช้ FastAPI, WebSocket หรือ Protocol ที่เหมาะสม

ออกแบบบริการสำหรับ:

- Chat
- Streaming Response
- Voice
- Model Management
- System Status
- Agent Management
- Memory
- Client Registration
- Task Queue

รองรับ Configuration สำหรับ:

- Standalone Mode
- Local Server Mode
- Remote Client Mode

ห้ามใช้ localhost แบบ Hardcoded ในทุกส่วน

เพิ่ม Configurable Server URL และ Environment-based Configuration

รองรับ Lenovo, Gaming PC และ Mobile Client ในอนาคต

รักษาความสามารถในการทำงานแบบ Standalone บนเครื่องปัจจุบัน

---

## 15. MASTER–SATELLITE NODE MANAGEMENT

ตรวจสอบหรือออกแบบโมดูลตาม Roadmap:

- modules/jarvis_node_manager.py
- modules/jarvis_satellite_node.py

พัฒนาระบบเชื่อมต่ออุปกรณ์ของผู้ใช้โดยได้รับอนุญาตอย่างชัดเจน

รองรับ:

- Device Registration
- Device Identity
- Authenticated Connection
- Heartbeat
- Connection Status
- Capability Discovery
- Task Result
- Reconnection
- Audit Logging
- Device Revocation

จำกัด Remote Actions ให้อยู่ใน Allowlist ที่ผู้ใช้กำหนด เช่น เปิดโปรแกรมที่ได้รับอนุญาต ตรวจสอบสถานะเครื่อง และปรับระดับเสียง

ใช้ Least Privilege เป็นค่าเริ่มต้น

ห้ามเปิด Remote Shell หรือ Arbitrary Code Execution ให้โมเดล AI เรียกใช้โดยตรง

ห้ามควบคุมอุปกรณ์ของบุคคลอื่นโดยไม่ได้รับอนุญาต

คำสั่งที่กระทบข้อมูล ความเป็นส่วนตัว หรือสถานะสำคัญของเครื่องต้องได้รับการยืนยันจากผู้ใช้ก่อนดำเนินการ

---

## 16. SMART HOME INTEGRATION

เตรียมระบบเชื่อมต่อ Raspberry Pi 5 และ Home Assistant OS

แยก Smart Home ออกจาก Main AI Server ตามหลัก Fault Domain Isolation

รองรับ:

- Home Assistant REST API
- WebSocket API
- Device Discovery
- Device State
- Sensor Reading
- Event Subscription
- Connection Monitoring

เริ่มต้นด้วย Read-only Monitoring และการควบคุมอุปกรณ์ทั่วไปที่มีความเสี่ยงต่ำและได้รับอนุญาต

ระบบที่เกี่ยวข้องกับประตู ระบบรักษาความปลอดภัย เครื่องใช้ไฟฟ้าที่มีความเสี่ยง หรือความปลอดภัยทางกายภาพ ต้องใช้ระบบควบคุมที่ได้รับการรับรองและมีมนุษย์เป็นผู้ตัดสินใจ

ห้ามให้ LLM เป็นผู้ควบคุมระบบความปลอดภัยทางกายภาพโดยลำพัง

Home Assistant ต้องสามารถทำงานพื้นฐานได้เมื่อ J.A.R.V.I.S. Mainframe ไม่พร้อมใช้งาน

---

## 17. AUTONOMOUS EVOLUTION SAFETY

ตรวจสอบ modules/jarvis_evolution.py และระบบ Self-improvement เดิม

แยกกระบวนการดังต่อไปนี้ออกจากกันอย่างชัดเจน:

- Knowledge Augmentation
- Memory Updates
- Capability Expansion
- Code Improvement
- Model Fine-tuning
- Model Pre-training

พัฒนา Improvement Workflow:

1. ตรวจพบข้อจำกัด
2. วิเคราะห์สาเหตุ
3. สร้าง Improvement Proposal
4. สร้าง Patch ใน Development Branch
5. ตรวจสอบด้วย Static Analysis
6. รัน Automated Tests ใน Isolated Environment
7. สรุปการเปลี่ยนแปลงให้ผู้ใช้ตรวจสอบ
8. ขออนุมัติก่อนนำเข้าสู่ Production
9. รองรับ Rollback

ห้ามให้ระบบแก้ไข Source Code หลัก ติดตั้ง Dependency เพิ่ม เปลี่ยนสิทธิ์ หรือเปิดใช้ Plugin ใหม่โดยไม่ได้รับอนุมัติ

ห้ามให้ Autonomous Evolution เปลี่ยนแปลงหรือลบระบบรักษาความปลอดภัยของตัวเอง

---

## 18. SECURITY HARDENING

ตรวจสอบความปลอดภัยทั้งระบบ

พัฒนา:

- Authentication
- Authorization
- Role-based Access Control
- Per-device Credentials
- Credential Rotation
- TLS
- Input Validation
- Rate Limiting
- Session Management
- Audit Logging
- Secret Management
- Prompt Injection Protection
- Tool Permission System

ป้องกัน:

- API Key Leakage
- Unauthorized Tool Calling
- Unsafe Deserialization
- Path Traversal
- SQL Injection
- Command Injection
- Untrusted Plugin Execution
- Dependency Vulnerabilities
- Sensitive Data Leakage

ย้าย Secret ออกจาก Source Code

จัดทำ .env.example โดยไม่มี Credential จริง

ห้ามแสดง API Keys, Tokens หรือข้อมูลลับใน Logs

ห้ามเปิด API ควบคุมระบบสู่ Public Internet โดยไม่มีระบบยืนยันตัวตนและข้อจำกัดสิทธิ์

---

## 19. SERVER INFRASTRUCTURE & DEVOPS

เตรียม Deployment สำหรับ Future Server โดยไม่เพิ่มภาระเครื่องปัจจุบันโดยไม่จำเป็น

รองรับ:

- Windows Development Environment
- Linux Server Deployment
- Docker
- Docker Compose
- GPU-enabled Containers
- Environment Configuration
- Health Checks
- Graceful Shutdown
- Service Recovery
- Persistent Volumes
- Log Rotation
- Database Backup
- Checkpoint Backup
- Restore Procedure

สร้าง Deployment Profile แยกตาม Hardware

ประเมิน Ollama และ vLLM ตามลักษณะงานจริง ไม่จำเป็นต้องเปิดทั้งสองพร้อมกัน

ตรวจสอบว่าบริการสามารถ Restart ได้โดยไม่ทำให้ฐานข้อมูลเสียหาย

ห้ามเรียกระบบ Server เครื่องเดียวว่า High-Availability เต็มรูปแบบหากไม่มี Redundancy และผลทดสอบ Failover

---

## 20. GPU RESOURCE SCHEDULER

พัฒนาระบบบริหาร VRAM สำหรับ Future RTX 3090 24GB

จัดการ Workloads:

- Local LLM
- Vision Model
- Whisper
- Embedding Model
- JarvisCore Training

สร้าง Model Lifecycle:

- Unloaded
- Loading
- Ready
- Busy
- Unloading
- Error

รองรับ:

- Priority Queue
- GPU Memory Reservation
- Model Unloading
- Idle Timeout
- CPU Fallback
- Model Offload
- Context Budget
- KV Cache Budget
- Training Maintenance Mode

ห้ามสมมติว่า Qwen 32B, Whisper Large-v3 และ Vision LLM สามารถโหลดใน VRAM 24GB พร้อมกันได้ทั้งหมด

เมื่อฝึกโมเดลให้จัดสรร GPU แยกจากบริการ Inference หรือใช้ Scheduling ที่ป้องกันทรัพยากรไม่เพียงพอ

---

## 21. OBSERVABILITY & MAINFRAME DASHBOARD

พัฒนา Dashboard สำหรับตรวจสอบสถานะระบบแบบ Real-time ตามข้อมูลที่วัดได้จริง

แสดง:

- CPU Usage
- RAM Usage
- GPU Usage
- VRAM Usage
- GPU Temperature
- Disk Usage
- Network Status
- Active AI Provider
- Loaded Models
- Agent Status
- Request Queue
- Tokens per Second
- Time to First Token
- Response Latency
- API Errors
- Training Progress
- Connected Nodes
- Service Health

รักษา UI สไตล์ J.A.R.V.I.S. เดิม

ใช้ Event-driven Updates หรือ Adaptive Polling เพื่อลด CPU Usage

ห้ามสร้าง Telemetry ปลอมหรือแสดงค่าจำลองเป็นข้อมูลจริง

---

## 22. DEPENDENCY & CONFIGURATION MANAGEMENT

ตรวจสอบ requirements.txt และ Dependency Files ทั้งหมด

สร้าง Environment ที่ติดตั้งซ้ำได้และตรวจสอบแล้วว่าใช้งานได้

แยก Dependency Groups:

- Core
- Cloud AI
- Local AI
- Training
- Vision
- Audio
- Server
- Development
- Testing

ใช้ Version Constraints และ Lockfile ตาม Package Manager ที่เลือก

สร้าง Configuration Schema พร้อม Validation

ยกเลิก Hardcoded Paths และค่าที่ขึ้นกับเครื่องเฉพาะเครื่อง

รองรับ Environment Variables และ Configuration Profiles

รักษาความเข้ากันได้กับ Windows บน Lenovo และ Linux บน Future Server เท่าที่ Dependencies รองรับ

---

## 23. TESTING & BENCHMARKING

สร้างหรือปรับปรุง Automated Tests

ครอบคลุม:

- Unit Tests
- Integration Tests
- API Tests
- Model Router Tests
- Memory Tests
- Agent Council Tests
- Permission Tests
- Security Tests
- Configuration Tests
- Regression Tests
- Resource Management Tests

ใช้ Mock Provider สำหรับการทดสอบ Cloud API เพื่อไม่ให้เสียค่าใช้จ่ายโดยไม่จำเป็น

สร้าง Benchmark Suite สำหรับ:

- Startup Time
- Idle RAM
- Peak RAM
- CPU Utilization
- VRAM Utilization
- AI Generation Speed
- Agent Processing Latency
- STT Latency
- Vision Latency
- Database Query Latency
- Recovery Time

ทดสอบก่อนและหลัง Refactoring

แยกผล Benchmark จริง ผลจำลอง และผลประมาณการอย่างชัดเจน

ห้ามรายงานผลทดสอบของ RTX 3090 หากยังไม่มี Hardware หรือผลทดสอบจริงจากเครื่องดังกล่าว

---

## 24. HARDWARE ROADMAP CORRECTIONS

ตรวจสอบและปรับปรุง FUTURE_HARDWARE_ROADMAP.md

แก้ไขคำกล่าวที่เกินความสามารถที่พิสูจน์ได้ เช่น:

- Zero-Latency
- 100% Accuracy
- Unlimited Memory
- Zero Resource Usage
- 100% Availability
- Guaranteed 45–65 Tokens/sec
- Continuous LLM Vision 60 FPS

แทนที่ด้วย Measurable Engineering Targets และระบุ Benchmark Conditions

ตรวจสอบและบันทึกประเด็น:

- GPU Dimensions และ Chassis Clearance
- AIO Radiator Compatibility
- Rack Depth และพื้นที่หัวต่อสาย
- Rack Airflow
- RTX 3090 Thermal Requirements
- RAM Compatibility และ XMP Stability
- UPS Requirements
- Backup Storage
- Power Consumption
- Single Point of Failure

ห้ามเปลี่ยนรุ่นฮาร์ดแวร์ที่เจ้าของโครงการเลือกโดยไม่ได้รับอนุมัติ

รายการที่ยังตรวจสอบไม่ได้ให้ระบุ Pending Hardware Validation

---

## 25. PROPOSED PROJECT STRUCTURE

ออกแบบโครงสร้างใหม่โดยอ้างอิงจากโครงสร้าง Repository จริง

โครงสร้างตัวอย่าง:

- core/
- providers/
- agents/
- memory/
- knowledge/
- tools/
- hardware/
- security/
- services/
- audio/
- vision/
- networking/
- integrations/
- interfaces/
- configs/
- deployment/
- benchmarks/
- tests/
- docs/

ไม่จำเป็นต้องใช้โครงสร้างนี้ทั้งหมด หากโครงสร้างเดิมเหมาะสมกว่า

หลีกเลี่ยงการสร้าง Empty Modules หรือ Placeholder Architecture ที่ไม่ได้เชื่อมต่อกับระบบจริง

---

## 26. IMPLEMENTATION PHASES

ดำเนินงานตามลำดับความสำคัญ

### Phase A — Audit & Stabilization

- Full Code Audit
- Critical Bug Fixes
- Security Fixes
- Dependency Stabilization
- Baseline Tests

### Phase B — Core Optimization

- Mainframe Refactoring
- Intelligent AI Router
- Dynamic Hardware Governor
- Memory Optimization

### Phase C — Neural Intelligence

- Agent Council Improvements
- JarvisCore Integration
- Native Model Registry
- Training Pipeline
- Fine-tuning Pipeline

### Phase D — Perception & Memory

- Voice Pipeline
- Vision Pipeline
- RAG
- Long-term Memory
- Knowledge Graph

### Phase E — Server Readiness

- Client–Server Architecture
- GPU Scheduler
- Deployment Profiles
- Docker Infrastructure
- Observability

### Phase F — Distributed Integration

- Satellite Nodes
- Home Assistant Integration
- Device Management
- Secure Networking

### Phase G — Verification

- Regression Testing
- Performance Benchmarking
- Security Review
- Documentation
- Migration Guide
- Rollback Verification

แต่ละ Phase ต้องมี Acceptance Criteria ที่ตรวจสอบได้

ห้ามดำเนินการเปลี่ยนแปลงขนาดใหญ่พร้อมกันโดยไม่มี Baseline Tests

---

## 27. REQUIRED DELIVERABLES

จัดทำหรือปรับปรุงเอกสาร:

- CODE_AUDIT.md
- ARCHITECTURE.md
- DEVELOPMENT_ROADMAP.md
- SECURITY.md
- MODEL_REGISTRY.md
- TRAINING_GUIDE.md
- DEPLOYMENT_GUIDE.md
- BENCHMARK_REPORT.md
- MIGRATION_GUIDE.md
- CHANGELOG.md
- README.md
- FUTURE_HARDWARE_ROADMAP.md

เอกสารทั้งหมดต้องตรงกับ Implementation จริง

ใช้ Mermaid Diagram สำหรับอธิบาย Architecture เมื่อเหมาะสม

---

## 28. NON-NEGOTIABLE ENGINEERING RULES

1. อ่านและเข้าใจ Source Code ก่อนแก้ไข
2. รักษาฟังก์ชันเดิมที่ใช้งานได้
3. ห้ามสร้างความสามารถปลอม
4. ห้าม Hardcode ข้อมูลลับ
5. ห้ามลบระบบรักษาความปลอดภัย
6. ห้ามแก้ไขไฟล์นอกขอบเขตโครงการโดยไม่ได้รับอนุญาต
7. ห้ามดำเนินการที่มีค่าใช้จ่ายโดยไม่ได้รับอนุมัติ
8. ห้ามดาวน์โหลดโมเดลขนาดใหญ่โดยอัตโนมัติ
9. ห้ามเริ่ม Training ขนาดใหญ่โดยอัตโนมัติ
10. ห้าม Push, Merge หรือ Deploy โดยไม่ได้รับอนุมัติ
11. ห้ามอ้างว่า Test ผ่านหากไม่ได้รันจริง
12. ห้ามอ้างประสิทธิภาพที่ไม่มี Benchmark
13. ทุกการเปลี่ยนแปลงต้องสามารถตรวจสอบและ Rollback ได้
14. ให้ความสำคัญกับความถูกต้อง ความปลอดภัย และเสถียรภาพก่อนความซับซ้อน
15. หากพบข้อจำกัด ให้รายงานตามจริงแทนการสร้าง Implementation จำลอง

---

## 29. FINAL EXECUTION DIRECTIVE

เริ่มต้นด้วยการตรวจสอบ Repository ทั้งหมด สร้างแผนแก้ไขตาม Priority และจัดทำ Baseline ของระบบปัจจุบัน

ดำเนินการแก้ไขปัญหาที่ตรวจสอบยืนยันได้จริงเป็นลำดับ โดยใช้ Development Branch และการเปลี่ยนแปลงขนาดเล็กที่สามารถทดสอบแยกกันได้

หลังจบแต่ละ Phase ให้รายงาน:

- ปัญหาที่พบ
- ไฟล์ที่ตรวจสอบ
- ไฟล์ที่แก้ไข
- รายละเอียดการแก้ไข
- เหตุผลเชิงวิศวกรรม
- Tests ที่รันจริง
- ผลการทดสอบ
- ผลกระทบต่อฟังก์ชันเดิม
- ข้อจำกัดที่ยังเหลือ
- ขั้นตอนถัดไป

จัดทำ Final Engineering Report โดยแบ่งสถานะเป็น:

- Implemented
- Tested
- Verified
- Pending
- Blocked
- Future Hardware Required

เป้าหมายสูงสุดคือการพัฒนา J.A.R.V.I.S. Mainframe ให้เป็น Private Hybrid AI Infrastructure ที่สามารถทำงานบน Lenovo เครื่องปัจจุบันได้อย่างมีประสิทธิภาพ และสามารถขยายไปสู่ Dedicated 9U AI Server, Native LLM Research, Multi-Agent Intelligence และระบบ Distributed Computing ในอนาคตได้อย่างเป็นระบบ

PROJECT: J.A.R.V.I.S. MAINFRAME

OWNER: SANIOR

MISSION: BUILD A RELIABLE, MODULAR, PRIVATE AND SCALABLE ARTIFICIAL INTELLIGENCE SYSTEM.