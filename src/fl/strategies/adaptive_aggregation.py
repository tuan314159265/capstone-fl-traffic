"""Adaptive Aggregation strategy for Traffic Federated Learning (docs/23_SERVER_AGGREGATION_SPEC.md).

Weighting is dynamically adjusted by:
  alpha_k = (n_k / N) * Quality_k * Freshness_k
  Freshness_k = exp(-delta_t_k / tau)
  Quality_k = Completeness_k * Confidence_k
"""

import copy
import math
from typing import Any, Dict, List, Optional, Tuple
import torch
import torch.nn as nn


def calculate_freshness(delay_minutes: float, tau: float = 60.0) -> float:
    """Tính toán hệ số độ tươi mới thời gian (Freshness score) theo hàm suy giảm hàm mũ:
    
    F_k = exp(-max(0, delay_minutes) / tau)
    """
    if tau <= 0:
        raise ValueError("tau must be positive")
    clamped_delay = max(0.0, float(delay_minutes))
    return math.exp(-clamped_delay / tau)


def calculate_client_weight(
    num_samples: int,
    total_samples: int,
    quality_score: float,
    delay_minutes: float,
    tau: float = 60.0,
    min_quality: float = 0.2,
) -> float:
    """Tính trọng số thô alpha_k của client:
    
    alpha_k = (n_k / N) * Quality_k * Freshness_k
    Nếu Quality_k < min_quality thì alpha_k = 0 (loại outlier)
    """
    if quality_score < min_quality or num_samples <= 0 or total_samples <= 0:
        return 0.0
    
    sample_ratio = num_samples / total_samples
    freshness = calculate_freshness(delay_minutes, tau=tau)
    return sample_ratio * quality_score * freshness


def adaptive_aggregate(
    global_model: nn.Module,
    client_models_or_weights: List[Dict[str, torch.Tensor]],
    client_metadata: List[Dict[str, Any]],
    tau: float = 60.0,
    min_quality: float = 0.2,
    fallback_on_empty: bool = True,
) -> Tuple[nn.Module, Dict[str, Any]]:
    """Tổng hợp trọng số mô hình toàn cục có nhận thức Chất lượng & Độ tươi mới thời gian:
    
    w_{t+1} = sum(norm_alpha_k * w_k)
    Cơ chế Fallback: Nếu tổng trọng số < 1e-6, giữ nguyên mô hình cũ.
    """
    if len(client_models_or_weights) != len(client_metadata):
        raise ValueError("client weights and metadata must have matching lengths")

    total_samples = sum(m.get("num_samples", 1) for m in client_metadata)
    raw_weights = []
    eligible_indices = []

    for idx, meta in enumerate(client_metadata):
        n_samples = meta.get("num_samples", 1)
        quality = meta.get("quality_score", 1.0)
        delay = meta.get("delay_minutes", 0.0)

        weight = calculate_client_weight(
            num_samples=n_samples,
            total_samples=total_samples,
            quality_score=quality,
            delay_minutes=delay,
            tau=tau,
            min_quality=min_quality,
        )
        raw_weights.append(weight)
        if weight > 0.0:
            eligible_indices.append(idx)

    sum_weight = sum(raw_weights)

    # Kiểm tra Fallback
    if sum_weight < 1e-6 or len(eligible_indices) == 0:
        diagnostics = {
            "status": "fallback",
            "reason": "zero_valid_weights",
            "eligible_clients": 0,
            "total_clients": len(client_metadata),
        }
        return global_model, diagnostics

    # Chuẩn hóa trọng số
    norm_weights = [w / sum_weight for w in raw_weights]

    # Cập nhật state_dict của mô hình toàn cục
    new_state = copy.deepcopy(global_model.state_dict())
    with torch.no_grad():
        for key in new_state.keys():
            # Chỉ tổng hợp nếu là float tensor
            if new_state[key].dtype in (torch.float32, torch.float64, torch.float16):
                new_state[key].zero_()
                for idx in eligible_indices:
                    client_w = client_models_or_weights[idx]
                    weight_val = norm_weights[idx]
                    new_state[key].add_(client_w[key].to(new_state[key].device), alpha=weight_val)

    global_model.load_state_dict(new_state)
    diagnostics = {
        "status": "success",
        "eligible_clients": len(eligible_indices),
        "total_clients": len(client_metadata),
        "normalized_weights": [norm_weights[i] for i in eligible_indices],
    }
    return global_model, diagnostics
