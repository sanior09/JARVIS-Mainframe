"""
jarvis_core/training_pipeline.py
─────────────────────────────────────────────────────────────────────────────
LLM Training & Open-Weight Fine-Tuning Pipeline Validator, Resource Estimator,
and Catastrophic-Forgetting Evaluator (Phase C — Sections 9 & 10).

Non-Negotiable Safety Guarantees (MASTER_DIRECTIVE Sections 9, 10, 28):
- Separates Training-from-Scratch and Fine-Tuning (SFT/LoRA/QLoRA) into distinct pipelines.
- Strictly separates `analytical_estimate` from `measured_benchmark`.
- NEVER auto-starts large model training (`auto_start_allowed = False`).
- NEVER auto-uploads private datasets to cloud storage (`auto_cloud_upload_allowed = False`).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

GGUF_SUPPORTED_ARCHITECTURES: Set[str] = {
    "qwen2",
    "qwen2.5",
    "qwen3",
    "llama",
    "llama3",
    "mistral",
    "mixtral",
    "gemma",
    "gemma2",
    "phi3",
    "deepseek",
}

# Target GPU effective training TFLOPS (conservative FP16/BF16 MFU ~35-40% already factored)
GPU_EFFECTIVE_TFLOPS: Dict[str, Tuple[float, float]] = {
    # name -> (vram_gb, effective_tflops)
    "cpu_laptop_i5": (0.0, 0.15),
    "mx250_2gb": (2.0, 0.4),
    "colab_t4_16gb": (16.0, 22.0),
    "colab_l4_24gb": (24.0, 48.0),
    "rtx_3090_24gb": (24.0, 55.0),
    "colab_a100_40gb": (40.0, 110.0),
}

SCRATCH_PIPELINE_STAGES: Tuple[str, ...] = (
    "dataset_collection",
    "data_cleaning",
    "deduplication",
    "tokenizer_training",
    "dataset_tokenization",
    "train_val_test_split",
    "random_weight_initialization",
    "pretraining",
    "instruction_finetuning",
    "model_evaluation",
    "checkpoint_export",
)

FINETUNE_PIPELINE_STAGES: Tuple[str, ...] = (
    "dataset_validation",
    "pii_scrubbing_and_dedup",
    "disjoint_train_val_test_split",
    "before_baseline_evaluation",
    "adapter_or_sft_training",
    "after_evaluation_and_forgetting_check",
    "adapter_registration",
    "model_or_gguf_export",
)


@dataclass(frozen=True)
class ScratchTrainingConfig:
    model_name: str
    parameter_count: int
    dataset_tokens: int
    context_length: int = 2048
    batch_size: int = 4
    grad_accum_steps: int = 8
    precision: str = "bf16"  # "fp32" | "bf16" | "fp16"
    gradient_checkpointing: bool = True
    learning_rate: float = 3e-4
    max_grad_norm: float = 1.0
    seed: int = 42
    target_device: str = "rtx_3090_24gb"
    auto_start_training: bool = False  # Enforced False

    def validate(self) -> None:
        if self.auto_start_training:
            raise PermissionError("Automatic large-scale training launch is prohibited by MASTER_DIRECTIVE.")
        if self.parameter_count <= 0 or self.dataset_tokens <= 0:
            raise ValueError("parameter_count and dataset_tokens must be positive.")


@dataclass(frozen=True)
class FineTuningConfig:
    base_model_id: str
    architecture: str  # e.g. "qwen2.5", "qwen3", "llama3"
    parameter_count: int
    method: str = "qlora"  # "sft" | "lora" | "qlora"
    lora_rank: int = 16
    lora_alpha: int = 32
    dataset_examples: int = 200
    avg_tokens_per_example: int = 384
    num_epochs: int = 3
    batch_size: int = 2
    grad_accum_steps: int = 4
    learning_rate: float = 2e-4
    max_grad_norm: float = 1.0
    seed: int = 42
    target_device: str = "colab_t4_16gb"
    export_gguf: bool = True
    gguf_quantization: str = "q4_k_m"
    model_license: str = "Apache-2.0"
    auto_start_training: bool = False
    auto_upload_cloud: bool = False

    def validate(self) -> None:
        if self.auto_start_training:
            raise PermissionError("Automatic training start is prohibited by MASTER_DIRECTIVE.")
        if self.auto_upload_cloud:
            raise PermissionError("Automatic upload of private datasets to cloud is prohibited by MASTER_DIRECTIVE.")
        if self.method.lower() not in ("sft", "lora", "qlora"):
            raise ValueError(f"Unsupported fine-tuning method: {self.method}")
        if self.export_gguf and not is_gguf_export_supported(self.architecture):
            raise ValueError(f"GGUF export is not supported for architecture '{self.architecture}'.")


def is_gguf_export_supported(architecture: str) -> bool:
    return architecture.strip().lower() in GGUF_SUPPORTED_ARCHITECTURES


@dataclass
class TrainingResourceEstimate:
    pipeline_type: str  # "scratch_pretraining" | "finetune_sft" | "finetune_lora" | "finetune_qlora"
    measurement_type: str  # ALWAYS "analytical_estimate" (never confused with "measured_benchmark")
    parameter_count: int
    trainable_parameter_count: int
    model_weight_memory_gb: float
    optimizer_memory_gb: float
    gradient_memory_gb: float
    activation_memory_gb: float
    total_vram_required_gb: float
    estimated_training_flops: float
    estimated_duration_hours: float
    estimated_dataset_storage_gb: float
    target_device: str
    target_vram_gb: float
    fits_target_device: bool
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class TrainingResourceEstimator:
    """
    Analytical resource estimator for both Training-from-Scratch and Fine-Tuning pipelines.
    Clearly distinguishes estimates from real hardware benchmarks.
    """

    @staticmethod
    def _bytes_per_param_weights(precision: str, method: str) -> float:
        m = method.lower()
        if m == "qlora":
            return 0.55  # 4-bit NF4 + quantization metadata overhead
        p = precision.lower()
        if p == "fp32":
            return 4.0
        return 2.0  # bf16 / fp16

    @classmethod
    def estimate_scratch(cls, cfg: ScratchTrainingConfig) -> TrainingResourceEstimate:
        cfg.validate()
        n = cfg.parameter_count
        gb = 1024 ** 3

        w_bytes = cls._bytes_per_param_weights(cfg.precision, "sft")
        weight_gb = (n * w_bytes) / gb
        # Mixed-precision AdamW keeps fp32 master copy (4B) + m (4B) + v (4B) = 12B/param
        opt_bytes = 8.0 if cfg.precision.lower() == "fp32" else 12.0
        optimizer_gb = (n * opt_bytes) / gb
        grad_gb = (n * w_bytes) / gb

        # Rough activation memory estimate (significantly smaller with gradient checkpointing)
        hidden_est = max(256, int(math.sqrt(n / 120.0)))
        layers_est = max(4, int(n / max(1, 12 * hidden_est * hidden_est)))
        act_factor = 2.0 if cfg.gradient_checkpointing else 12.0
        activation_gb = (cfg.batch_size * cfg.context_length * hidden_est * layers_est * act_factor * 2.0) / gb

        total_vram = round(weight_gb + optimizer_gb + grad_gb + activation_gb + 0.6, 2)
        # Standard transformer pretraining FLOPs ~= 6 * N * D
        flops = float(6 * n * cfg.dataset_tokens)
        vram_cap, eff_tflops = GPU_EFFECTIVE_TFLOPS.get(cfg.target_device, (16.0, 20.0))
        duration_hr = round(flops / max(1.0, eff_tflops * 1e12) / 3600.0, 2)
        # Tokenized uint32/uint16 + raw text storage (~6 bytes/token)
        dataset_gb = round((cfg.dataset_tokens * 6.0) / gb, 3)

        warnings: List[str] = []
        if vram_cap > 0 and total_vram > vram_cap:
            warnings.append(
                f"Estimated VRAM ({total_vram:.2f} GB) exceeds {cfg.target_device} ({vram_cap:.1f} GB)."
            )
        if cfg.target_device in ("cpu_laptop_i5", "mx250_2gb") and n >= 100_000_000:
            warnings.append("Pre-training >=100M parameters on laptop hardware is impractical; use 9U RTX 3090 or Cloud GPU.")

        return TrainingResourceEstimate(
            pipeline_type="scratch_pretraining",
            measurement_type="analytical_estimate",
            parameter_count=n,
            trainable_parameter_count=n,
            model_weight_memory_gb=round(weight_gb, 3),
            optimizer_memory_gb=round(optimizer_gb, 3),
            gradient_memory_gb=round(grad_gb, 3),
            activation_memory_gb=round(activation_gb, 3),
            total_vram_required_gb=total_vram,
            estimated_training_flops=flops,
            estimated_duration_hours=duration_hr,
            estimated_dataset_storage_gb=dataset_gb,
            target_device=cfg.target_device,
            target_vram_gb=vram_cap,
            fits_target_device=(vram_cap >= total_vram) if vram_cap > 0 else False,
            warnings=warnings,
        )

    @classmethod
    def estimate_finetune(cls, cfg: FineTuningConfig) -> TrainingResourceEstimate:
        cfg.validate()
        n = cfg.parameter_count
        gb = 1024 ** 3
        method = cfg.method.lower()

        # Trainable parameter fraction: LoRA/QLoRA typically trains ~0.6%–1.5% of base params
        if method in ("lora", "qlora"):
            trainable = max(1_000_000, int(n * min(0.03, 0.00075 * cfg.lora_rank)))
            opt_bytes_per_trainable = 2.0 if method == "qlora" else 8.0  # adamw_8bit vs fp32 AdamW
            w_bytes = cls._bytes_per_param_weights("bf16", method)
            flops_mult = 4.0  # frozen base fwd + adapter bwd
        else:
            trainable = n
            opt_bytes_per_trainable = 8.0
            w_bytes = 2.0
            flops_mult = 6.0

        weight_gb = (n * w_bytes) / gb
        optimizer_gb = (trainable * opt_bytes_per_trainable) / gb
        grad_gb = (trainable * 2.0) / gb
        activation_gb = (cfg.batch_size * cfg.avg_tokens_per_example * 4096 * 2.0) / gb * 4.0
        total_vram = round(weight_gb + optimizer_gb + grad_gb + activation_gb + 1.0, 2)

        total_tokens = cfg.dataset_examples * cfg.avg_tokens_per_example * cfg.num_epochs
        flops = float(flops_mult * n * total_tokens)
        vram_cap, eff_tflops = GPU_EFFECTIVE_TFLOPS.get(cfg.target_device, (16.0, 20.0))
        duration_hr = round(flops / max(1.0, eff_tflops * 1e12) / 3600.0, 4)
        dataset_gb = round((cfg.dataset_examples * cfg.avg_tokens_per_example * 8.0) / gb, 5)

        warnings: List[str] = []
        if vram_cap > 0 and total_vram > vram_cap:
            warnings.append(f"Estimated VRAM ({total_vram:.2f} GB) exceeds {cfg.target_device} ({vram_cap:.1f} GB).")
        if cfg.export_gguf and cfg.gguf_quantization == "q4_k_m" and n >= 7_000_000_000:
            warnings.append(
                "Exported 7B Q4_K_M GGUF (~4.7 GB) exceeds safe local runtime budget on 8GB RAM Lenovo laptop; "
                "use 3B/4B locally or run 7B on Future 9U RTX 3090 server."
            )

        return TrainingResourceEstimate(
            pipeline_type=f"finetune_{method}",
            measurement_type="analytical_estimate",
            parameter_count=n,
            trainable_parameter_count=trainable,
            model_weight_memory_gb=round(weight_gb, 3),
            optimizer_memory_gb=round(optimizer_gb, 3),
            gradient_memory_gb=round(grad_gb, 3),
            activation_memory_gb=round(activation_gb, 3),
            total_vram_required_gb=total_vram,
            estimated_training_flops=flops,
            estimated_duration_hours=duration_hr,
            estimated_dataset_storage_gb=dataset_gb,
            target_device=cfg.target_device,
            target_vram_gb=vram_cap,
            fits_target_device=(vram_cap >= total_vram) if vram_cap > 0 else False,
            warnings=warnings,
        )


def check_stack_compatibility() -> Dict[str, Any]:
    """Inspect real local Python environment compatibility for PyTorch, HF Transformers, PEFT, Unsloth."""
    packages = ("torch", "transformers", "peft", "trl", "bitsandbytes", "unsloth", "datasets", "accelerate")
    installed = {pkg: (importlib.util.find_spec(pkg) is not None) for pkg in packages}
    cuda_available = False
    bf16_supported = False
    if installed["torch"]:
        try:
            import torch  # type: ignore

            cuda_available = bool(torch.cuda.is_available())
            bf16_supported = bool(cuda_available and torch.cuda.is_bf16_supported())
        except Exception:
            pass
    return {
        "packages": installed,
        "cuda_available": cuda_available,
        "bf16_supported": bf16_supported,
        "local_qlora_ready": bool(installed["torch"] and installed["peft"] and cuda_available),
        "gguf_supported_architectures": sorted(GGUF_SUPPORTED_ARCHITECTURES),
    }


def validate_disjoint_jsonl_splits(
    train_path: Path,
    val_path: Path,
    test_path: Path,
) -> Dict[str, Any]:
    """Verify train/val/test JSONL files have valid ChatML schema and zero overlap."""
    pii_re = re.compile(r"(?<!\d)0[689]\d?[\s\-]?\d{3,4}[\s\-]?\d{3,4}(?!\d)|sk-[A-Za-z0-9]{16,}|AIza[A-Za-z0-9_\-]{20,}")

    def _load(p: Path) -> Tuple[int, Set[str], int]:
        keys: Set[str] = set()
        pii_hits = 0
        count = 0
        for raw in p.read_text(encoding="utf-8").splitlines():
            raw = raw.strip()
            if not raw:
                continue
            obj = json.loads(raw)
            msgs = obj.get("messages")
            if not isinstance(msgs, list) or len(msgs) < 2:
                raise ValueError(f"Invalid ChatML record in {p.name}")
            if pii_re.search(raw):
                pii_hits += 1
            norm = "||".join(f"{m.get('role')}:{str(m.get('content', '')).strip().lower()}" for m in msgs if m.get("role") != "system")
            keys.add(hashlib.sha256(norm.encode("utf-8")).hexdigest())
            count += 1
        return count, keys, pii_hits

    n_tr, k_tr, pii_tr = _load(train_path)
    n_va, k_va, pii_va = _load(val_path)
    n_te, k_te, pii_te = _load(test_path)

    overlap_tr_va = len(k_tr & k_va)
    overlap_tr_te = len(k_tr & k_te)
    overlap_va_te = len(k_va & k_te)
    total_pii = pii_tr + pii_va + pii_te

    return {
        "valid": (overlap_tr_va == 0 and overlap_tr_te == 0 and overlap_va_te == 0 and total_pii == 0),
        "counts": {"train": n_tr, "val": n_va, "test": n_te},
        "overlaps": {"train_val": overlap_tr_va, "train_test": overlap_tr_te, "val_test": overlap_va_te},
        "pii_hits": total_pii,
    }


@dataclass
class ForgettingCheckResult:
    measurement_type: str  # "measured_benchmark"
    target_gain: float
    baseline_retention_delta: float
    catastrophic_forgetting_detected: bool
    forgetting_threshold: float
    summary: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class FineTuningEvaluator:
    """
    Compares Before vs After fine-tuning scores on held-out disjoint test suites
    and flags Catastrophic Forgetting when general capability degrades.
    """

    @staticmethod
    def evaluate_before_after(
        before_target_score: float,
        after_target_score: float,
        before_general_scores: Dict[str, float],
        after_general_scores: Dict[str, float],
        max_allowed_drop: float = 0.05,
    ) -> ForgettingCheckResult:
        target_gain = round(after_target_score - before_target_score, 4)
        common_keys = [k for k in before_general_scores if k in after_general_scores]
        if not common_keys:
            return ForgettingCheckResult(
                measurement_type="measured_benchmark",
                target_gain=target_gain,
                baseline_retention_delta=0.0,
                catastrophic_forgetting_detected=False,
                forgetting_threshold=max_allowed_drop,
                summary="No overlapping general benchmark keys provided.",
            )

        deltas = {k: round(after_general_scores[k] - before_general_scores[k], 4) for k in common_keys}
        worst_key = min(deltas, key=lambda k: deltas[k])
        worst_delta = deltas[worst_key]
        forgetting = worst_delta < -abs(max_allowed_drop)

        summary = (
            f"Target gain={target_gain:+.3f}; worst general retention delta='{worst_key}' ({worst_delta:+.3f}). "
            + ("WARNING: Catastrophic Forgetting detected!" if forgetting else "PASS: General capabilities retained.")
        )
        return ForgettingCheckResult(
            measurement_type="measured_benchmark",
            target_gain=target_gain,
            baseline_retention_delta=worst_delta,
            catastrophic_forgetting_detected=forgetting,
            forgetting_threshold=max_allowed_drop,
            summary=summary,
        )
