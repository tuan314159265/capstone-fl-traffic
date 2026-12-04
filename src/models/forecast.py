"""CPU forecasting model and shared train/evaluation functions."""

import torch
from torch import nn

from src.data.constants import SPEED_SCALE
from src.models.backbone import GRUBackbone
from src.models.head import ForecastHead


def make_model(config):
    hidden = config["model"]["hidden_dim"]
    return nn.Sequential(GRUBackbone(hidden_dim=hidden), ForecastHead(hidden, len(config["dataset"]["horizons"])))


def compute_mean_gradient(model, loader):
    """Compute exact sample-weighted mean MSE gradient over `loader` without stepping weights."""
    model.train()
    model.zero_grad(set_to_none=True)
    accum = {name: torch.zeros_like(param) for name, param in model.named_parameters()}
    examples = 0
    for x, y in loader:
        model.zero_grad(set_to_none=True)
        loss = nn.functional.mse_loss(model(x), y)
        if not torch.isfinite(loss):
            raise RuntimeError("Non-finite loss while computing gradient")
        loss.backward()
        batch_size = len(y)
        for name, param in model.named_parameters():
            if param.grad is not None:
                accum[name].add_(param.grad.detach(), alpha=batch_size)
        examples += batch_size
    if examples == 0:
        return accum
    return {name: tensor / examples for name, tensor in accum.items()}


def train_local(model, loader, epochs: int, learning_rate: float, proximal_mu: float = 0.0,
                *, optimizer=None, proximal_reference=None, grad_correction=None):
    model.train()
    if optimizer is None:
        optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    reference = proximal_reference
    if proximal_mu and reference is None:
        reference = [p.detach().clone() for p in model.parameters()]
    total, examples = 0.0, 0
    for _ in range(epochs):
        for x, y in loader:
            optimizer.zero_grad(set_to_none=True)
            loss = nn.functional.mse_loss(model(x), y)
            if proximal_mu:
                from src.fl.strategies.fedprox import proximal_penalty
                loss = loss + proximal_penalty(model.parameters(), reference, proximal_mu)
            if not torch.isfinite(loss):
                raise RuntimeError("Non-finite training loss")
            loss.backward()
            if grad_correction is not None:
                for name, param in model.named_parameters():
                    if param.grad is not None and name in grad_correction:
                        param.grad.add_(grad_correction[name])
            optimizer.step()
            total += loss.item() * len(y)
            examples += len(y)
    return total / examples


def evaluate_model(model, loader, config):
    model.eval()
    squared, absolute, examples = 0.0, torch.zeros(len(config["dataset"]["horizons"])), 0
    with torch.no_grad():
        for x, y in loader:
            error = model(x) - y
            squared += float(error.square().mean()) * len(y)
            absolute += error.abs().sum(dim=0) * SPEED_SCALE
            examples += len(y)
    values = absolute / examples
    metrics = {"loss": squared / examples, "mae_kmh": float(values.mean())}
    for horizon, mae in zip(config["dataset"]["horizons"], values.tolist()):
        minutes = horizon * config["dataset"]["sample_minutes"]
        metrics[f"mae_{minutes}m_kmh"] = mae
    return metrics
