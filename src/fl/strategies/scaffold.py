"""SCAFFOLD control-variate strategy (Karimireddy et al., 2020) for Flower."""

import numpy as np
import torch
from flwr.app import ArrayRecord, MetricRecord
from flwr.serverapp.strategy import FedAvg

from src.models.forecast import compute_mean_gradient, train_local

SERVER_CONTROL = 'scaffold_server_control'
CLIENT_CONTROL = 'scaffold_client_control'
DELTA_CONTROL = 'scaffold_delta_control'


def zero_control(state_dict):
    """Return zero control variate tensors matching parameter shapes/dtypes."""
    return {name: torch.zeros_like(tensor) for name, tensor in state_dict.items()}


def client_scaffold_step(model, loader, epochs, learning_rate, server_control, client_control,
                         *, option='option1'):
    """Run SCAFFOLD local update with control variate correction (c - c_i).

    - `option1` (default): exact local gradient c_i^+ = grad F_i(x) evaluated at
      the received global model x, paired with Adam local steps and gradient
      correction `g <- g - c_i + c`. Preserves gradient scale with Adam and
      reduces identically to FedAvg when all clients share the same distribution.
    - `option2`: Karimireddy et al. SGD Option II, c_i^+ = c_i - c + (x - y_i) / (K * lr).
    """
    if option not in {'option1', 'option2'}:
        raise ValueError(f'Unsupported SCAFFOLD control option: {option}')
    initial = {name: tensor.detach().clone() for name, tensor in model.state_dict().items()}
    correction = {
        name: server_control[name] - client_control[name]
        for name in initial
        if name in server_control and name in client_control
    }
    if option == 'option1':
        new_control = compute_mean_gradient(model, loader)
        loss = train_local(model, loader, epochs, learning_rate, grad_correction=correction)
    else:
        steps = epochs * len(loader)
        optimizer = torch.optim.SGD(model.parameters(), lr=learning_rate)
        loss = train_local(model, loader, epochs, learning_rate,
                           optimizer=optimizer, grad_correction=correction)
        final = model.state_dict()
        scale = 1.0 / (steps * learning_rate) if steps > 0 else 0.0
        new_control = {
            name: client_control[name] - server_control[name] + (initial[name] - final[name]) * scale
            for name in initial
        }
    delta_control = {
        name: new_control[name] - client_control[name]
        for name in initial
    }
    return loss, new_control, delta_control


class CheckedScaffold(FedAvg):
    """Sample-weighted SCAFFOLD server strategy with global control variate tracking."""

    def __init__(self, num_clients):
        super().__init__(fraction_train=1.0, fraction_evaluate=1.0,
                         min_train_nodes=num_clients, min_evaluate_nodes=num_clients,
                         min_available_nodes=num_clients)
        self.num_clients = num_clients
        self.checked_rounds = []
        self.server_control = None

    def configure_train(self, server_round, arrays, config, grid):
        if self.server_control is None:
            self.server_control = zero_control(arrays.to_torch_state_dict())
        messages = list(super().configure_train(server_round, arrays, config, grid))
        control_record = ArrayRecord(self.server_control)
        for message in messages:
            message.content[SERVER_CONTROL] = control_record
        return messages

    def aggregate_train(self, server_round, replies):
        replies = list(replies)
        if len(replies) != self.num_clients or any(reply.has_error() for reply in replies):
            raise RuntimeError("A client update is missing or failed")
        weights = [float(reply.content["metrics"]["num-examples"]) for reply in replies]
        total = sum(weights)
        norm_weights = [w / total for w in weights]
        updates = [{name: tensor.detach().clone()
                    for name, tensor in reply.content["arrays"].to_torch_state_dict().items()}
                   for reply in replies]
        deltas = [{name: tensor.detach().clone()
                   for name, tensor in reply.content[DELTA_CONTROL].to_torch_state_dict().items()}
                  for reply in replies]

        aggregated = {}
        for name, ref_tensor in updates[0].items():
            avg = np.average(np.stack([state[name].numpy() for state in updates]), axis=0, weights=norm_weights)
            aggregated[name] = torch.from_numpy(avg.astype(ref_tensor.numpy().dtype, copy=False))

        for name in self.server_control:
            avg_delta = np.average(
                np.stack([delta[name].numpy() for delta in deltas]),
                axis=0,
                weights=norm_weights,
            )
            self.server_control[name] = self.server_control[name] + torch.from_numpy(
                avg_delta.astype(self.server_control[name].numpy().dtype, copy=False)
            )
        train_loss = float(sum(
            w * float(reply.content["metrics"]["train_loss"])
            for w, reply in zip(norm_weights, replies)
        ))
        self.checked_rounds.append(server_round)
        return ArrayRecord(aggregated), MetricRecord({"train_loss": train_loss})
