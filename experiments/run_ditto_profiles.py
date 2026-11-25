"""Build segment profiles from training slots and evaluate a fixed Ditto lambda rule."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics as stats
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data.traffic import client_loaders, prepared
from src.models.forecast import evaluate_model, make_model

VN = timezone(timedelta(hours=7))
MIN_DAYS = 2
MIN_PEERS = 3
MIN_HOURS = 6


def read_json(path):
    return json.loads(path.read_text())


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')


def train_slots(path, keys, start, stop):
    grouped = {key: [] for key in keys}
    with path.open(newline='') as handle:
        for row in csv.DictReader(handle):
            key = row['segment_key']
            slot = datetime.fromisoformat(row['slot_utc'])
            collected = datetime.fromisoformat(row['collected_at'])
            if key not in grouped or not start <= slot < stop or collected >= stop:
                continue
            speed = float(row['current_speed_kmh'])
            free = float(row['free_flow_speed_kmh'] or 'nan')
            ratio = speed / free if math.isfinite(free) and free > 0 else None
            grouped[key].append((slot, collected, speed, ratio))
    return {key: sorted(rows) for key, rows in grouped.items()}


def time_profile(rows, by_day_type=False):
    values, days = defaultdict(list), defaultdict(set)
    for slot, _, _, ratio in rows:
        if ratio is None:
            continue
        local = slot.astimezone(VN)
        key = (local.hour, local.weekday() >= 5) if by_day_type else local.hour
        values[key].append(ratio)
        days[key].add(local.date())
    medians = {key: stats.median(group) for key, group in values.items()
               if len(days[key]) >= MIN_DAYS}
    return medians, {key: len(group) for key, group in days.items()}


def differences(profiles):
    by_hour = defaultdict(dict)
    for key, profile in profiles.items():
        for hour, value in profile.items():
            by_hour[hour][key] = value
    result = {}
    for key, profile in profiles.items():
        distances = []
        for hour, value in sorted(profile.items()):
            peers = [v for other, v in by_hour[hour].items() if other != key]
            if len(peers) >= MIN_PEERS:
                distances.append(abs(value - stats.median(peers)))
        result[key] = (stats.mean(distances) if len(distances) >= MIN_HOURS else None,
                       len(distances))
    return result


def describe_segments(grouped, start, stop, minutes, clients):
    interval = timedelta(minutes=minutes)
    midpoint = start + ((stop - start) // interval // 2) * interval
    early = {key: [row for row in rows if row[0] < midpoint] for key, rows in grouped.items()}
    late = {key: [row for row in rows if row[0] >= midpoint] for key, rows in grouped.items()}
    full_profiles = {key: time_profile(rows) for key, rows in grouped.items()}
    h_full = differences({key: item[0] for key, item in full_profiles.items()})
    h_early = differences({key: time_profile(rows)[0] for key, rows in early.items()})
    h_late = differences({key: time_profile(rows)[0] for key, rows in late.items()})
    result = {}
    for key, rows in grouped.items():
        hourly, daily_support = full_profiles[key]
        timestamps = [row[0] for row in rows]
        gaps = [(b - a) // interval - 1 for a, b in zip(timestamps, timestamps[1:])]
        expected = (stop - timestamps[0]) // interval if timestamps else 0
        last = max((row[1] for row in rows), default=None)
        changes = [abs(a[2] - b[2]) for a, b, gap in zip(rows, rows[1:], gaps) if gap == 0]
        earlier, _ = time_profile(early[key], by_day_type=True)
        later, _ = time_profile(late[key], by_day_type=True)
        matched = sorted(earlier.keys() & later.keys())
        shift = stats.mean(abs(earlier[h] - later[h]) for h in matched) if len(matched) >= MIN_HOURS else None
        result[key] = {
            'segment_key': key, 'train_windows': clients[key]['sizes']['train'],
            'train_slots': len(rows), 'expected_train_slots_since_first': expected,
            'coverage_q': len(rows) / expected if expected else None,
            'train_days': len({at.astimezone(VN).date() for at in timestamps}),
            'largest_internal_gap_slots': max(gaps, default=None),
            'missing_slots_after_last': (stop - timestamps[-1]) // interval - 1 if timestamps else None,
            'last_train_collection_at': last.isoformat() if last else None,
            'data_age_minutes_at_train_cutoff': (stop - last).total_seconds() / 60 if last else None,
            'median_abs_speed_change_kmh': stats.median(changes) if changes else None,
            'p90_abs_speed_change_kmh': stats.quantiles(changes, n=10, method='inclusive')[-1] if changes else None,
            'consecutive_slot_pairs': len(changes),
            'hourly_median_speed_over_free_flow': hourly, 'hourly_support_days': daily_support,
            'heterogeneity_h': h_full[key][0], 'matched_peer_hours': h_full[key][1],
            'heterogeneity_h_early_train': h_early[key][0],
            'heterogeneity_h_late_train': h_late[key][0],
            'shift_early_to_late_train': shift, 'shift_matched_day_type_hours': len(matched),
        }
    return result


def choose_lambda(profiles):
    values = [row['heterogeneity_h'] for row in profiles.values() if row['heterogeneity_h'] is not None]
    if len(values) < 3:
        raise ValueError('Too few train profiles with sufficient support to fit tertiles')
    low, high = stats.quantiles(values, n=3, method='inclusive')
    for row in profiles.values():
        score = row['heterogeneity_h']
        if score is None:
            label, strength = 'insufficient_support', 0.1
        elif score < low:
            label, strength = 'low', 1.0
        elif score > high:
            label, strength = 'high', 0.01
        else:
            label, strength = 'middle', 0.1
        row.update(heterogeneity_group=label, selected_lambda=strength)
    return low, high


def load_candidates(run_dirs, round_id, expected_hash, segment_keys, source_checkpoint):
    import torch

    records = {}
    shared_config = None
    shared_initial = None
    for run in run_dirs:
        summary = read_json(run / 'summary.json')
        if (summary['validation_sha256'] != expected_hash or not summary['global_branch_matches_fedavg']
                or summary['selected_round'] != round_id
                or Path(summary['reference_checkpoint']).resolve() != source_checkpoint.resolve()):
            raise ValueError(f'{run} must use the same benchmark, FedAvg reference and selected round')
        log = read_json(run / 'metrics.json')
        checkpoint = torch.load(run / log['ditto']['checkpoint'], weights_only=True, map_location='cpu')
        config = checkpoint['config']
        if (config != log['config'] or config != summary['config']
                or checkpoint['selected_round'] != round_id or set(checkpoint['states']) != segment_keys):
            raise ValueError(f'Checkpoint settings or segment keys do not match {run}')
        value = config['fl']['ditto']['lambda']
        comparable = json.loads(json.dumps(config))
        del comparable['fl']['ditto']['lambda']
        initial = log['initial_model_sha256']
        if shared_config is not None and (comparable != shared_config or initial != shared_initial):
            raise ValueError('Ditto candidates differ in settings other than lambda')
        if value in records:
            raise ValueError(f'Duplicate lambda {value}')
        shared_config, shared_initial = comparable, initial
        rows = log['ditto']['validation_history'][str(round_id)]
        records[value] = (checkpoint['states'], {row['segment_key']: row['mae_kmh'] for row in rows})
    if set(records) != {0.01, 0.1, 1.0}:
        raise ValueError('Expected Ditto candidates for lambda 0.01, 0.1 and 1')
    return shared_config, records


def evaluate_profiles(profiles, config, records, verification):
    import torch

    torch.set_num_threads(1)
    clients, manifest = prepared(config)
    ids = manifest['evaluation_client_ids']
    targets = [(clients[i]['segment_key'], ts, y) for i in ids
               for _, y, ts in clients[i]['partitions']['validation']]
    digest = hashlib.sha256(json.dumps(targets).encode()).hexdigest()
    if (manifest['sha256'] != verification['snapshot_sha256']
            or digest != verification['validation_sha256']
            or len(targets) != verification['common_validation_windows']):
        raise ValueError('Scoring windows differ from the original benchmark')

    selected = {key: records[row['selected_lambda']][0][key] for key, row in profiles.items()}
    common = records[0.1][1]
    keys = {clients[i]['segment_key'] for i in ids}
    if any(set(scores) != keys for _, scores in records.values()):
        raise ValueError('Candidate validation predictions cover different segments')
    model = make_model(config)
    rows = []
    for i in ids:
        key = clients[i]['segment_key']
        row = profiles[key]
        value = row['selected_lambda']
        model.load_state_dict(selected[key])
        mae = evaluate_model(model, client_loaders(config, i)['validation'], config)['mae_kmh']
        if not math.isclose(mae, records[value][1][key], abs_tol=1e-7):
            raise ValueError(f'Archived score does not match checkpoint for {key}')
        rows.append({
            'segment_key': key, 'heterogeneity_group': row['heterogeneity_group'],
            'selected_lambda': value, 'common_mae_kmh': common[key], 'profile_mae_kmh': mae,
            'improvement_kmh': common[key] - mae,
            'best_observed_mae_kmh': min(scores[key] for _, scores in records.values()),
        })
    return rows, selected


def summary_metrics(rows):
    deltas = [row['improvement_kmh'] for row in rows]
    count = max(1, math.ceil(len(rows) / 10))
    macro = {label: stats.mean(row[field] for row in rows)
             for label, field in [('common_macro_mae_kmh', 'common_mae_kmh'),
                                  ('profile_macro_mae_kmh', 'profile_mae_kmh'),
                                  ('oracle_macro_mae_kmh', 'best_observed_mae_kmh')]}
    return {
        **macro, 'improvement_kmh': stats.mean(deltas),
        'common_worst_decile_mae_kmh': stats.mean(sorted(
            (row['common_mae_kmh'] for row in rows), reverse=True)[:count]),
        'profile_worst_decile_mae_kmh': stats.mean(sorted(
            (row['profile_mae_kmh'] for row in rows), reverse=True)[:count]),
        'segments_improved': sum(d > 0 for d in deltas),
        'segments_tied': sum(d == 0 for d in deltas),
        'segments_worsened': sum(d < 0 for d in deltas),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fedavg-dir', type=Path, required=True)
    parser.add_argument('--audit-dir', type=Path, required=True)
    parser.add_argument('--grid-dir', type=Path, required=True)
    parser.add_argument('--ditto-runs', type=Path, nargs=3, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    if args.output_dir.exists():
        parser.error('--output-dir must be a new directory')

    source = read_json(args.fedavg_dir / 'data_manifest.json')
    audit = read_json(args.audit_dir / 'manifest.json')
    slots_path = args.audit_dir / 'segment_slots.csv'
    slot_hash = hashlib.sha256(slots_path.read_bytes()).hexdigest()
    if source['sha256'] != audit['source_sha256']['tomtom.csv'] or slot_hash != audit['artifact_sha256']['segment_slots.csv']:
        raise ValueError('The deduplicated slot file does not match the audited benchmark snapshot')
    start = datetime.fromisoformat(source['target_range_utc'][0])
    stop = datetime.fromisoformat(source['cutoffs_utc'][0])
    clients = {row['segment_key']: row for row in source['clients']}
    rows = train_slots(slots_path, clients, start, stop)
    profiles = describe_segments(rows, start, stop, source['sample_minutes'], clients)
    low, high = choose_lambda(profiles)
    policy = {
        'train_range_utc': [start.isoformat(), stop.isoformat()], 'snapshot_sha256': source['sha256'],
        'segment_slots_sha256': slot_hash, 'min_distinct_days_per_hour': MIN_DAYS,
        'min_other_segments_per_hour': MIN_PEERS, 'min_peer_hours': MIN_HOURS,
        'heterogeneity_train_tertiles': [low, high],
        'lambda_by_group': {'low': 1.0, 'middle': 0.1, 'high': 0.01, 'insufficient_support': 0.1},
        'lambda_by_segment': {key: row['selected_lambda'] for key, row in profiles.items()},
    }
    output = args.output_dir
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / 'train_profiles.json', list(profiles.values()))
    write_json(output / 'lambda_policy.json', policy)

    verification = read_json(args.fedavg_dir.parent / 'verification.json')
    grid = read_json(args.grid_dir / 'summary.json')
    round_id = grid['fixed_round_validation_oracle']['round']
    if grid['selected_common_lambda'] != .1 or grid['validation_sha256'] != verification['validation_sha256']:
        raise ValueError('Expected the archived lambda 0.1 baseline on the same validation set')
    config, candidates = load_candidates(args.ditto_runs, round_id, verification['validation_sha256'],
                                         set(clients), args.fedavg_dir / 'model.pt')
    scores, selected = evaluate_profiles(profiles, config, candidates, verification)
    paired_halves = [(row['heterogeneity_h_early_train'], row['heterogeneity_h_late_train'])
                     for row in profiles.values() if row['heterogeneity_h_early_train'] is not None
                     and row['heterogeneity_h_late_train'] is not None]
    stability = None
    if len(paired_halves) >= 2:
        x, y = zip(*paired_halves)
        if len(set(x)) > 1 and len(set(y)) > 1:
            stability = stats.correlation(x, y, method='ranked')
    summary = {
        'seed': config['seed'], 'evaluation_split': 'validation', 'ditto_round': round_id,
        'train_segments_by_group': dict(Counter(row['heterogeneity_group'] for row in profiles.values())),
        'validation_segments_by_group': dict(Counter(row['heterogeneity_group'] for row in scores)),
        'validation_windows': verification['common_validation_windows'],
        'validation_sha256': verification['validation_sha256'],
        'segments_with_h_in_both_train_halves': len(paired_halves), 'h_rank_correlation_train_halves': stability,
        'references': grid['reference'], **summary_metrics(scores),
    }
    import torch

    torch.save({'config': config, 'round': round_id, 'lambda_by_segment': policy['lambda_by_segment'],
                'states': selected}, output / 'personal_models.pt')
    write_json(output / 'per_segment.json', scores)
    write_json(output / 'summary.json', summary)
    print(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
