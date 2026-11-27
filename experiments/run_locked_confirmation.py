"""Run locked multi-seed confirmation and optional one-time holdout evaluation.

Safety protocol:
- Model/checkpoint selection uses ONLY `validation` (lowest macro MAE, earliest tie-break).
- `test_local_aux` and `test_final` are never scored unless `--unlock-holdout` is explicitly passed.
"""

import argparse
from copy import deepcopy
import csv
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import random
import statistics as stats
import subprocess
import sys
import time

import numpy as np
import torch
from torch.utils.data import ConcatDataset, DataLoader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.data.constants import SPEED_SCALE
from src.data.traffic import client_loaders, prepared
from src.fl.server import run_fedavg
from src.metrics.evaluation import aggregate_nodes
from src.metrics.heterogeneity import choose_lambda_by_h, describe_segments, train_slots
from src.models.forecast import evaluate_model, make_model, train_local


ALL_METHODS = (
    'persistence',
    'local_gru',
    'centralized_gru',
    'fedavg_b',
    'fedavg_q',
    'fedprox_mu0001',
    'scaffold_sgd005',
    'fedavg_b_finetune_5ep',
    'fedavg_b_finetune_10ep',
    'ditto_A_common',
    'ditto_B_h',
    'ditto_B_w1',
    'ditto_C_q',
    'ditto_D_h_q',
    'ditto_D_w1_q',
)


def read_json(path):
    return json.loads(path.read_text())


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n')


def git_head():
    try:
        return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    except Exception:
        return None


def set_seed(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.set_num_threads(1)
    if torch.get_num_interop_threads() != 1:
        torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)


def build_policies(manifest, audit_dir):
    audit = read_json(audit_dir / 'manifest.json')
    slots_path = audit_dir / 'segment_slots.csv'
    slot_hash = hashlib.sha256(slots_path.read_bytes()).hexdigest()
    if (manifest['sha256'] != audit['source_sha256']['tomtom.csv']
            or slot_hash != audit['artifact_sha256']['segment_slots.csv']):
        raise ValueError('Audit segment_slots.csv does not match benchmark snapshot')

    start = datetime.fromisoformat(manifest['target_range_utc'][0])
    stop = datetime.fromisoformat(manifest['cutoffs_utc'][0])
    clients_by_key = {row['segment_key']: row for row in manifest['clients']}
    id_by_key = {row['segment_key']: row['client_id'] for row in manifest['clients']}
    grouped = train_slots(slots_path, clients_by_key, start, stop)
    profiles = describe_segments(grouped, start, stop, manifest['sample_minutes'], clients_by_key)
    h_tertiles = choose_lambda_by_h(profiles)

    w1_vals = [row['speed_w1_vs_pooled_kmh'] for row in profiles.values()
               if row.get('speed_w1_vs_pooled_kmh') is not None]
    w1_low, w1_high = stats.quantiles(w1_vals, n=3, method='inclusive')
    w1_lambda_by_key = {}
    for key, row in profiles.items():
        v = row.get('speed_w1_vs_pooled_kmh')
        w1_lambda_by_key[key] = 0.1 if v is None else (1.0 if v < w1_low else (0.01 if v > w1_high else 0.1))

    return {
        'segment_slots_sha256': slot_hash,
        'h_tertiles': list(h_tertiles),
        'w1_tertiles_kmh': [w1_low, w1_high],
        'lambda_h_by_id': {str(id_by_key[k]): row['selected_lambda'] for k, row in profiles.items()},
        'lambda_w1_by_id': {str(id_by_key[k]): w1_lambda_by_key[k] for k in profiles},
        'quality_q_by_id': {str(id_by_key[k]): float(row['coverage_q']) for k, row in profiles.items()},
    }


def score_states(config, clients, eval_ids, states_by_key, splits):
    """Score either persistence (states_by_key is None) or per-segment/shared state_dict."""
    results = {}
    model = None if states_by_key is None else make_model(config)
    for split in splits:
        nodes = []
        for cid in eval_ids:
            client = clients[cid]
            key = client['segment_key']
            loader = client_loaders(config, cid)[split]
            if len(loader.dataset) == 0:
                raise ValueError(f'Empty {split} split for evaluation client {key}')
            if model is None:
                errors, squared = [], []
                for x, y in loader:
                    delta = (x[:, -1, 0:1].repeat(1, len(config['dataset']['horizons'])) - y) * SPEED_SCALE
                    errors.extend(delta.abs().mean(dim=1).tolist())
                    squared.extend(delta.square().mean(dim=1).tolist())
                mae = float(np.mean(errors))
                rmse = math.sqrt(float(np.mean(squared)))
                samples = len(errors)
            else:
                state = states_by_key[key] if isinstance(states_by_key, dict) and key in states_by_key else states_by_key
                model.load_state_dict(state)
                model.eval()
                errors, squared = [], []
                with torch.no_grad():
                    for x, y in loader:
                        delta = (model(x) - y) * SPEED_SCALE
                        errors.extend(delta.abs().mean(dim=1).tolist())
                        squared.extend(delta.square().mean(dim=1).tolist())
                mae = float(np.mean(errors))
                rmse = math.sqrt(float(np.mean(squared)))
                samples = len(errors)
            nodes.append({
                'client_id': cid,
                'segment_key': key,
                'samples': samples,
                'train_samples': len(client['partitions']['train']),
                'mae_kmh': mae,
                'rmse_kmh': rmse,
            })
        results[split] = {
            **aggregate_nodes(nodes),
            'per_segment_mae_kmh': {n['segment_key']: n['mae_kmh'] for n in nodes},
        }
    return results


def run_seed(base_config, policies, seed, rounds, methods, splits, seed_dir):
    cfg_base = deepcopy(base_config)
    cfg_base['seed'] = seed
    cfg_base['fl']['num_rounds'] = rounds
    clients, manifest = prepared(cfg_base)
    count = len(clients)
    cfg_base['fl']['num_clients'] = count
    eval_ids = manifest['evaluation_client_ids']
    id_to_key = {i: clients[i]['segment_key'] for i in range(count)}

    set_seed(seed)
    initial_state = {k: v.detach().clone() for k, v in make_model(cfg_base).state_dict().items()}
    method_outputs = {}
    need = set(methods)

    def record(name, states_by_key, meta):
        scored = score_states(cfg_base, clients, eval_ids, states_by_key, splits)
        method_outputs[name] = {'meta': meta, 'splits': scored}
        write_json(seed_dir / f'{name}.json', method_outputs[name])

    if 'persistence' in need:
        record('persistence', None, {'selected_round': None, 'logical_model_bytes': 0, 'train_window_presentations': 0, 'elapsed_seconds': 0.0})

    if 'local_gru' in need:
        t0 = time.monotonic()
        set_seed(seed)
        models = {cid: make_model(cfg_base) for cid in eval_ids}
        for m in models.values():
            m.load_state_dict(initial_state)
        best = {cid: float('inf') for cid in eval_ids}
        best_states = {}
        selected = {}
        epochs = cfg_base['fl']['local_epochs']
        for round_id in range(1, rounds + 1):
            for cid, model in models.items():
                torch.manual_seed(seed + cid * 100 + round_id)
                train_local(model, client_loaders(cfg_base, cid, round_id)['train'], epochs, cfg_base['train']['lr'])
                mae = evaluate_model(model, client_loaders(cfg_base, cid)['validation'], cfg_base)['mae_kmh']
                if mae < best[cid]:
                    best[cid] = mae
                    best_states[id_to_key[cid]] = deepcopy(model.state_dict())
                    selected[id_to_key[cid]] = round_id
        torch.save({'states': best_states, 'selected_rounds': selected}, seed_dir / 'local_gru.pt')
        record('local_gru', best_states, {
            'selected_round': selected,
            'logical_model_bytes': 0,
            'train_window_presentations': sum(len(clients[cid]['partitions']['train']) for cid in eval_ids) * rounds * epochs,
            'elapsed_seconds': time.monotonic() - t0,
        })

    if 'centralized_gru' in need:
        t0 = time.monotonic()
        set_seed(seed)
        model = make_model(cfg_base)
        model.load_state_dict(initial_state)
        best_mae = float('inf')
        best_state = None
        sel_round = None
        epochs = cfg_base['fl']['local_epochs']
        for round_id in range(1, rounds + 1):
            datasets = [client_loaders(cfg_base, i, round_id)['train'].dataset for i in range(count)]
            pooled = DataLoader(
                ConcatDataset(datasets), batch_size=cfg_base['train']['batch_size'], shuffle=True,
                generator=torch.Generator().manual_seed(seed + round_id), num_workers=0,
            )
            torch.manual_seed(seed + round_id)
            train_local(model, pooled, epochs, cfg_base['train']['lr'])
            mae = float(np.mean([evaluate_model(model, client_loaders(cfg_base, cid)['validation'], cfg_base)['mae_kmh'] for cid in eval_ids]))
            if mae < best_mae:
                best_mae = mae
                best_state = deepcopy(model.state_dict())
                sel_round = round_id
        torch.save({'state_dict': best_state, 'selected_round': sel_round}, seed_dir / 'centralized_gru.pt')
        record('centralized_gru', best_state, {
            'selected_round': sel_round,
            'logical_model_bytes': 0,
            'train_window_presentations': sum(len(clients[i]['partitions']['train']) for i in range(count)) * rounds * epochs,
            'elapsed_seconds': time.monotonic() - t0,
        })

    # Helper to run Flower FL + optional Ditto
    def run_fl(tag, strategy='fedavg', aggregation='fedavg', *, lr=None, proximal_mu=None,
               scaffold_option=None, ditto_lambda_by_id=None, with_ditto=False):
        cfg = deepcopy(cfg_base)
        cfg['experiment'] = f'locked_{tag}_seed{seed}'
        cfg['fl']['strategy'] = strategy
        cfg['fl']['aggregation'] = aggregation
        if lr is not None:
            cfg['train']['lr'] = lr
        if proximal_mu is not None:
            cfg['fl']['proximal_mu'] = proximal_mu
        if scaffold_option is not None:
            cfg['fl']['scaffold_option'] = scaffold_option
        if aggregation == 'quality_weighted':
            cfg['fl']['quality_weights_by_client_id'] = policies['quality_q_by_id']
        if with_ditto:
            ditto_cfg = {'lambda': 0.1, 'local_epochs': 1, 'lr': cfg['train']['lr']}
            if ditto_lambda_by_id is not None:
                ditto_cfg['lambda_by_client_id'] = ditto_lambda_by_id
            cfg['fl']['ditto'] = ditto_cfg
        run_dir = seed_dir / tag
        report = run_fedavg(cfg, run_dir)
        write_json(run_dir / 'metrics.json', report)
        global_ckpt = torch.load(run_dir / 'model.pt', map_location='cpu', weights_only=True)
        personal_ckpt = (torch.load(run_dir / 'personal_models.pt', map_location='cpu', weights_only=True)
                         if with_ditto else None)
        return report, global_ckpt, personal_ckpt

    # Shared FedAvg B + Ditto A run (reuses exact global checkpoint for fedavg_b & finetune!)
    fedavg_b_ckpt = None
    fedavg_b_report = None
    if need & {'fedavg_b', 'ditto_A_common', 'fedavg_b_finetune_5ep', 'fedavg_b_finetune_10ep'}:
        with_ditto = 'ditto_A_common' in need
        fedavg_b_report, fedavg_b_ckpt, ditto_a_ckpt = run_fl('fedavg_b_and_ditto_A', with_ditto=with_ditto)
        if 'fedavg_b' in need:
            record('fedavg_b', fedavg_b_ckpt['state_dict'], {
                'selected_round': fedavg_b_report['selected_round'],
                'logical_model_bytes': fedavg_b_report['logical_model_bytes'],
                'train_window_presentations': fedavg_b_report['train_window_presentations'],
                'elapsed_seconds': fedavg_b_report['elapsed_seconds'],
            })
        if 'ditto_A_common' in need:
            record('ditto_A_common', ditto_a_ckpt['states'], {
                'selected_round': fedavg_b_report['ditto']['selected_round'],
                'logical_model_bytes': fedavg_b_report['logical_model_bytes'],
                'train_window_presentations': fedavg_b_report['train_window_presentations'] + fedavg_b_report['ditto']['train_window_presentations'],
                'elapsed_seconds': fedavg_b_report['elapsed_seconds'],
            })

    if need & {'fedavg_b_finetune_5ep', 'fedavg_b_finetune_10ep'}:
        t0 = time.monotonic()
        set_seed(seed)
        ft_epochs = sorted({5 if 'fedavg_b_finetune_5ep' in need else 10,
                            10 if 'fedavg_b_finetune_10ep' in need else 5})
        ft_states = {ep: {} for ep in ft_epochs}
        for cid in eval_ids:
            key = id_to_key[cid]
            loaders = client_loaders(cfg_base, cid, round_id=fedavg_b_ckpt['selected_round'] + 1)
            model = make_model(cfg_base)
            model.load_state_dict(fedavg_b_ckpt['state_dict'])
            opt = torch.optim.Adam(model.parameters(), lr=cfg_base['train']['lr'])
            prev = 0
            for ep in ft_epochs:
                train_local(model, loaders['train'], ep - prev, cfg_base['train']['lr'], optimizer=opt)
                ft_states[ep][key] = deepcopy(model.state_dict())
                prev = ep
        elapsed_ft = time.monotonic() - t0
        eval_train_windows = sum(len(clients[cid]['partitions']['train']) for cid in eval_ids)
        for ep in ft_epochs:
            tag = f'fedavg_b_finetune_{ep}ep'
            if tag in need:
                torch.save({'states': ft_states[ep], 'epochs': ep, 'base_round': fedavg_b_ckpt['selected_round']},
                           seed_dir / f'{tag}.pt')
                record(tag, ft_states[ep], {
                    'selected_round': fedavg_b_ckpt['selected_round'],
                    'fine_tune_epochs': ep,
                    'logical_model_bytes': fedavg_b_report['logical_model_bytes'],
                    'train_window_presentations': fedavg_b_report['train_window_presentations'] + ep * eval_train_windows,
                    'elapsed_seconds': fedavg_b_report['elapsed_seconds'] + elapsed_ft,
                })

    if need & {'fedavg_q', 'ditto_C_q'}:
        with_ditto = 'ditto_C_q' in need
        rep_q, ckpt_q, ditto_c_ckpt = run_fl('fedavg_q_and_ditto_C', aggregation='quality_weighted', with_ditto=with_ditto)
        if 'fedavg_q' in need:
            record('fedavg_q', ckpt_q['state_dict'], {
                'selected_round': rep_q['selected_round'],
                'logical_model_bytes': rep_q['logical_model_bytes'],
                'train_window_presentations': rep_q['train_window_presentations'],
                'elapsed_seconds': rep_q['elapsed_seconds'],
            })
        if 'ditto_C_q' in need:
            record('ditto_C_q', ditto_c_ckpt['states'], {
                'selected_round': rep_q['ditto']['selected_round'],
                'logical_model_bytes': rep_q['logical_model_bytes'],
                'train_window_presentations': rep_q['train_window_presentations'] + rep_q['ditto']['train_window_presentations'],
                'elapsed_seconds': rep_q['elapsed_seconds'],
            })

    if 'fedprox_mu0001' in need:
        rep, ckpt, _ = run_fl('fedprox_mu0001', strategy='fedprox', proximal_mu=0.001)
        record('fedprox_mu0001', ckpt['state_dict'], {
            'selected_round': rep['selected_round'],
            'logical_model_bytes': rep['logical_model_bytes'],
            'train_window_presentations': rep['train_window_presentations'],
            'elapsed_seconds': rep['elapsed_seconds'],
        })

    if 'scaffold_sgd005' in need:
        rep, ckpt, _ = run_fl('scaffold_sgd005', strategy='scaffold', lr=0.05, scaffold_option='option2')
        record('scaffold_sgd005', ckpt['state_dict'], {
            'selected_round': rep['selected_round'],
            'logical_model_bytes': rep['logical_model_bytes'],
            'train_window_presentations': rep['train_window_presentations'],
            'elapsed_seconds': rep['elapsed_seconds'],
        })

    ditto_profile_specs = [
        ('ditto_B_h', 'fedavg', policies['lambda_h_by_id']),
        ('ditto_B_w1', 'fedavg', policies['lambda_w1_by_id']),
        ('ditto_D_h_q', 'quality_weighted', policies['lambda_h_by_id']),
        ('ditto_D_w1_q', 'quality_weighted', policies['lambda_w1_by_id']),
    ]
    for name, agg, lam_map in ditto_profile_specs:
        if name in need:
            rep, _, p_ckpt = run_fl(name, aggregation=agg, ditto_lambda_by_id=lam_map, with_ditto=True)
            record(name, p_ckpt['states'], {
                'selected_round': rep['ditto']['selected_round'],
                'logical_model_bytes': rep['logical_model_bytes'],
                'train_window_presentations': rep['train_window_presentations'] + rep['ditto']['train_window_presentations'],
                'elapsed_seconds': rep['elapsed_seconds'],
            })

    return method_outputs


def aggregate_seeds(output_dir, seeds, methods, splits):
    summary = {}
    for split in splits:
        split_table = {}
        for method in methods:
            macro_list, micro_list, rmse_list, wdec_list, wnode_list, std_list = [], [], [], [], [], []
            neg_rates, bytes_list, pres_list = [], [], []
            per_seg_across_seeds = {}
            for seed in seeds:
                seed_dir = output_dir / f'seed_{seed}'
                m_path = seed_dir / f'{method}.json'
                if not m_path.exists():
                    continue
                data = read_json(m_path)
                sp = data['splits'][split]
                macro_list.append(sp['macro_mae_kmh'])
                micro_list.append(sp['micro_mae_kmh'])
                rmse_list.append(sp['rmse_kmh'])
                wdec_list.append(sp['worst_decile_mae_kmh'])
                wnode_list.append(sp['worst_node_mae_kmh'])
                std_list.append(sp['node_mae_std_kmh'])
                bytes_list.append(data['meta']['logical_model_bytes'])
                pres_list.append(data['meta']['train_window_presentations'])
                for k, v in sp['per_segment_mae_kmh'].items():
                    per_seg_across_seeds.setdefault(k, []).append(v)

                local_path = seed_dir / 'local_gru.json'
                if local_path.exists():
                    local_seg = read_json(local_path)['splits'][split]['per_segment_mae_kmh']
                    neg = sum(sp['per_segment_mae_kmh'][k] > local_seg[k] for k in sp['per_segment_mae_kmh'])
                    neg_rates.append(neg / len(local_seg))
            if not macro_list:
                continue

            def mean_std(vals):
                return {'mean': stats.mean(vals), 'std': stats.stdev(vals) if len(vals) > 1 else 0.0}

            split_table[method] = {
                'seeds': len(macro_list),
                'macro_mae_kmh': mean_std(macro_list),
                'micro_mae_kmh': mean_std(micro_list),
                'rmse_kmh': mean_std(rmse_list),
                'worst_decile_mae_kmh': mean_std(wdec_list),
                'worst_node_mae_kmh': mean_std(wnode_list),
                'node_mae_std_kmh': mean_std(std_list),
                'negative_transfer_rate_vs_local': mean_std(neg_rates) if neg_rates else None,
                'logical_model_bytes': bytes_list[0],
                'train_window_presentations': pres_list[0],
                'per_segment_mean_mae_kmh': {k: stats.mean(vs) for k, vs in sorted(per_seg_across_seeds.items())},
            }
        summary[split] = split_table
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--audit-dir', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--seeds', nargs='+', type=int, default=[42, 43, 44])
    parser.add_argument('--rounds', type=int, default=30)
    parser.add_argument('--methods', nargs='+', default=list(ALL_METHODS))
    parser.add_argument('--unlock-holdout', action='store_true',
                        help='Explicitly score locked checkpoints on test_local_aux and test_final.')
    parser.add_argument('--aggregate-only', action='store_true',
                        help='Skip training and aggregate existing seed_* outputs.')
    args = parser.parse_args()

    unknown = [m for m in args.methods if m not in ALL_METHODS]
    if unknown:
        parser.error(f'Unknown methods: {unknown}')

    splits = ['validation', 'test_local_aux', 'test_final'] if args.unlock_holdout else ['validation']
    base_config = read_json(args.config)
    _, manifest = prepared(base_config)
    policies = build_policies(manifest, args.audit_dir)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    lock_manifest = {
        'git_head': git_head(),
        'snapshot_sha256': manifest['sha256'],
        'cohort_sha256': manifest.get('cohort_sha256'),
        'segment_slots_sha256': policies['segment_slots_sha256'],
        'rounds': args.rounds,
        'seeds': args.seeds,
        'methods': args.methods,
        'splits': splits,
        'holdout_unlocked': args.unlock_holdout,
        'h_tertiles': policies['h_tertiles'],
        'w1_tertiles_kmh': policies['w1_tertiles_kmh'],
    }
    write_json(args.output_dir / 'lock_manifest.json', lock_manifest)

    if not args.aggregate_only:
        for seed in args.seeds:
            run_seed(base_config, policies, seed, args.rounds, args.methods, splits, args.output_dir / f'seed_{seed}')

    summary = aggregate_seeds(args.output_dir, args.seeds, args.methods, splits)
    write_json(args.output_dir / 'confirmation_summary.json', {
        'lock': lock_manifest,
        'summary': summary,
    })

    for split in splits:
        print(f'\n=== {split.upper()} (seeds={args.seeds}, rounds={args.rounds}) ===')
        for method, row in summary[split].items():
            neg = row['negative_transfer_rate_vs_local']
            neg_str = f"{neg['mean']*100:5.1f}%" if neg else '  n/a '
            print(
                f"{method:24s} | macro={row['macro_mae_kmh']['mean']:.4f}±{row['macro_mae_kmh']['std']:.4f} "
                f"| wdec={row['worst_decile_mae_kmh']['mean']:.4f}±{row['worst_decile_mae_kmh']['std']:.4f} "
                f"| negTr={neg_str} | bytes={row['logical_model_bytes']}"
            )


if __name__ == '__main__':
    main()
