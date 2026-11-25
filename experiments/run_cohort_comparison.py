"""Compare FedAvg train cohorts on identical validation targets."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.data.traffic import prepared


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--rounds', type=int, default=10)
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    snapshot = ROOT / 'data/raw/research_20261124'
    audit = json.loads((snapshot / 'audit/manifest.json').read_text())
    config = {
        'experiment': 'fedavg_cohort_comparison', 'seed': args.seed,
        'dataset': {'name': 'tomtom-snapshot', 'path': str(snapshot / 'tomtom.csv'),
                    'sample_minutes': 15, 'hist_len': 8, 'horizons': [1],
                    'target_slots': audit['periods']['full']['target_slots'],
                    'cohort_path': str(ROOT / 'data/plans/fedavg_cohorts_research_20261124.csv')},
        'fl': {'strategy': 'fedavg', 'num_clients': 0, 'num_rounds': args.rounds, 'local_epochs': 2},
        'model': {'backbone': 'gru', 'hidden_dim': 16},
        'train': {'device': 'cpu', 'batch_size': 16, 'lr': 0.003},
    }
    expected_hash = audit['source_sha256']['tomtom.csv']
    if hashlib.sha256((snapshot / 'tomtom.csv').read_bytes()).hexdigest() != expected_hash:
        raise ValueError('Snapshot hash differs from audited source')
    common_targets = []
    common_train = []
    for branch, expected_count, expected_train in [('a', 60, 6009), ('b', 82, 26551)]:
        current = copy.deepcopy(config)
        current['dataset']['cohort_branch'] = branch
        clients, manifest = prepared(current)
        assert len(clients) == expected_count
        assert sum(len(c['partitions']['train']) for c in clients) == expected_train
        common = [clients[i] for i in manifest['evaluation_client_ids']]
        assert len(common) == 60
        targets = [(c['segment_key'], ts, y) for c in common
                   for _, y, ts in c['partitions']['validation']]
        assert len(targets) == 19265
        assert len({(key, tuple(ts)) for key, ts, _ in targets}) == len(targets)
        common_targets.append(targets)
        common_train.append([(c['segment_key'], c['partitions']['train']) for c in common])
        (output / f'{branch}.json').write_text(json.dumps(current, indent=2) + '\n')
    assert common_targets[0] == common_targets[1]
    assert common_train[0] == common_train[1]
    (output / 'verification.json').write_text(json.dumps({
        'snapshot_sha256': expected_hash, 'common_clients': 60, 'common_validation_windows': 19265,
        'identical_common_train_windows': True, 'identical_validation_targets_and_labels': True,
        'validation_sha256': hashlib.sha256(json.dumps(common_targets[0]).encode()).hexdigest(),
    }, indent=2) + '\n')
    for branch in ('a', 'b'):
        subprocess.run([sys.executable, str(ROOT / 'experiments/run_experiment.py'),
                        '--config', str(output / f'{branch}.json'),
                        '--output-dir', str(output / branch)], cwd=ROOT, check=True)
    reports = [json.loads((output / branch / 'metrics.json').read_text()) for branch in ('a', 'b')]
    assert reports[0]['initial_model_sha256'] == reports[1]['initial_model_sha256']
    metrics = [{row['segment_key']: row for row in r['final_evaluation']} for r in reports]
    deltas = {key: metrics[0][key]['mae_kmh'] - metrics[1][key]['mae_kmh'] for key in metrics[0]}
    summary = {
        'seed': args.seed, 'rounds': args.rounds, 'evaluation_split': 'validation',
        'a_mae_kmh': reports[0]['evaluation_mae_kmh'], 'b_mae_kmh': reports[1]['evaluation_mae_kmh'],
        'persistence_mae_kmh': reports[0]['persistence_evaluation_mae_kmh'],
        'macro_improvement_kmh': sum(deltas.values()) / len(deltas),
        'improved_clients': sum(v > 0 for v in deltas.values()),
        'equal_clients': sum(v == 0 for v in deltas.values()),
        'worsened_clients': sum(v < 0 for v in deltas.values()),
        'per_segment_improvement_kmh': deltas,
        'cost': {branch: {key: r[key] for key in ('elapsed_seconds', 'logical_model_bytes',
                                                 'train_window_presentations', 'selected_round')}
                 for branch, r in zip(('a', 'b'), reports)},
    }
    (output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({k: v for k, v in summary.items() if k != 'per_segment_improvement_kmh'}))


if __name__ == '__main__':
    main()
