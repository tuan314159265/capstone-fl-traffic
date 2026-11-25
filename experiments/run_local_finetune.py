"""Fine-tune a FedAvg checkpoint per segment and score its common validation set."""
import argparse
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
from statistics import mean
import sys
import time

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data.constants import SPEED_SCALE
from src.data.traffic import client_loaders, prepared
from src.models.forecast import evaluate_model, make_model, train_local


def load_source(run_dir):
    checkpoint_path = run_dir / 'model.pt'
    checkpoint = torch.load(checkpoint_path, map_location='cpu', weights_only=True)
    config = checkpoint['config']
    dataset = config['dataset']
    report = json.loads((run_dir / 'metrics.json').read_text())
    saved_manifest = json.loads((run_dir / 'data_manifest.json').read_text())
    verification = json.loads((run_dir.parent / 'verification.json').read_text())
    if (checkpoint['synthetic_data'] or config['fl']['strategy'] != 'fedavg'
            or dataset['name'] != 'tomtom-snapshot' or not dataset.get('target_slots')
            or report.get('evaluation_split') != 'validation'):
        raise ValueError('Expected a real-data FedAvg cohort run scored on validation')
    if config != report['config'] or checkpoint['selected_round'] != report['selected_round']:
        raise ValueError('FedAvg checkpoint and report describe different runs')

    clients, manifest = prepared(config)
    if manifest != saved_manifest or manifest['sha256'] != verification['snapshot_sha256']:
        raise ValueError('Current data differs from the FedAvg run manifest')
    evaluation_ids = manifest['evaluation_client_ids']
    targets = [(clients[i]['segment_key'], timestamps, labels)
               for i in evaluation_ids
               for _, labels, timestamps in clients[i]['partitions']['validation']]
    target_digest = hashlib.sha256(json.dumps(targets).encode()).hexdigest()
    if (len(evaluation_ids) != verification['common_clients']
            or len(targets) != verification['common_validation_windows']
            or target_digest != verification['validation_sha256']):
        raise ValueError('Validation segments, timestamps or labels differ from the A/B run')
    reference = {row['segment_key']: row for row in report['final_evaluation']}
    if set(reference) != {clients[i]['segment_key'] for i in evaluation_ids}:
        raise ValueError('FedAvg validation report covers a different set of segments')
    return checkpoint, clients, set(evaluation_ids), reference, target_digest, manifest['sha256']


def score(model, validation, config, reference, segment_key):
    fedavg_mae = evaluate_model(model, validation, config)['mae_kmh']
    errors = [(x[:, -1, 0:1] - y).abs().mul(SPEED_SCALE).flatten().tolist()
              for x, y in validation]
    persistence_mae = mean(error for batch in errors for error in batch)
    for metric, value in [('mae_kmh', fedavg_mae), ('persistence_mae_kmh', persistence_mae)]:
        if not math.isclose(value, reference[metric], abs_tol=1e-6):
            raise ValueError(f'FedAvg run {metric} differs on segment {segment_key}')
    return fedavg_mae, persistence_mae


def fine_tune(checkpoint, clients, evaluation_ids, reference, epochs, lr):
    config = checkpoint['config']
    torch.manual_seed(config['seed'])
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    states = {epoch: {} for epoch in epochs}
    results = []

    for client_id, client in enumerate(clients):
        key = client['segment_key']
        loaders = client_loaders(config, client_id, round_id=checkpoint['selected_round'] + 1)
        train = loaders['train']
        validation = loaders['validation']
        model = make_model(config)
        model.load_state_dict(checkpoint['state_dict'])
        optimizer = torch.optim.Adam(model.parameters(), lr=lr)
        row = {'segment_key': key, 'train_windows': len(train.dataset),
               'validation_windows': 0, 'validation': None}
        if client_id in evaluation_ids:
            fedavg_mae, persistence_mae = score(model, validation, config, reference[key], key)
            row['validation_windows'] = len(validation.dataset)
            row['validation'] = {'fedavg_mae_kmh': fedavg_mae,
                                 'persistence_mae_kmh': persistence_mae,
                                 'fine_tune_mae_kmh_by_epoch': {}}

        previous_epoch = 0
        for epoch in epochs:
            train_local(model, train, epoch - previous_epoch, lr, optimizer=optimizer)
            if any(not torch.isfinite(tensor).all() for tensor in model.state_dict().values()):
                raise RuntimeError(f'Non-finite model for {key} after {epoch} epochs')
            states[epoch][key] = deepcopy(model.state_dict())
            if row['validation'] is not None:
                mae = evaluate_model(model, validation, config)['mae_kmh']
                row['validation']['fine_tune_mae_kmh_by_epoch'][epoch] = mae
            previous_epoch = epoch
        results.append(row)
    return results, states


def summarize(results, epochs):
    scored = [row['validation'] for row in results if row['validation'] is not None]
    train_windows = sum(row['train_windows'] for row in results)
    by_epoch = []
    for epoch in epochs:
        current = [node['fine_tune_mae_kmh_by_epoch'][epoch] for node in scored]
        improvement = [node['fedavg_mae_kmh'] - mae for node, mae in zip(scored, current)]
        by_epoch.append({
            'epochs': epoch, 'macro_mae_kmh': mean(current),
            'macro_improvement_vs_fedavg_kmh': mean(improvement),
            'segments_improved': sum(delta > 0 for delta in improvement),
            'segments_equal': sum(delta == 0 for delta in improvement),
            'segments_worsened': sum(delta < 0 for delta in improvement),
            'segments_beating_persistence': sum(
                mae < node['persistence_mae_kmh'] for node, mae in zip(scored, current)),
            'local_train_window_presentations': epoch * train_windows,
        })
    return {
        'train_segments': len(results), 'train_windows': train_windows,
        'validation_segments': len(scored),
        'validation_windows': sum(row['validation_windows'] for row in results),
        'fedavg_macro_mae_kmh': mean(row['fedavg_mae_kmh'] for row in scored),
        'persistence_macro_mae_kmh': mean(row['persistence_mae_kmh'] for row in scored),
        'fine_tune': by_epoch,
        'best_validation_epochs': min(by_epoch, key=lambda row: row['macro_mae_kmh'])['epochs'],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fedavg-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--epochs', nargs='+', type=int, default=[1, 3, 5])
    parser.add_argument('--lr', type=float, help='Defaults to the FedAvg learning rate.')
    args = parser.parse_args()
    if any(epoch < 1 for epoch in args.epochs):
        parser.error('--epochs must contain positive integers')
    epochs = sorted(set(args.epochs))
    if args.output_dir.exists():
        parser.error('--output-dir must be a new directory')

    started = time.monotonic()
    checkpoint, clients, ids, reference, validation_hash, snapshot_hash = load_source(args.fedavg_dir)
    config = checkpoint['config']
    lr = config['train']['lr'] if args.lr is None else args.lr
    if not math.isfinite(lr) or lr <= 0:
        parser.error('--lr must be positive and finite')
    results, states = fine_tune(checkpoint, clients, ids, reference, epochs, lr)
    source_checkpoint = args.fedavg_dir / 'model.pt'
    run_config = {
        'seed': config['seed'], 'device': 'cpu', 'optimizer': 'Adam',
        'learning_rate': lr, 'epochs': epochs, 'fedavg_config': config,
        'fedavg_checkpoint': str(source_checkpoint.resolve()),
        'fedavg_checkpoint_sha256': hashlib.sha256(source_checkpoint.read_bytes()).hexdigest(),
        'fedavg_selected_round': checkpoint['selected_round'],
        'snapshot_sha256': snapshot_hash, 'validation_sha256': validation_hash,
    }
    summary = {
        'method': 'fedavg_local_finetune', 'evaluation_split': 'validation',
        **summarize(results, epochs), 'elapsed_seconds': time.monotonic() - started,
        'config': run_config,
    }
    output = args.output_dir
    output.mkdir(parents=True, exist_ok=False)
    for epoch, models in states.items():
        torch.save({'config': run_config, 'epochs': epoch, 'states': models},
                   output / f'model_epoch_{epoch}.pt')
    (output / 'per_segment.json').write_text(json.dumps(results, indent=2, allow_nan=False) + '\n')
    (output / 'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: value for key, value in summary.items() if key != 'config'}, indent=2))


if __name__ == '__main__':
    main()
