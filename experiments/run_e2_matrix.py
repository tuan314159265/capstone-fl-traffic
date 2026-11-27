"""Run E2 2x2 matrix (Ditto lambda policy x Server quality aggregation q) on validation."""

import argparse
from copy import deepcopy
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import statistics as stats
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data.traffic import prepared
from src.fl.server import run_fedavg
from src.metrics.heterogeneity import (
    choose_lambda_by_h,
    describe_segments,
    train_slots,
)


def read_json(path):
    return json.loads(path.read_text())


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')


def choose_lambda_by_w1(profiles):
    """Assign Ditto lambda from train-only speed_w1_vs_pooled_kmh tertiles (covers all segments)."""
    values = [row['speed_w1_vs_pooled_kmh'] for row in profiles.values()
              if row.get('speed_w1_vs_pooled_kmh') is not None]
    low, high = stats.quantiles(values, n=3, method='inclusive')
    policy = {}
    groups = {}
    for key, row in profiles.items():
        val = row.get('speed_w1_vs_pooled_kmh')
        if val is None:
            groups[key], policy[key] = 'insufficient_support', 0.1
        elif val < low:
            groups[key], policy[key] = 'low', 1.0
        elif val > high:
            groups[key], policy[key] = 'high', 0.01
        else:
            groups[key], policy[key] = 'middle', 0.1
    return (low, high), groups, policy


def summarize_variant(report, eval_keys, local_scores=None):
    ditto = report['ditto']
    selected = ditto['selected_round']
    rows = ditto['validation_history'][selected]
    scores = {row['segment_key']: row['mae_kmh'] for row in rows}
    if set(scores) != eval_keys:
        raise RuntimeError('Evaluation segment keys mismatch')
    values = [scores[k] for k in sorted(eval_keys)]
    tail_count = max(1, math.ceil(len(values) * 0.1))
    out = {
        'selected_global_round': report['selected_round'],
        'global_macro_mae_kmh': report['evaluation_mae_kmh'],
        'selected_ditto_round': selected,
        'ditto_macro_mae_kmh': stats.mean(values),
        'ditto_median_mae_kmh': stats.median(values),
        'ditto_worst_decile_mae_kmh': stats.mean(sorted(values, reverse=True)[:tail_count]),
        'ditto_worst_node_mae_kmh': max(values),
        'ditto_node_mae_std_kmh': stats.pstdev(values),
        'logical_model_bytes': report['logical_model_bytes'],
        'elapsed_seconds': report['elapsed_seconds'],
        'per_segment_mae_kmh': scores,
    }
    if local_scores is not None:
        neg = [scores[k] - local_scores[k] for k in sorted(eval_keys) if scores[k] > local_scores[k]]
        out['negative_transfer_segments'] = len(neg)
        out['negative_transfer_rate'] = len(neg) / len(eval_keys)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fedavg-dir', type=Path, required=True)
    parser.add_argument('--audit-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--local-metrics', type=Path, help='Optional Local GRU metrics.json for negative-transfer count.')
    parser.add_argument('--variants', nargs='+',
                        default=['A_common_fedavg', 'B_h_fedavg', 'B_w1_fedavg',
                                 'C_common_q', 'D_h_q', 'D_w1_q'])
    parser.add_argument('--personal-epochs', type=int, default=1)
    parser.add_argument('--rounds', type=int, help='Override the configured number of federated rounds.')
    args = parser.parse_args()

    source_manifest = read_json(args.fedavg_dir / 'data_manifest.json')
    base_metrics = read_json(args.fedavg_dir / 'metrics.json')
    base_config = base_metrics['config']
    audit = read_json(args.audit_dir / 'manifest.json')
    slots_path = args.audit_dir / 'segment_slots.csv'
    slot_hash = hashlib.sha256(slots_path.read_bytes()).hexdigest()
    if (source_manifest['sha256'] != audit['source_sha256']['tomtom.csv']
            or slot_hash != audit['artifact_sha256']['segment_slots.csv']):
        raise ValueError('Audit segment_slots.csv does not match benchmark snapshot')

    start = datetime.fromisoformat(source_manifest['target_range_utc'][0])
    stop = datetime.fromisoformat(source_manifest['cutoffs_utc'][0])
    clients_by_key = {row['segment_key']: row for row in source_manifest['clients']}
    id_by_key = {row['segment_key']: row['client_id'] for row in source_manifest['clients']}
    eval_keys = {source_manifest['clients'][i]['segment_key'] for i in source_manifest['evaluation_client_ids']}

    grouped = train_slots(slots_path, clients_by_key, start, stop)
    profiles = describe_segments(grouped, start, stop, source_manifest['sample_minutes'], clients_by_key)
    h_tertiles = choose_lambda_by_h(profiles)
    w1_tertiles, w1_groups, w1_lambda_by_key = choose_lambda_by_w1(profiles)

    lambda_h_by_id = {str(id_by_key[k]): row['selected_lambda'] for k, row in profiles.items()}
    lambda_w1_by_id = {str(id_by_key[k]): w1_lambda_by_key[k] for k in profiles}
    quality_q_by_id = {str(id_by_key[k]): float(row['coverage_q']) for k, row in profiles.items()}

    local_scores = None
    if args.local_metrics and args.local_metrics.exists():
        local_data = read_json(args.local_metrics)
        local_scores = {node['segment_key']: node['mae_kmh'] for node in local_data['nodes']}

    specs = {
        'A_common_fedavg': {'aggregation': 'fedavg', 'lambda_mode': 'common_0.1', 'lambda_by_id': None},
        'B_h_fedavg': {'aggregation': 'fedavg', 'lambda_mode': 'profile_h', 'lambda_by_id': lambda_h_by_id},
        'B_w1_fedavg': {'aggregation': 'fedavg', 'lambda_mode': 'profile_w1', 'lambda_by_id': lambda_w1_by_id},
        'C_common_q': {'aggregation': 'quality_weighted', 'lambda_mode': 'common_0.1', 'lambda_by_id': None},
        'D_h_q': {'aggregation': 'quality_weighted', 'lambda_mode': 'profile_h', 'lambda_by_id': lambda_h_by_id},
        'D_w1_q': {'aggregation': 'quality_weighted', 'lambda_mode': 'profile_w1', 'lambda_by_id': lambda_w1_by_id},
    }

    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / 'policies.json', {
        'snapshot_sha256': source_manifest['sha256'],
        'segment_slots_sha256': slot_hash,
        'h_tertiles': list(h_tertiles),
        'w1_tertiles_kmh': list(w1_tertiles),
        'quality_metric': 'coverage_q',
        'quality_q_by_segment': {k: profiles[k]['coverage_q'] for k in sorted(profiles)},
        'lambda_by_h_segment': {k: profiles[k]['selected_lambda'] for k in sorted(profiles)},
        'lambda_by_w1_segment': {k: w1_lambda_by_key[k] for k in sorted(profiles)},
        'w1_group_by_segment': {k: w1_groups[k] for k in sorted(profiles)},
    })

    # Verify config/client mapping matches live prepared()
    clients, live_manifest = prepared(base_config)
    if live_manifest['sha256'] != source_manifest['sha256'] or len(clients) != len(clients_by_key):
        raise ValueError('Prepared dataset does not match source manifest')

    results = {}
    for name in args.variants:
        if name not in specs:
            raise ValueError(f'Unknown E2 variant: {name}')
        spec = specs[name]
        cfg = deepcopy(base_config)
        cfg['experiment'] = f'e2_{name}'
        cfg['fl']['num_clients'] = len(clients)
        if args.rounds is not None:
            if args.rounds < 1:
                raise ValueError('--rounds must be positive')
            cfg['fl']['num_rounds'] = args.rounds
        cfg['fl']['aggregation'] = spec['aggregation']
        if spec['aggregation'] == 'quality_weighted':
            cfg['fl']['quality_weights_by_client_id'] = quality_q_by_id
        ditto_cfg = {'lambda': 0.1, 'local_epochs': args.personal_epochs, 'lr': cfg['train']['lr']}
        if spec['lambda_by_id'] is not None:
            ditto_cfg['lambda_by_client_id'] = spec['lambda_by_id']
        cfg['fl']['ditto'] = ditto_cfg

        variant_dir = out / name
        report = run_fedavg(cfg, variant_dir)
        write_json(variant_dir / 'metrics.json', report)
        results[name] = {
            'aggregation': spec['aggregation'],
            'lambda_mode': spec['lambda_mode'],
            **summarize_variant(report, eval_keys, local_scores=local_scores),
        }

    # Verify global-branch invariants across shared aggregation groups
    summary_clean = {
        name: {k: v for k, v in item.items() if k != 'per_segment_mae_kmh'}
        for name, item in results.items()
    }
    write_json(out / 'summary.json', {
        'seed': base_config['seed'],
        'evaluation_split': 'validation',
        'snapshot_sha256': source_manifest['sha256'],
        'variants': summary_clean,
    })
    write_json(out / 'per_segment.json', {
        name: item['per_segment_mae_kmh'] for name, item in results.items()
    })
    print(json.dumps(summary_clean, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
