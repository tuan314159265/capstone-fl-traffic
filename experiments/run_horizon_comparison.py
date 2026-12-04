"""Compare persistence, FedAvg and its local fine-tune on common forecast origins."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from statistics import mean
import subprocess
import sys

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data.constants import SPEED_SCALE
from src.data.traffic import client_loaders, collect_windows, four_partitions, prepared
from src.models.forecast import make_model


METHODS = ('persistence', 'fedavg', 'fine_tune')


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')


def prepare_run(source, output, minutes):
    prior = json.loads((source / 'data_manifest.json').read_text())
    config = json.loads((source / 'metrics.json').read_text())['config']
    dataset = config['dataset']
    interval = dataset['sample_minutes']
    if any(value <= 0 or value % interval for value in minutes):
        raise ValueError(f'Horizons must be positive multiples of {interval} minutes')
    horizons = tuple(value // interval for value in minutes)
    dataset['horizons'] = list(horizons)
    config['experiment'] = 'forecast_horizon_comparison'

    original_cohort = Path(dataset['cohort_path']).read_bytes()
    if hashlib.sha256(original_cohort).hexdigest() != prior['cohort_sha256']:
        raise ValueError('Source cohort changed since the 15-minute run')
    content, _, _, _, windows = collect_windows(
        dataset['path'], dataset['hist_len'], horizons, interval, dataset.get('active_query_points'))
    snapshot_hash = hashlib.sha256(content).hexdigest()
    if snapshot_hash != prior['sha256']:
        raise ValueError('Snapshot changed since the 15-minute run')

    common = set(prior['evaluation_client_ids'])
    exclusions = []
    cohort = output / 'cohort.csv'
    with cohort.open('w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['segment_key', 'train_a', 'train_b', 'evaluate_common',
                         'train_windows', 'validation_windows'])
        for client in prior['clients']:
            key = client['segment_key']
            splits, _ = four_partitions(windows[key], *dataset['target_slots'])
            train_count = len(splits['train'])
            validation_count = len(splits['validation'])
            train = train_count >= 3
            evaluate = client['client_id'] in common and train and validation_count > 0
            if not train or (client['client_id'] in common and not evaluate):
                exclusions.append({'segment_key': key, 'train_windows': train_count,
                                   'validation_windows': validation_count,
                                   'previously_evaluated': client['client_id'] in common,
                                   'reason': 'fewer_than_three_train_windows' if not train
                                   else 'empty_validation'})
            writer.writerow([key, 0, int(train), int(evaluate), train_count, validation_count])

    dataset['cohort_path'] = str(cohort)
    dataset['cohort_branch'] = 'b'
    write_json(output / 'config.json', config)
    return config, exclusions


def score(config, output, fine_tune_epochs):
    clients, manifest = prepared(config)
    initial = torch.load(output / 'fedavg/model.pt', map_location='cpu', weights_only=True)
    personal = torch.load(output / f'fine_tune/model_epoch_{fine_tune_epochs}.pt',
                          map_location='cpu', weights_only=True)
    torch.set_num_threads(1)
    global_model = make_model(config).eval()
    global_model.load_state_dict(initial['state_dict'])
    local_model = make_model(config).eval()

    minutes = [h * config['dataset']['sample_minutes'] for h in manifest['horizons']]
    per_segment = []
    bucket_counts = torch.zeros((4, len(minutes)), dtype=torch.int64)
    bucket_errors = torch.zeros((4, len(METHODS), len(minutes)), dtype=torch.float64)
    with torch.inference_mode():
        for client_id in manifest['evaluation_client_ids']:
            segment_key = clients[client_id]['segment_key']
            local_model.load_state_dict(personal['states'][segment_key])
            validation = client_loaders(config, client_id)['validation']
            errors = torch.zeros((len(METHODS), len(minutes)), dtype=torch.float64)
            for x, y in validation:
                last_speed = x[:, -1, 0:1]
                absolute = torch.stack([(prediction - y).abs() * SPEED_SCALE for prediction in
                                        (last_speed, global_model(x), local_model(x))], dim=1)
                errors += absolute.sum(dim=0, dtype=torch.float64)
                delta = absolute[:, 0, :]
                unchanged = delta == 0
                within_two = delta <= 2.00001
                within_five = delta <= 5.00001
                masks = [unchanged, ~unchanged & within_two, ~within_two & within_five, ~within_five]
                for i, mask in enumerate(masks):
                    bucket_counts[i] += mask.sum(dim=0)
                    bucket_errors[i] += (absolute * mask[:, None, :]).sum(dim=0, dtype=torch.float64)
            count = len(validation.dataset)
            per_segment.append({
                'segment_key': segment_key, 'validation_windows': count,
                'horizons': [{ 'minutes': horizon, **{ f'{name}_mae_kmh': errors[j, i].item() / count
                                                       for j, name in enumerate(METHODS)}}
                             for i, horizon in enumerate(minutes)],
            })

    total = sum(row['validation_windows'] for row in per_segment)
    if any(count != total for count in bucket_counts.sum(dim=0).tolist()):
        raise RuntimeError('Change groups do not cover the full validation set at every horizon')
    per_horizon = []
    for i, horizon in enumerate(minutes):
        scores = [node['horizons'][i] for node in per_segment]
        buckets = []
        for j, label in enumerate(('unchanged', '0_to_2', '2_to_5', 'above_5')):
            count = bucket_counts[j, i].item()
            buckets.append({'change_kmh': label, 'windows': count, 'share': count / total,
                            **{f'{name}_mae_kmh': bucket_errors[j, k, i].item() / count if count else None
                               for k, name in enumerate(METHODS)}})
        per_horizon.append({
            'minutes': horizon,
            **{f'{name}_macro_mae_kmh': mean(row[f'{name}_mae_kmh'] for row in scores)
               for name in METHODS},
            'fine_tune_segments_beating_persistence': sum(
                row['fine_tune_mae_kmh'] < row['persistence_mae_kmh'] for row in scores),
            'change_groups': buckets,
        })
    return per_segment, per_horizon


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-fedavg-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--minutes', type=int, nargs='+', default=[15, 30, 45, 60])
    parser.add_argument('--fine-tune-epochs', type=int, default=10)
    args = parser.parse_args()
    if args.fine_tune_epochs < 1:
        parser.error('--fine-tune-epochs must be positive')
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=False)
    config, exclusions = prepare_run(args.source_fedavg_dir, output, sorted(set(args.minutes)))
    clients, manifest = prepared(config)
    ids = manifest['evaluation_client_ids']
    targets = [(clients[i]['segment_key'], ts, labels) for i in ids
               for _, labels, ts in clients[i]['partitions']['validation']]
    verification = {
        'snapshot_sha256': manifest['sha256'],
        'common_clients': len(ids), 'common_validation_windows': len(targets),
        'validation_sha256': hashlib.sha256(json.dumps(targets).encode()).hexdigest(),
        'excluded_source_clients': exclusions,
        'train_clients': len(clients),
        'train_windows': sum(len(c['partitions']['train']) for c in clients),
    }
    write_json(output / 'verification.json', verification)
    print(json.dumps(verification), flush=True)
    subprocess.run([sys.executable, str(ROOT / 'experiments/run_experiment.py'),
                    '--config', str(output / 'config.json'), '--output-dir', str(output / 'fedavg')],
                   cwd=ROOT, check=True)
    subprocess.run([sys.executable, str(ROOT / 'experiments/run_local_finetune.py'),
                    '--fedavg-dir', str(output / 'fedavg'), '--epochs', str(args.fine_tune_epochs),
                    '--output-dir', str(output / 'fine_tune')], cwd=ROOT, check=True)
    per_segment, per_horizon = score(config, output, args.fine_tune_epochs)
    write_json(output / 'per_segment.json', per_segment)
    write_json(output / 'summary.json', {'seed': config['seed'], 'split': 'validation',
                                        'fine_tune_epochs': args.fine_tune_epochs,
                                        **verification, 'horizons': per_horizon})


if __name__ == '__main__':
    main()
