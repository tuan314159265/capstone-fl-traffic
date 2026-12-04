"""FedRep: Exploiting Shared Representations for Personalized Federated Learning (Collins et al., ICML 2021).

Decouples neural network into:
  1. Representation Backbone (W_b): shared across all clients, aggregated by server.
  2. Personalized Head (W_{h,k}): private to each client, trained locally.
"""

from typing import Dict, List, Optional, Tuple
import torch
import torch.nn as nn


def freeze_module(module: nn.Module) -> None:
    """Đóng băng trọng số của module (không tính gradient)."""
    for param in module.parameters():
        param.requires_grad = False


def unfreeze_module(module: nn.Module) -> None:
    """Mở khóa tính gradient cho module."""
    for param in module.parameters():
        param.requires_grad = True


def train_fedrep_client_epoch(
    backbone: nn.Module,
    head: nn.Module,
    dataloader: torch.utils.data.DataLoader,
    head_optimizer: torch.optim.Optimizer,
    backbone_optimizer: torch.optim.Optimizer,
    head_epochs: int = 1,
    body_epochs: int = 1,
    criterion: nn.Module = nn.MSELoss(),
) -> Dict[str, float]:
    """Quy trình huấn luyện luân phiên 2 pha của FedRep:
    
    Pha 1: Đóng băng Backbone, chỉ tối ưu Head cá nhân hóa trong head_epochs.
    Pha 2: Đóng băng Head, chỉ tối ưu Backbone học biểu diễn chung trong body_epochs.
    """
    backbone.train()
    head.train()
    losses = {"head_loss": 0.0, "body_loss": 0.0}
    
    # --- Pha 1: Tối ưu Head ---
    freeze_module(backbone)
    unfreeze_module(head)
    for _ in range(head_epochs):
        for batch_x, batch_y in dataloader:
            head_optimizer.zero_grad()
            with torch.no_grad():
                rep = backbone(batch_x)
            pred = head(rep)
            loss = criterion(pred, batch_y)
            loss.backward()
            head_optimizer.step()
            losses["head_loss"] += loss.item()

    # --- Pha 2: Tối ưu Backbone ---
    unfreeze_module(backbone)
    freeze_module(head)
    for _ in range(body_epochs):
        for batch_x, batch_y in dataloader:
            backbone_optimizer.zero_grad()
            rep = backbone(batch_x)
            pred = head(rep)
            loss = criterion(pred, batch_y)
            loss.backward()
            backbone_optimizer.step()
            losses["body_loss"] += loss.item()

    unfreeze_module(head)
    return losses
