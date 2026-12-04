"""Run a bounded Flower FedAvg smoke workflow and save reproducible artifacts."""

import hashlib
import importlib.metadata
import math
from pathlib import Path
import random
try:
    import resource
except ImportError:
    class _ResourceDummy:
        RUSAGE_SELF = 0
        @staticmethod
        def getrusage(who):
            class _Usage: ru_maxrss = 64 * 1024
            return _Usage()
    resource = _ResourceDummy()
import time

import numpy as np
import torch
from flwr.app import ArrayRecord, ConfigRecord, MetricRecord

from src.data.constants import SPEED_SCALE
from src.data.loaders import client_loaders
from src.data.traffic import comparison_split, prepared
from src.fl.client import make_client_app
from src.fl.sequential_grid import SequentialGrid
from src.fl.strategies.ditto import PERSONAL_MODEL
from src.fl.strategies.fedavg import CheckedFedAvg
from src.fl.strategies.scaffold import CheckedScaffold
from src.models.forecast import evaluate_model, make_model


def run_fedavg(config, output_dir):
    started = time.monotonic()
    seed = config["seed"]
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.set_num_threads(1)
    if torch.get_num_interop_threads() != 1:
        torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    model = make_model(config)
    initial = {name: tensor.detach().clone() for name, tensor in model.state_dict().items()}
    count = config["fl"]["num_clients"]
    grid = SequentialGrid(make_client_app(config), count, seed)
    if config["fl"]["strategy"] == "scaffold":
        strategy = CheckedScaffold(count)
    else:
        quality_weighted = config["fl"].get("aggregation") == "quality_weighted"
        strategy = CheckedFedAvg(
            count,
            quality_weighted=quality_weighted,
            staleness_decay=config["fl"].get("staleness_decay", 1.0),
        )
    validation_history = {}
    real = config['dataset']['name'] == 'tomtom-snapshot'
    evaluation_ids = list(range(count))
    clients = None
    if real:
        clients, manifest = prepared(config)
        evaluation_ids = manifest.get('evaluation_client_ids', evaluation_ids)
    best = {'mae': float('inf'), 'round': None, 'state': None}
    ditto_options = config['fl'].get('ditto')
    personal_history = {}
    best_personal = {'mae': float('inf'), 'round': None, 'states': None}

    def evaluate_personal(round_id):
        states = {int(context.node_config['partition-id']):
                  context.state[PERSONAL_MODEL].to_torch_state_dict()
                  for context in grid.contexts.values()}
        per_segment = []
        for client_id in evaluation_ids:
            model.load_state_dict(states[client_id])
            metrics = evaluate_model(model, client_loaders(config, client_id)['validation'], config)
            per_segment.append({'segment_key': clients[client_id]['segment_key'], **metrics})
        personal_history[round_id] = per_segment
        score = float(np.mean([item['mae_kmh'] for item in per_segment]))
        if not math.isfinite(score):
            raise RuntimeError(f'Non-finite Ditto MAE in round {round_id}')
        if score < best_personal['mae']:
            best_personal.update(mae=score, round=round_id, states=states)

    def evaluate_global(round_id, arrays):
        model.load_state_dict(arrays.to_torch_state_dict())
        per_client = [evaluate_model(model, client_loaders(config, i)["validation"], config)
                      for i in evaluation_ids]
        validation_history[round_id] = per_client
        score = float(np.mean([item['mae_kmh'] for item in per_client]))
        if round_id > 0 and score < best['mae']:
            best.update(mae=score, round=round_id,
                        state={k: v.detach().clone() for k, v in model.state_dict().items()})
        if ditto_options is not None and round_id > 0:
            evaluate_personal(round_id)
        return MetricRecord({"mae_kmh": score})

    result = strategy.start(
        grid=grid, initial_arrays=ArrayRecord(initial),
        num_rounds=config["fl"]["num_rounds"], timeout=120,
        train_config=ConfigRecord({"lr": config["train"]["lr"]}),
        evaluate_fn=evaluate_global,
    )
    expected_rounds = list(range(1, config["fl"]["num_rounds"] + 1))
    if strategy.checked_rounds != expected_rounds:
        raise RuntimeError("Not all aggregation rounds completed")
    if len(grid.calls) != count * len(expected_rounds) * 2:
        raise RuntimeError("A training or validation client call is missing")
    final = result.arrays.to_torch_state_dict()
    if not any(not torch.equal(initial[name], final[name]) for name in initial):
        raise RuntimeError("Training did not change any model weights")
    if any(not torch.isfinite(tensor).all() for tensor in final.values()):
        raise RuntimeError("Model contains non-finite weights")
    if real:
        final = best['state']
    model.load_state_dict(final)
    evaluation_split = comparison_split(config)
    evaluation = []
    partition_sizes = [
        {"client_id": client_id, **{name: len(loader.dataset) for name, loader
                                    in client_loaders(config, client_id).items()}}
        for client_id in range(count)
    ]
    for client_id in evaluation_ids:
        loaders = client_loaders(config, client_id)
        loader = loaders[evaluation_split]
        evaluation.append({"client_id": client_id, **evaluate_model(model, loader, config)})
        if real:
            evaluation[-1]['segment_key'] = clients[client_id]['segment_key']
            errors = []
            for x, y in loader:
                errors.extend(((x[:, -1, 0:1] - y).abs() * SPEED_SCALE).tolist())
            evaluation[-1]['persistence_mae_kmh'] = float(np.mean(errors))
    if not all(math.isfinite(item["mae_kmh"]) for item in evaluation):
        raise RuntimeError("Non-finite evaluation metrics")
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    checkpoint = output / "model.pt"
    torch.save({"state_dict": final, "config": config, "synthetic_data": not real,
                "selected_round": best['round'] if real else expected_rounds[-1]}, checkpoint)
    restored = torch.load(checkpoint, map_location="cpu", weights_only=True)
    if not all(torch.equal(final[name], restored["state_dict"][name]) for name in final):
        raise RuntimeError("Checkpoint round-trip changed model weights")
    report = {
        "initial_model_sha256": hashlib.sha256(b''.join(t.numpy().tobytes() for t in initial.values())).hexdigest(),
        "evaluation_client_ids": evaluation_ids,
        "train_window_presentations": sum(call['metrics']['num-examples'] for call in grid.calls
                                          if call['type'] == 'train') * config['fl']['local_epochs'],
        "status": "passed", "experiment": config["experiment"],
        "data_source": "tomtom_postgis_snapshot" if real else "synthetic_only_not_tomtom", "research_result": False,
        "selected_round": best['round'] if real else expected_rounds[-1],
        "selection": "lowest macro validation MAE among trained rounds (1..N)" if real else "last round",
        "initial_validation_mae_kmh": float(np.mean([m['mae_kmh'] for m in validation_history[0]])),
        "selected_validation_mae_kmh": best['mae'] if real else None,

        "runtime": "single_process_sequential_message_adapter", "device": "cpu",
        "versions": {name: importlib.metadata.version(name) for name in ["flwr", "torch", "numpy", "PyYAML"]},
        "config": config, "partition_sizes": partition_sizes,
        "aggregation_rounds_verified": strategy.checked_rounds,
        "model_parameters": sum(tensor.numel() for tensor in final.values()),
        "logical_model_bytes": grid.logical_model_bytes,
        "logical_bytes_note": "Tensor payload sizes only; no network or protocol overhead measured",
        "client_calls": grid.calls, "validation_history": validation_history,
        "checkpoint": "model.pt",
        "elapsed_seconds": time.monotonic() - started,
        "peak_process_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
    }
    mae = float(np.mean([item['mae_kmh'] for item in evaluation]))
    persistence_mae = float(np.mean([item['persistence_mae_kmh'] for item in evaluation])) if real else None
    if evaluation_split == 'test':
        report.update(test_mae_kmh=mae, persistence_test_mae_kmh=persistence_mae, final_test=evaluation)
    else:
        report.update(evaluation_split=evaluation_split, evaluation_mae_kmh=mae,
                      persistence_evaluation_mae_kmh=persistence_mae, final_evaluation=evaluation)
    if getattr(strategy, "aggregation_logs", None):
        report["aggregation_logs"] = strategy.aggregation_logs
    if ditto_options is not None:
        selected = best_personal['round']
        torch.save({'config': config, 'selected_round': selected,
                    'states': {clients[i]['segment_key']: state
                               for i, state in best_personal['states'].items()}},
                   output / 'personal_models.pt')
        report['ditto'] = {
            'selected_round': selected,
            'validation_history': personal_history,
            'selected_validation_mae_kmh': best_personal['mae'],
            'train_window_presentations': sum(
                call['metrics']['num-examples'] for call in grid.calls if call['type'] == 'train'
            ) * ditto_options['local_epochs'],
            'checkpoint': 'personal_models.pt',
        }
    return report
