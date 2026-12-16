"""
tests/test_phase_c_neural_intelligence.py
─────────────────────────────────────────────────────────────────────────────
Comprehensive verification suite for Phase C — Neural Intelligence:
  1. Reengineered Multi-Agent Council (specialist selection, structured outputs,
     conflict detection, objective evidence audit ignoring self-reported confidence,
     VRAM guard, sequential low-resource execution, token budget)
  2. Native Model Registry (exact parameter calculator, vocab-bloat detection,
     real architecture audit, graceful missing-repo interface contract, persistence)
  3. JarvisCore SLM Bridge (RPC timeout anti-deadlock, queue overload cap,
     path-checked checkpoint load, honest shared-checkpoint reporting)
  4. Training & Fine-Tuning Pipelines (safety refusals on auto-train/auto-upload,
     analytical resource estimator, GGUF compatibility, disjoint split validator,
     Catastrophic Forgetting detector)
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from jarvis_core.cognitive.swarm import (
    AgentCouncil,
    AgentDeliberationResult,
    friday_agent,
)
from jarvis_core.model_registry import (
    NativeModelRegistry,
    calculate_transformer_params,
    compare_thai_english_tokenizers,
    inspect_jarviscore_architecture,
)
from jarvis_core.training_pipeline import (
    FineTuningConfig,
    FineTuningEvaluator,
    ScratchTrainingConfig,
    TrainingResourceEstimator,
    check_stack_compatibility,
    is_gguf_export_supported,
    validate_disjoint_jsonl_splits,
)
from modules.jarvis_slm_bridge import JarvisCoreBridge


# ─────────────────────────────────────────────────────────────────────────────
# 1. Multi-Agent Council Reengineering Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_council_specialist_selection_and_vram_guard():
    council = AgentCouncil()

    # Security + crypto query selects jocasta (and safety sentinel veronica)
    sec_agents = council.select_relevant_agents("ตรวจสอบช่องโหว่ SQL และระบบเข้ารหัส token", max_agents=3)
    assert "jocasta" in sec_agents
    assert "veronica" in sec_agents

    # Empathy/fatigue query selects karen
    care_agents = council.select_relevant_agents("วันนี้เหนื่อยและเครียดมาก นอนไม่พอเลย", max_agents=3)
    assert "karen" in care_agents

    # VRAM guard refuses loading 8 separate 4GB LLMs on laptop hardware
    assert council.can_load_separate_models(num_models=8, estimated_vram_per_model_mb=4096.0) is False
    assert council.can_load_separate_models(num_models=1, estimated_vram_per_model_mb=4096.0) is True


def test_council_structured_debate_conflict_and_evidence_audit():
    council = AgentCouncil()

    def fake_core(messages, model=None):
        sys_msg = messages[0]["content"]
        if "President of the Nachapol Industries" in sys_msg:
            return {"content": "J.A.R.V.I.S.: ตัดสินใจชะลอการรันโมเดล 7B และปรับลดเป็น 3B ตามคำทักท้วงของ V.E.R.O.N.I.C.A. ครับท่าน"}
        if "F.R.I.D.A.Y." in sys_msg:
            return {"content": "แนะนำให้ทำทันทีครับ โค้ดพร้อมรันแล้ว ความมั่นใจ: 99%"}
        if "V.E.R.O.N.I.C.A." in sys_msg:
            return {"content": "ห้ามรันโมเดล 7B บน RAM 8GB เด็ดขาด อันตรายเสี่ยง OOM (ใช้เกิน 6.5 GB) ควรจำกัดไม่เกิน 3B"}
        return {"content": "รับทราบครับ"}

    with patch("jarvis_core.cognitive.swarm.call_nachapol_core", side_effect=fake_core):
        report = council.hold_council_debate_structured(
            query="รันโมเดล 7B บนโน้ตบุ๊ก 8GB เลยดีไหม",
            active_agents=["friday", "veronica"],
        )

    assert len(report.results) == 2
    assert report.model_allocation == "shared_base_model"
    # Conflict between FRIDAY (approve) and VERONICA (reject) MUST be detected
    assert len(report.conflicts) == 1
    assert report.conflicts[0].conflict_type == "approve_vs_reject"
    # Objective evidence audit: VERONICA cited 8GB/6.5GB -> grounded; FRIDAY self-reported 99% -> ignored!
    assert "V.E.R.O.N.I.C.A." in report.evidence_audit.grounded_agents
    assert report.evidence_audit.self_confidence_claims_ignored >= 1
    assert "J.A.R.V.I.S." in report.final_synthesis


def test_swarm_agent_bounded_memory_and_tools():
    assert "code_review" in friday_agent.allowed_tools
    for i in range(15):
        friday_agent.remember(f"q{i}", f"summary{i}")
    assert len(friday_agent.memory) <= 10


# ─────────────────────────────────────────────────────────────────────────────
# 2. Native Model Registry & Architecture Inspector Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_parameter_calculator_and_vocab_bloat_detection():
    # Legacy JarvisCore persona model (vocab=100293, n_embd=128, n_layer=4) -> massive embedding bloat!
    legacy_bd = calculate_transformer_params(
        vocab_size=100293, n_embd=128, n_layer=4, n_head=4, use_swiglu=False, weight_tying=True
    )
    assert legacy_bd.embedding_ratio > 0.90
    assert legacy_bd.vocab_bloat_warning is True

    # Balanced Nachapol-1B profile (vocab=32000, d=2048, L=21, ffn=5632) -> ~1.015B & healthy embedding ratio (<10%)
    n1b_bd = calculate_transformer_params(
        vocab_size=32000, n_embd=2048, n_layer=21, n_head=16, n_kv_head=4, ffn_hidden=5632, use_swiglu=True, weight_tying=True
    )
    assert 980_000_000 < n1b_bd.total_params < 1_060_000_000
    assert n1b_bd.embedding_ratio < 0.10
    assert n1b_bd.vocab_bloat_warning is False


def test_model_registry_missing_external_repo_contract_and_persistence(tmp_path: Path):
    missing_dir = tmp_path / "no_such_jarviscore"
    reg_file = tmp_path / "registry.json"
    reg = NativeModelRegistry(jarviscore_dir=missing_dir, registry_path=reg_file)
    reg.register_roadmap_profiles()

    disc = reg.discover_from_jarviscore(inspect_tensors=False)
    assert disc["accessible"] is False
    assert disc["architecture_audit"]["available"] is False
    assert "interface_contract" in disc["architecture_audit"]

    # Persistence round-trip
    saved_path = reg.save()
    assert saved_path.exists()
    reg2 = NativeModelRegistry(jarviscore_dir=missing_dir, registry_path=reg_file)
    assert reg2.load() == 3
    assert reg2.get("jarviscore-nano-profile") is not None
    assert reg2.get("jarviscore-nano-profile").parameter_count_verified is True

    # Tokenizer comparison
    tok_cmp = compare_thai_english_tokenizers()
    assert tok_cmp["cl100k_base_bpe"]["vocab_bloat_warning"] is True
    assert tok_cmp["thai_en_bpe_32k_target"]["embedding_param_ratio"] < tok_cmp["cl100k_base_bpe"]["embedding_param_ratio"]


def test_model_registry_discovers_real_jarviscore_if_present():
    core_dir = Path(r"C:\JarvisCore")
    if not core_dir.exists():
        pytest.skip("External C:\\JarvisCore not mounted in this environment")
    arch = inspect_jarviscore_architecture(core_dir)
    assert arch["available"] is True
    assert arch["features"]["rope"] is True
    assert arch["features"]["gqa"] is True
    assert arch["features"]["rmsnorm"] is True
    assert arch["features"]["swiglu"] is True
    assert arch["features"]["kv_cache"] is True


# ─────────────────────────────────────────────────────────────────────────────
# 3. JarvisCore SLM Bridge Hardening Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_slm_bridge_rpc_timeout_and_queue_overload():
    class _HungStream:
        def readline(self):
            time.sleep(2.5)
            return "{}\n"

    with pytest.raises(TimeoutError):
        JarvisCoreBridge._readline_with_timeout(_HungStream(), timeout_sec=0.5)

    bridge = JarvisCoreBridge()
    bridge._rpc_queued = bridge._rpc_max_queue
    res = bridge._call_worker_rpc({"cmd": "ping"})
    assert res["ok"] is False
    assert "overloaded" in res["error"].lower()


def test_slm_bridge_honest_shared_checkpoint_reporting():
    bridge = JarvisCoreBridge()
    bridge.is_loaded = True
    bridge.mode = "in_process"
    bridge._loaded_checkpoint_name = "jarvis_ckpt.pt"
    with patch.object(bridge, "generate_reflex", return_value="รับทราบครับ"):
        out_friday = bridge.generate_persona_response("friday", "test")
        out_jarvis = bridge.generate_persona_response("jarvis", "test")
    assert out_friday["uses_shared_checkpoint"] is True
    assert out_friday["actual_checkpoint"] == "jarvis_ckpt.pt"
    assert out_jarvis["uses_shared_checkpoint"] is False


# ─────────────────────────────────────────────────────────────────────────────
# 4. Training & Fine-Tuning Pipeline Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_training_safety_guards_and_resource_estimator():
    # Prohibited: auto_start_training=True & auto_upload_cloud=True
    with pytest.raises(PermissionError):
        ScratchTrainingConfig(model_name="x", parameter_count=10_000_000, dataset_tokens=1_000_000, auto_start_training=True).validate()
    with pytest.raises(PermissionError):
        FineTuningConfig(base_model_id="qwen", architecture="qwen2.5", parameter_count=3_000_000_000, auto_upload_cloud=True).validate()
    with pytest.raises(ValueError):
        FineTuningConfig(base_model_id="x", architecture="unknown_custom_arch", parameter_count=3_000_000_000, export_gguf=True).validate()

    assert is_gguf_export_supported("qwen2.5") is True
    assert is_gguf_export_supported("qwen3") is True
    assert is_gguf_export_supported("mamba_experimental_xyz") is False

    # Scratch estimate for Nachapol-1B on RTX 3090 24GB -> analytical_estimate
    scratch_est = TrainingResourceEstimator.estimate_scratch(
        ScratchTrainingConfig(
            model_name="nachapol-1b",
            parameter_count=1_020_000_000,
            dataset_tokens=20_000_000_000,
            target_device="rtx_3090_24gb",
        )
    )
    assert scratch_est.measurement_type == "analytical_estimate"
    assert scratch_est.total_vram_required_gb > 14.0
    assert scratch_est.estimated_training_flops > 0

    # QLoRA 3B on Colab T4 16GB fits cleanly; 7B warns about 8GB laptop runtime
    ft_3b = TrainingResourceEstimator.estimate_finetune(
        FineTuningConfig(base_model_id="Qwen2.5-3B-Instruct", architecture="qwen2.5", parameter_count=3_090_000_000, target_device="colab_t4_16gb")
    )
    assert ft_3b.measurement_type == "analytical_estimate"
    assert ft_3b.fits_target_device is True

    ft_7b = TrainingResourceEstimator.estimate_finetune(
        FineTuningConfig(base_model_id="Qwen2.5-7B-Instruct", architecture="qwen2.5", parameter_count=7_600_000_000, target_device="colab_t4_16gb")
    )
    assert any("8GB RAM" in w for w in ft_7b.warnings)

    compat = check_stack_compatibility()
    assert "packages" in compat and "qwen2.5" in compat["gguf_supported_architectures"]


def test_disjoint_split_validator_and_catastrophic_forgetting_detector(tmp_path: Path):
    def _w(name: str, rows: list[dict]) -> Path:
        p = tmp_path / name
        p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        return p

    tr = _w("train.jsonl", [{"messages": [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello sir"}]}])
    va = _w("val.jsonl", [{"messages": [{"role": "user", "content": "status"}, {"role": "assistant", "content": "nominal"}]}])
    te = _w("test.jsonl", [{"messages": [{"role": "user", "content": "2+2"}, {"role": "assistant", "content": "4"}]}])

    ok_res = validate_disjoint_jsonl_splits(tr, va, te)
    assert ok_res["valid"] is True

    # Overlap + PII must fail validation
    te_bad = _w("test_bad.jsonl", [{"messages": [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello sir"}]}])
    bad_res = validate_disjoint_jsonl_splits(tr, va, te_bad)
    assert bad_res["valid"] is False
    assert bad_res["overlaps"]["train_test"] == 1

    # Catastrophic Forgetting detector
    healthy = FineTuningEvaluator.evaluate_before_after(
        before_target_score=0.55,
        after_target_score=0.88,
        before_general_scores={"math": 0.80, "coding": 0.78},
        after_general_scores={"math": 0.79, "coding": 0.77},
    )
    assert healthy.measurement_type == "measured_benchmark"
    assert healthy.catastrophic_forgetting_detected is False

    forgetting = FineTuningEvaluator.evaluate_before_after(
        before_target_score=0.55,
        after_target_score=0.92,
        before_general_scores={"math": 0.80, "coding": 0.78},
        after_general_scores={"math": 0.60, "coding": 0.75},
    )
    assert forgetting.catastrophic_forgetting_detected is True
