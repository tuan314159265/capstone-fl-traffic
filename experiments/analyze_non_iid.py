"""Export full 82-segment Non-IID profiles and analyze cross-method validation errors."""

import argparse
import csv
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import statistics as stats
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.metrics.heterogeneity import (
    choose_lambda_by_h,
    dataset_non_iid_summary,
    describe_segments,
    train_slots,
)


def read_json(path):
    return json.loads(path.read_text())


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')


def spearman_rank_correlation(pairs):
    clean = [(x, y) for x, y in pairs if x is not None and y is not None and math.isfinite(x) and math.isfinite(y)]
    if len(clean) < 3:
        return None
    xs, ys = zip(*clean)
    if len(set(xs)) < 2 or len(set(ys)) < 2:
        return None
    return float(stats.correlation(xs, ys, method='ranked'))


def summarize_mae(per_segment, local_mae=None, fedavg_mae=None):
    keys = sorted(per_segment)
    values = [per_segment[k] for k in keys]
    tail_count = max(1, math.ceil(len(values) * 0.1))
    summary = {
        'segments': len(values),
        'macro_mae_kmh': stats.mean(values),
        'median_mae_kmh': stats.median(values),
        'worst_decile_mae_kmh': stats.mean(sorted(values, reverse=True)[:tail_count]),
        'worst_node_mae_kmh': max(values),
        'node_mae_std_kmh': stats.pstdev(values),
    }
    if fedavg_mae is not None:
        gains = [fedavg_mae[k] - per_segment[k] for k in keys]
        summary.update(
            macro_gain_vs_fedavg_b_kmh=stats.mean(gains),
            segments_beating_fedavg_b=sum(g > 0 for g in gains),
            segments_worse_than_fedavg_b=sum(g < 0 for g in gains),
        )
    if local_mae is not None:
        diffs = [per_segment[k] - local_mae[k] for k in keys]
        neg = [d for d in diffs if d > 0]
        summary.update(
            macro_gain_vs_local_kmh=stats.mean(-d for d in diffs),
            negative_transfer_segments=len(neg),
            negative_transfer_rate=len(neg) / len(keys),
            mean_negative_transfer_kmh=stats.mean(neg) if neg else 0.0,
            max_negative_transfer_kmh=max(neg) if neg else 0.0,
            segments_beating_local=sum(d < 0 for d in diffs),
        )
    return summary


def assign_tertile_groups(profiles, eval_keys, field):
    values = [profiles[k][field] for k in eval_keys if profiles[k].get(field) is not None]
    if len(values) < 3:
        return {k: 'insufficient_support' for k in eval_keys}
    low, high = stats.quantiles(values, n=3, method='inclusive')
    labels = {}
    for k in eval_keys:
        val = profiles[k].get(field)
        if val is None:
            labels[k] = 'insufficient_support'
        elif val < low:
            labels[k] = 'low'
        elif val > high:
            labels[k] = 'high'
        else:
            labels[k] = 'middle'
    return labels


def stratified_table(group_map, method_scores):
    buckets = {}
    for key, label in group_map.items():
        buckets.setdefault(label, []).append(key)
    result = {}
    for label in sorted(buckets):
        keys = buckets[label]
        result[label] = {
            'segments': len(keys),
            'macro_mae_kmh': {
                name: stats.mean(scores[k] for k in keys)
                for name, scores in method_scores.items()
            },
        }
    return result


def load_worker_scores(path, expected_keys, expected_snapshot):
    data = read_json(path)
    if data['snapshot_sha256'] != expected_snapshot:
        raise ValueError(f'{path} snapshot_sha256 mismatch')
    if data.get('evaluation_split', 'test') != 'validation':
        raise ValueError(f'{path} is not a validation run')
    scores = {node['segment_key']: node['mae_kmh'] for node in data['nodes']}
    if set(scores) != expected_keys:
        raise ValueError(f'{path} segment keys do not match validation cohort')
    return scores, data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fedavg-dir', type=Path, required=True)
    parser.add_argument('--audit-dir', type=Path, required=True)
    parser.add_argument('--baselines-dir', type=Path, required=True)
    parser.add_argument('--finetune-dir', type=Path, required=True)
    parser.add_argument('--ditto-profiles-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()

    source = read_json(args.fedavg_dir / 'data_manifest.json')
    audit = read_json(args.audit_dir / 'manifest.json')
    slots_path = args.audit_dir / 'segment_slots.csv'
    slot_hash = hashlib.sha256(slots_path.read_bytes()).hexdigest()
    if source['sha256'] != audit['source_sha256']['tomtom.csv'] or slot_hash != audit['artifact_sha256']['segment_slots.csv']:
        raise ValueError('Audit segment_slots.csv does not match benchmark snapshot')

    start = datetime.fromisoformat(source['target_range_utc'][0])
    stop = datetime.fromisoformat(source['cutoffs_utc'][0])
    clients = {row['segment_key']: row for row in source['clients']}
    eval_keys = {source['clients'][i]['segment_key'] for i in source['evaluation_client_ids']}

    grouped = train_slots(slots_path, clients, start, stop)
    profiles = describe_segments(grouped, start, stop, source['sample_minutes'], clients)
    low_h, high_h = choose_lambda_by_h(profiles)

    # Quantity group: low_sample (<= 60 train windows: late-start cohort) vs high_sample (> 60)
    for key, row in profiles.items():
        row['in_common_validation'] = key in eval_keys
        row['quantity_group'] = 'low_sample_le60' if row['train_windows'] <= 60 else 'high_sample_gt60'

    non_iid_summary = dataset_non_iid_summary(profiles)
    non_iid_summary['heterogeneity_h_tertiles'] = [low_h, high_h]
    non_iid_summary['validation_segments'] = len(eval_keys)

    # Load all +15m validation methods on the exact 60-segment cohort
    fedavg_b = read_json(args.fedavg_dir / 'metrics.json')
    fedavg_a = read_json(args.fedavg_dir.parent / 'a/metrics.json')
    persistence_scores = {row['segment_key']: row['persistence_mae_kmh'] for row in fedavg_b['final_evaluation']}
    fedavg_b_scores = {row['segment_key']: row['mae_kmh'] for row in fedavg_b['final_evaluation']}
    fedavg_a_scores = {row['segment_key']: row['mae_kmh'] for row in fedavg_a['final_evaluation']}

    local_scores, local_meta = load_worker_scores(
        args.baselines_dir / 'local/metrics.json', eval_keys, source['sha256']
    )
    central_scores, central_meta = load_worker_scores(
        args.baselines_dir / 'centralized/metrics.json', eval_keys, source['sha256']
    )

    method_scores = {
        'persistence': persistence_scores,
        'local_gru': local_scores,
        'centralized_gru': central_scores,
        'fedavg_a_60': fedavg_a_scores,
        'fedavg_b_82': fedavg_b_scores,
    }
    method_meta = {
        'local_gru': {'selected_rounds': local_meta['selected_rounds'], 'elapsed_seconds': local_meta['elapsed_seconds']},
        'centralized_gru': {'selected_rounds': central_meta['selected_rounds'], 'elapsed_seconds': central_meta['elapsed_seconds']},
    }

    for sub in sorted(args.baselines_dir.iterdir()):
        if sub.is_dir() and sub.name.startswith('fedprox') and (sub / 'metrics.json').exists():
            scores, meta = load_worker_scores(sub / 'metrics.json', eval_keys, source['sha256'])
            method_scores[sub.name] = scores
            method_meta[sub.name] = {
                'selected_rounds': meta['selected_rounds'],
                'elapsed_seconds': meta['elapsed_seconds'],
                'logical_model_bytes': meta['logical_model_bytes'],
            }

    ft_rows = read_json(args.finetune_dir / 'per_segment.json')
    ft_scores = {
        row['segment_key']: row['validation']['fine_tune_mae_kmh_by_epoch']['10']
        for row in ft_rows if row['validation'] is not None
    }
    if set(ft_scores) != eval_keys:
        raise ValueError('Fine-tune segment keys mismatch')
    method_scores['fedavg_b_finetune_10ep'] = ft_scores

    ditto_rows = read_json(args.ditto_profiles_dir / 'per_segment.json')
    ditto_common = {row['segment_key']: row['common_mae_kmh'] for row in ditto_rows}
    ditto_profile = {row['segment_key']: row['profile_mae_kmh'] for row in ditto_rows}
    if set(ditto_common) != eval_keys:
        raise ValueError('Ditto segment keys mismatch')
    method_scores['ditto_lambda_01'] = ditto_common
    method_scores['ditto_lambda_by_h'] = ditto_profile

    method_summary = {
        name: summarize_mae(scores, local_mae=local_scores, fedavg_mae=fedavg_b_scores)
        for name, scores in method_scores.items()
    }

    # Stratifications across distinct Non-IID dimensions (all 60 validation segments)
    stratifications = {
        'by_quantity_group': stratified_table(
            {k: profiles[k]['quantity_group'] for k in eval_keys}, method_scores
        ),
        'by_speed_w1_tertile': stratified_table(
            assign_tertile_groups(profiles, eval_keys, 'speed_w1_vs_pooled_kmh'), method_scores
        ),
        'by_speed_js_tertile': stratified_table(
            assign_tertile_groups(profiles, eval_keys, 'speed_js_vs_pooled'), method_scores
        ),
        'by_diurnal_h_group': stratified_table(
            {k: profiles[k]['heterogeneity_group'] for k in eval_keys}, method_scores
        ),
        'by_volatility_p90_tertile': stratified_table(
            assign_tertile_groups(profiles, eval_keys, 'p90_abs_speed_change_kmh'), method_scores
        ),
        'by_shift_w1_halves_tertile': stratified_table(
            assign_tertile_groups(profiles, eval_keys, 'shift_speed_w1_halves_kmh'), method_scores
        ),
        'by_reliability_tertile': stratified_table(
            assign_tertile_groups(profiles, eval_keys, 'reliability_score'), method_scores
        ),
    }

    # Spearman correlations between each Non-IID dimension and method errors / gains
    non_iid_fields = [
        'train_windows',
        'speed_js_vs_pooled',
        'speed_w1_vs_pooled_kmh',
        'speed_w1_vs_equal_client_kmh',
        'ratio_w1_vs_pooled',
        'heterogeneity_h',
        'p90_abs_speed_change_kmh',
        'shift_speed_w1_halves_kmh',
        'coverage_q',
        'mean_confidence',
        'reliability_score',
        'largest_internal_gap_slots',
        'data_age_minutes_at_train_cutoff',
    ]
    derived_targets = {
        'gain_finetune_vs_fedavg_b': {k: fedavg_b_scores[k] - ft_scores[k] for k in eval_keys},
        'gain_ditto_vs_fedavg_b': {k: fedavg_b_scores[k] - ditto_common[k] for k in eval_keys},
        'neg_transfer_fedavg_b_vs_local': {k: fedavg_b_scores[k] - local_scores[k] for k in eval_keys},
        'neg_transfer_ditto_vs_local': {k: ditto_common[k] - local_scores[k] for k in eval_keys},
        'neg_transfer_finetune_vs_local': {k: ft_scores[k] - local_scores[k] for k in eval_keys},
    }
    correlations = {}
    for field in non_iid_fields:
        correlations[field] = {
            'vs_method_mae': {
                name: spearman_rank_correlation([(profiles[k].get(field), scores[k]) for k in eval_keys])
                for name, scores in method_scores.items()
            },
            'vs_deltas': {
                name: spearman_rank_correlation([(profiles[k].get(field), scores[k]) for k in eval_keys])
                for name, scores in derived_targets.items()
            },
        }

    # Build joined per-segment table (all 82 segments; validation MAE null for the 22 early-stop segments)
    csv_fields = [
        'segment_key', 'in_common_validation', 'quantity_group',
        'train_windows', 'train_slots', 'train_days',
        'mean_speed_kmh', 'std_speed_kmh', 'mean_speed_over_free_flow',
        'speed_js_vs_pooled', 'speed_js_vs_equal_client',
        'speed_w1_vs_pooled_kmh', 'speed_w1_vs_equal_client_kmh', 'ratio_w1_vs_pooled',
        'heterogeneity_h', 'heterogeneity_group', 'matched_peer_hours',
        'median_abs_speed_change_kmh', 'p90_abs_speed_change_kmh',
        'shift_early_to_late_train', 'shift_speed_js_halves', 'shift_speed_w1_halves_kmh',
        'coverage_q', 'largest_internal_gap_slots', 'longest_consecutive_run_slots',
        'mean_confidence', 'reliability_score', 'data_age_minutes_at_train_cutoff',
    ] + [f'mae_{name}' for name in method_scores]

    joined_rows = []
    for key in sorted(profiles):
        row = {field: profiles[key].get(field) for field in csv_fields if not field.startswith('mae_')}
        for name, scores in method_scores.items():
            row[f'mae_{name}'] = scores.get(key)
        joined_rows.append(row)

    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / 'segment_non_iid_profiles.json', list(profiles.values()))
    write_json(out / 'dataset_non_iid_summary.json', non_iid_summary)
    write_json(out / 'cross_method_analysis.json', {
        'evaluation_split': 'validation',
        'snapshot_sha256': source['sha256'],
        'segment_slots_sha256': slot_hash,
        'train_segments': len(profiles),
        'validation_segments': len(eval_keys),
        'methods': method_summary,
        'method_meta': method_meta,
        'stratifications': stratifications,
        'spearman_correlations': correlations,
    })
    with (out / 'segment_non_iid_joined.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=csv_fields)
        writer.writeheader()
        writer.writerows(joined_rows)

    print(json.dumps({
        'non_iid_summary': non_iid_summary,
        'methods': method_summary,
    }, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
