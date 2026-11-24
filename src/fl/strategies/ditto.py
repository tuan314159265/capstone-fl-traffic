"""Ditto: Fair and Robust Personalized Federated Learning (Li et al., ICML 2021).

Client solves a bi-level objective:
  1. Global model w: aggregated across clients via server.
  2. Personalized model v_k: optimized locally with proximal regularization to w:
     min_{v_k} f_k(v_k) + (lambda / 2) * ||v_k - w||^2
"""

from typing import Dict, List, Optional, Tuple
import copy
import torch
import torch.nn as nn
import torch.nn.functional as F


def ditto_proximal_loss(
    model_v: nn.Module,
    model_w_global: nn.Module,
    lambda_reg: float,
) -> torch.Tensor:
    """Tính số hạng phạt L2 giữa mô hình cá nhân hóa v_k và mô hình toàn cục w:
    
    (lambda / 2) * sum(||v_k - w||^2)
    """
    if lambda_reg < 0:
        raise ValueError("lambda_reg must be non-negative")
    if lambda_reg == 0.0:
        return torch.tensor(0.0, device=next(model_v.parameters()).device)

    prox_loss = torch.tensor(0.0, device=next(model_v.parameters()).device)
    for p_v, p_w in zip(model_v.parameters(), model_w_global.parameters()):
        if p_v.requires_grad:
            prox_loss = prox_loss + torch.sum((p_v - p_w.detach()) ** 2)
            
    return 0.5 * lambda_reg * prox_loss


def train_personalized_ditto_step(
    model_v: nn.Module,
    model_w_global: nn.Module,
    batch_x: torch.Tensor,
    batch_y: torch.Tensor,
    optimizer: torch.optim.Optimizer,
    lambda_reg: float,
    criterion: nn.Module = nn.MSELoss(),
) -> float:
    """Một bước huấn luyện cập nhật mô hình cá nhân hóa v_k:
    
    L_total = L_task(v_k(x), y) + (lambda / 2) * ||v_k - w||^2
    """
    optimizer.zero_grad()
    predictions = model_v(batch_x)
    task_loss = criterion(predictions, batch_y)
    reg_loss = ditto_proximal_loss(model_v, model_w_global, lambda_reg)
    total_loss = task_loss + reg_loss
    total_loss.backward()
    optimizer.step()
    return total_loss.item()
