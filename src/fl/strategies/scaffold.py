"""SCAFFOLD: Stochastic Controlled Averaging for Federated Learning (Karimireddy et al., ICML 2020).

Addresses client drift under severe Non-IID data distributions using client and server control variates.
"""

from typing import Dict, List, Tuple, Optional
import torch
import torch.nn as nn


def init_control_variates(model: nn.Module) -> List[torch.Tensor]:
    """Khởi tạo vector control variate c = 0 có kích thước bằng tham số mô hình."""
    return [torch.zeros_like(p.data, requires_grad=False) for p in model.parameters() if p.requires_grad]


def scaffold_step(
    model: nn.Module,
    c_local: List[torch.Tensor],
    c_global: List[torch.Tensor],
    lr: float,
) -> None:
    """Cập nhật 1 bước tối ưu hóa SGD có hiệu chỉnh SCAFFOLD:
    
    g_corrected = g - c_k + c
    param = param - lr * g_corrected
    """
    with torch.no_grad():
        trainable_params = [p for p in model.parameters() if p.requires_grad]
        for p, c_i, c in zip(trainable_params, c_local, c_global):
            if p.grad is not None:
                # Gradient hiệu chỉnh
                corrected_grad = p.grad.data - c_i + c
                p.data.add_(corrected_grad, alpha=-lr)


def compute_new_control_variate(
    initial_weights: List[torch.Tensor],
    final_weights: List[torch.Tensor],
    c_local: List[torch.Tensor],
    c_global: List[torch.Tensor],
    num_steps: int,
    lr: float,
) -> Tuple[List[torch.Tensor], List[torch.Tensor]]:
    """Tính toán control variate mới của client và độ biến thiên delta_c gửi lên server:
    
    c_i^+ = c_i - c + 1/(K * lr) * (x - y_i)
    delta_c_i = c_i^+ - c_i
    """
    if num_steps <= 0 or lr <= 0:
        raise ValueError("num_steps and lr must be positive")
    
    factor = 1.0 / (num_steps * lr)
    c_new = []
    delta_c = []
    
    with torch.no_grad():
        for w_init, w_final, c_i, c in zip(initial_weights, final_weights, c_local, c_global):
            # c_i^+ = c_i - c + factor * (w_init - w_final)
            c_plus = c_i - c + factor * (w_init - w_final)
            delta = c_plus - c_i
            c_new.append(c_plus)
            delta_c.append(delta)
            
    return c_new, delta_c


def aggregate_scaffold(
    global_weights: List[torch.Tensor],
    client_weights_deltas: List[List[torch.Tensor]],
    global_c: List[torch.Tensor],
    client_c_deltas: List[List[torch.Tensor]],
    num_total_clients: int,
    server_lr: float = 1.0,
) -> Tuple[List[torch.Tensor], List[torch.Tensor]]:
    """Tổng hợp mô hình toàn cục và control variate toàn cục trên Server:
    
    w_{t+1} = w_t + server_lr / |S| * sum(delta_w_i)
    c_{t+1} = c_t + 1 / N * sum(delta_c_i)
    """
    num_selected = len(client_weights_deltas)
    if num_selected == 0:
        return global_weights, global_c
    if num_total_clients <= 0:
        raise ValueError("num_total_clients must be positive")
        
    with torch.no_grad():
        # 1. Cập nhật trọng số toàn cục
        new_global_weights = []
        for l_idx, w_g in enumerate(global_weights):
            avg_delta_w = torch.zeros_like(w_g)
            for client_delta in client_weights_deltas:
                avg_delta_w.add_(client_delta[l_idx])
            avg_delta_w.div_(num_selected)
            new_global_weights.append(w_g + server_lr * avg_delta_w)
            
        # 2. Cập nhật global control variate
        new_global_c = []
        for l_idx, c_g in enumerate(global_c):
            sum_delta_c = torch.zeros_like(c_g)
            for client_delta_c in client_c_deltas:
                sum_delta_c.add_(client_delta_c[l_idx])
            new_global_c.append(c_g + (1.0 / num_total_clients) * sum_delta_c)
            
    return new_global_weights, new_global_c
