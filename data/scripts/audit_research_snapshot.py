"""Verify a frozen snapshot and audit two chronological study periods."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
from statistics import mean

from src.data.constants import SPEED_SCALE
from src.data.traffic import below_minimum_splits, collect_windows, four_partitions

LOCAL = timezone(timedelta(hours=7))
INTERVAL = 900


def timestamp(slot, zone=timezone.utc):
    return datetime.fromtimestamp(slot * INTERVAL, zone)


def write_csv(path, fields, rows):
    with path.open('w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(fields)
        writer.writerows(rows)


def run(folder, output):
    hashes = json.loads((folder / 'sha256.json').read_text())
    required = {'snapshot.csv', 'tomtom.csv', 'segments.csv', 'weather.csv',
                'weather_mapping.csv', 'weather_cells.csv'}
    if set(hashes) != required:
        raise ValueError('Unexpected snapshot manifest')
    for name, digest in hashes.items():
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f'Checksum mismatch: {name}')
    with (folder / 'snapshot.csv').open() as handle:
        exported = datetime.fromisoformat(next(csv.DictReader(handle))['exported_at_utc'])
    _, raw, rejected, segments, candidates = collect_windows(
        folder / 'tomtom.csv', 8, (1,), 15, as_of=exported.timestamp())
    if not segments:
        raise ValueError('No valid segment slots in snapshot')
    output.mkdir(parents=True)
    aliases = Counter((row['query_point_id'], row['segment_key']) for row in raw)
    write_csv(output / 'point_segment_mapping.csv',
              ('query_point_id', 'segment_key', 'raw_rows'),
              ((*pair, count) for pair, count in sorted(aliases.items())))
    write_csv(output / 'segment_slots.csv',
              ('segment_key', 'slot_utc', 'observation_id', 'query_point_id', 'collected_at',
               'current_speed_kmh', 'free_flow_speed_kmh', 'confidence'),
              ((key, timestamp(slot).isoformat(), *(row[field] for field in
                 ('observation_id', 'query_point_id', 'collected_at', 'current_speed_kmh',
                  'free_flow_speed_kmh', 'confidence')))
               for key, slots in sorted(segments.items())
               for slot, (_, _, row) in sorted(slots.items())))
    with (folder / 'segments.csv').open() as handle:
        geometries = [(row['segment_key'], hashlib.sha256(row['geometry'].encode()).hexdigest())
                      for row in csv.DictReader(handle)]
    geometry_counts = Counter(digest for _, digest in geometries)
    write_csv(output / 'segment_geometry_hashes.csv',
              ('segment_key', 'geometry_sha256', 'keys_with_same_geometry'),
              ((key, digest, geometry_counts[digest]) for key, digest in geometries))
    start = min(min(slots) for slots in segments.values())
    end = max(max(slots) for slots in segments.values()) + 1
    november = int(datetime(2026, 11, 6, tzinfo=LOCAL).timestamp() // INTERVAL)
    with (folder / 'weather.csv').open() as handle:
        weather_rows = list(csv.DictReader(handle))
    weather_times = [datetime.fromisoformat(row['collected_at']) for row in weather_rows]
    if any(stamp > exported for stamp in weather_times):
        raise ValueError('Weather collection timestamp is after snapshot')
    manifest = {'weather_rows': len(weather_rows),
                'weather_last_collected_at_utc': max(weather_times).isoformat() if weather_times else None,
                'source_sha256': hashes, 'exported_at_utc': exported.isoformat(),
                'raw_rows': len(raw), 'rejected': dict(rejected),
                'valid_segment_slots': sum(map(len, segments.values())),
                'candidate_windows': sum(map(len, candidates.values())),
                'history': 8, 'horizon_minutes': 15, 'periods': {}}
    daily, counts, scores = [], [], []
    for period, first in [('full', start), ('from_06_nov', max(start, november))]:
        expected = Counter(timestamp(slot, LOCAL).date() for slot in range(first, end))
        totals, validation_errors = Counter(), []
        for key, windows in candidates.items():
            partitions, cutoffs = four_partitions(windows, first, end)
            sizes = {name: len(items) for name, items in partitions.items()}
            missing = below_minimum_splits(sizes)
            eligible = not missing
            totals['eligible_clients'] += eligible
            valid = Counter(timestamp(slot, LOCAL).date() for slot in segments[key]
                            if first <= slot < end)
            by_day = Counter(timestamp(targets[0], LOCAL).date()
                             for items in partitions.values() for _, _, targets in items)
            for day, slots in sorted(expected.items()):
                daily.append((period, key, day, slots, valid[day], valid[day] / slots, by_day[day]))
            for name, items in partitions.items():
                totals[name] += len(items)
                if eligible:
                    totals[f'eligible_{name}'] += len(items)
                counts.append((period, key, name, len(items), eligible, ','.join(missing)))
                if eligible and name == 'validation':
                    mae = mean(abs(x[-1][0] - y[0]) * SPEED_SCALE for x, y, _ in items)
                    validation_errors.append(mae)
                    scores.append((period, key, len(items), mae))
        manifest['periods'][period] = {
            'target_slots': [first, end],
            'target_range_utc': [timestamp(first).isoformat(), timestamp(end).isoformat()],
            'cutoffs_utc': [timestamp(slot).isoformat() for slot in cutoffs],
            **totals,
            'legacy_runner_client_limit': 30,
            'fits_legacy_runner_client_limit': 2 <= totals['eligible_clients'] <= 30,
            'persistence_validation_macro_mae_kmh': mean(validation_errors) if validation_errors else None,
        }
    write_csv(output / 'coverage_daily.csv',
              ('period', 'segment_key', 'date_vn', 'expected_slots', 'valid_slots', 'coverage', 'windows'), daily)
    write_csv(output / 'coverage_split.csv',
              ('period', 'segment_key', 'split', 'windows', 'eligible', 'below_minimum_splits'), counts)
    write_csv(output / 'persistence_validation.csv',
              ('period', 'segment_key', 'windows', 'mae_kmh'), scores)
    manifest['artifact_sha256'] = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(output.glob('*.csv'))
    }
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest['periods'], indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    run(args.snapshot, args.output)
