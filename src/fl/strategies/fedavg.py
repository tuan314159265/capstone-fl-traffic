"""Use Flower's real FedAvg with verified sample-weighted or quality-weighted aggregation."""

import numpy as np
import torch
from flwr.app import ArrayRecord, MetricRecord
from flwr.serverapp.strategy import FedAvg

from src.metrics.freshness import staleness_weight, update_staleness
from src.metrics.reliability import server_quality_weights


class CheckedFedAvg(FedAvg):
    def __init__(self, num_clients, *, quality_weighted=False, staleness_decay=1.0):
        super().__init__(fraction_train=1.0, fraction_evaluate=1.0,
                         min_train_nodes=num_clients, min_evaluate_nodes=num_clients,
                         min_available_nodes=num_clients)
        self.num_clients = num_clients
        self.quality_weighted = quality_weighted
        self.staleness_decay = staleness_decay
        self.checked_rounds = []
        self.aggregation_logs = []

    def aggregate_train(self, server_round, replies):
        replies = list(replies)
        if len(replies) != self.num_clients or any(reply.has_error() for reply in replies):
            raise RuntimeError("A client update is missing or failed")
        counts = [float(reply.content["metrics"]["num-examples"]) for reply in replies]
        updates = [{name: tensor.detach().clone()
                    for name, tensor in reply.content["arrays"].to_torch_state_dict().items()}
                   for reply in replies]

        if not self.quality_weighted:
            arrays, metrics = super().aggregate_train(server_round, replies)
            if arrays is None:
                raise RuntimeError("FedAvg did not return model weights")
            for name, actual in arrays.to_torch_state_dict().items():
                expected = np.average(np.stack([state[name].numpy() for state in updates]), axis=0, weights=counts)
                np.testing.assert_allclose(actual.numpy(), expected, rtol=1e-5, atol=1e-7)
            self.checked_rounds.append(server_round)
            return arrays, metrics

        raw_qualities = []
        effective_qualities = []
        client_entries = []
        for idx, reply in enumerate(replies):
            rec = reply.content["metrics"]
            partition_id = int(rec.get("partition-id", idx))
            q_k = float(rec.get("quality-q", 1.0))
            created_round = int(rec.get("created-round", server_round))
            tau_k = update_staleness(server_round, created_round)
            eff_q = q_k * staleness_weight(tau_k, self.staleness_decay)
            raw_qualities.append(q_k)
            effective_qualities.append(eff_q)
            client_entries.append({
                "partition_id": partition_id,
                "n_k": counts[idx],
                "q_k": q_k,
                "created_round": created_round,
                "received_round": server_round,
                "staleness_rounds": tau_k,
            })

        weights, fallback_used = server_quality_weights(counts, effective_qualities)
        for entry, weight in zip(client_entries, weights):
            entry["effective_weight"] = weight

        aggregated = {}
        for name, ref_tensor in updates[0].items():
            stacked = np.stack([state[name].numpy() for state in updates])
            avg = np.average(stacked, axis=0, weights=weights)
            aggregated[name] = torch.from_numpy(avg.astype(ref_tensor.numpy().dtype, copy=False))

        train_loss = float(sum(
            weight * float(reply.content["metrics"]["train_loss"])
            for weight, reply in zip(weights, replies)
        ))
        self.aggregation_logs.append({
            "round": server_round,
            "fallback_used": fallback_used,
            "clients": client_entries,
        })
        self.checked_rounds.append(server_round)
        return ArrayRecord(aggregated), MetricRecord({"train_loss": train_loss})
