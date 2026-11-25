"""Compare additional methods with the archived multi-horizon validation cohort."""
import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data.constants import SPEED_SCALE
from src.data.traffic import prepared


def read_json(path):
    return json.loads(path.read_text())


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')


def verified_targets(source):
    config = read_json(source / 'config.json')
    reference = read_json(source / 'verification.json')
    clients, manifest = prepared(config)
    validation = [(clients[i]['segment_key'], slots, labels)
                  for i in manifest['evaluation_client_ids']
                  for _, labels, slots in clients[i]['partitions']['validation']]
    validation_hash = hashlib.sha256(json.dumps(validation).encode()).hexdigest()
    if validation_hash != reference['validation_sha256'] or len(validation) != reference['common_validation_windows']:
        raise ValueError('The current validation set differs from the archived comparison')
    interval = config['dataset']['sample_minutes']
    horizons = [steps * interval for steps in config['dataset']['horizons']]
    expected = {
        (key, horizon, datetime.fromtimestamp(slot * interval * 60, timezone.utc).isoformat()):
        label * SPEED_SCALE
        for key, slots, labels in validation
        for horizon, slot, label in zip(horizons, slots, labels, strict=True)
    }
    if len(expected) != len(validation) * len(horizons):
        raise ValueError('Duplicate validation targets')
    return reference, horizons, expected


def worker_scores(directory, expected, source_manifest):
    if read_json(directory / 'data_manifest.json') != source_manifest:
        raise ValueError(f'{directory.name} used a different data manifest')
    scores = defaultdict(list)
    seen = set()
    with (directory / 'predictions.csv').open(newline='') as handle:
        for row in csv.DictReader(handle):
            key = (row['segment_key'], int(row['horizon_minutes']), row['target_at'])
            actual = float(row['actual_kmh'])
            if key in seen or key not in expected or not math.isclose(actual, expected[key], abs_tol=1e-5):
                raise ValueError(f'{directory.name} has a mismatched validation row: {key}')
            seen.add(key)
            scores[key[:2]].append(abs(actual - float(row['predicted_kmh'])))
    if len(seen) != len(expected):
        raise ValueError(f'{directory.name} is missing validation predictions')
    return {key: mean(values) for key, values in scores.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--horizon-dir', type=Path, required=True)
    parser.add_argument('--methods-dir', type=Path, required=True)
    args = parser.parse_args()

    source = args.horizon_dir
    destination = args.methods_dir
    reference, horizons, expected = verified_targets(source)
    source_manifest = read_json(source / 'fedavg/data_manifest.json')
    rows = read_json(source / 'per_segment.json')
    methods = {
        name: {(node['segment_key'], row['minutes']): row[f'{name}_mae_kmh']
               for node in rows for row in node['horizons']}
        for name in ('persistence', 'fedavg', 'fine_tune')
    }
    for name in ('local', 'centralized', 'fedprox'):
        methods[name] = worker_scores(destination / name, expected, source_manifest)

    ditto = read_json(destination / 'ditto/summary.json')
    if ditto['validation_sha256'] != reference['validation_sha256'] or not ditto['global_branch_matches_fedavg']:
        raise ValueError('Ditto does not match the archived validation or global training')
    ditto_rounds = read_json(destination / 'ditto/metrics.json')['ditto']['validation_history']
    methods['ditto'] = {
        (node['segment_key'], horizon): node[f'mae_{horizon}m_kmh']
        for node in ditto_rounds[str(ditto['selected_round'])] for horizon in horizons
    }

    expected_segment_horizons = {key[:2] for key in expected}
    persistence = methods['persistence']
    table = {}
    for method, scores in methods.items():
        if set(scores) != expected_segment_horizons or not all(math.isfinite(value) for value in scores.values()):
            raise ValueError(f'Missing or non-finite segment scores for {method}')
        table[method] = {}
        for horizon in horizons:
            keys = [key for key in scores if key[1] == horizon]
            table[method][horizon] = {
                'macro_mae_kmh': mean(scores[key] for key in keys),
                'segments_beating_persistence': sum(scores[key] < persistence[key] for key in keys),
            }
    write_json(destination / 'summary.json', {
        'split': 'validation', 'seed': ditto['seed'], 'horizons_minutes': horizons,
        'validation_segments': reference['common_clients'],
        'validation_windows': reference['common_validation_windows'],
        'validation_sha256': reference['validation_sha256'],
        'results': table,
    })
    write_json(destination / 'per_segment.json', [
        {'segment_key': key[0], 'horizon_minutes': key[1],
         **{f'{name}_mae_kmh': scores[key] for name, scores in methods.items()}}
        for key in sorted(expected_segment_horizons)
    ])
    print(json.dumps(table, indent=2))


if __name__ == '__main__':
    main()
