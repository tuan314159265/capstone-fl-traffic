"""Run fixed-lambda Ditto with the archived FedAvg cohort's configuration."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean
import sys

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.run_local_finetune import load_source
from src.fl.server import run_fedavg


def verify_global(report, baseline, checkpoint, output):
    if report['initial_model_sha256'] != baseline['initial_model_sha256']:
        raise RuntimeError('Ditto and FedAvg used different initial global weights')
    if report['selected_round'] != baseline['selected_round']:
        raise RuntimeError('Ditto changed the selected global checkpoint round')
    for round_id, rows in report['validation_history'].items():
        expected = baseline['validation_history'][str(round_id)]
        if len(rows) != len(expected) or any(
            not math.isclose(row['mae_kmh'], ref['mae_kmh'], rel_tol=1e-6, abs_tol=1e-6)
            for row, ref in zip(rows, expected)
        ):
            raise RuntimeError(f'Ditto changed global validation MAE in round {round_id}')
    state = torch.load(output / 'model.pt', map_location='cpu', weights_only=True)['state_dict']
    for name, tensor in checkpoint['state_dict'].items():
        torch.testing.assert_close(state[name], tensor, rtol=1e-6, atol=1e-7)
    if report['logical_model_bytes'] != baseline['logical_model_bytes']:
        raise RuntimeError('Ditto changed the transmitted tensor payload size')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fedavg-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--lambda', dest='strength', type=float, required=True)
    parser.add_argument('--personal-epochs', type=int, default=1)
    args = parser.parse_args()
    if not math.isfinite(args.strength) or args.strength <= 0 or args.personal_epochs < 1:
        parser.error('lambda and personal epochs must be positive and finite')

    checkpoint, clients, ids, reference, validation_hash, snapshot_hash = load_source(args.fedavg_dir)
    config = checkpoint['config']
    config['fl']['ditto'] = {
        'lambda': args.strength, 'local_epochs': args.personal_epochs, 'lr': config['train']['lr'],
    }
    baseline = json.loads((args.fedavg_dir / 'metrics.json').read_text())
    output = args.output_dir
    output.mkdir(parents=True, exist_ok=False)
    report = run_fedavg(config, output)
    verify_global(report, baseline, checkpoint, output)
    ditto = report['ditto']
    selected = ditto['selected_round']
    rows = ditto['validation_history'][selected]
    deltas = [reference[row['segment_key']]['mae_kmh'] - row['mae_kmh'] for row in rows]
    summary = {
        'method': 'ditto', 'seed': config['seed'], 'config': config,
        'snapshot_sha256': snapshot_hash, 'validation_sha256': validation_hash,
        'reference_checkpoint': str((args.fedavg_dir / 'model.pt').resolve()),
        'global_branch_matches_fedavg': True,
        'validation_segments': len(ids),
        'validation_windows': sum(len(clients[i]['partitions']['validation']) for i in ids),
        'evaluation_split': 'validation', 'selected_round': selected,
        'ditto_macro_mae_kmh': ditto['selected_validation_mae_kmh'],
        'fedavg_macro_mae_kmh': baseline['evaluation_mae_kmh'],
        'persistence_macro_mae_kmh': baseline['persistence_evaluation_mae_kmh'],
        'macro_improvement_vs_fedavg_kmh': mean(deltas),
        'segments_improved_vs_fedavg': sum(delta > 0 for delta in deltas),
        'segments_equal_vs_fedavg': sum(delta == 0 for delta in deltas),
        'segments_worsened_vs_fedavg': sum(delta < 0 for delta in deltas),
        'segments_beating_persistence': sum(
            row['mae_kmh'] < reference[row['segment_key']]['persistence_mae_kmh'] for row in rows),
        'personal_train_window_presentations': ditto['train_window_presentations'],
        'logical_model_bytes': report['logical_model_bytes'],
    }
    for file, data in [('summary.json', summary), ('metrics.json', report)]:
        (output / file).write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: value for key, value in summary.items() if key != 'config'}, indent=2))


if __name__ == '__main__':
    main()
