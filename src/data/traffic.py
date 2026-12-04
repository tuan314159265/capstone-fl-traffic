"""Causal, segment-deduplicated TomTom windows; no gap interpolation."""
import csv
from bisect import bisect_right
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import math
from pathlib import Path
from src.data.constants import SPEED_SCALE
from src.data.quality import clean_observations, group_segment_slots

def collect_windows(path, history, horizons, sample_minutes, active_ids=None, as_of=None):
    content = Path(path).read_bytes()
    interval = sample_minutes * 60
    rows = list(csv.DictReader(content.decode().splitlines()))
    accepted, rejected = clean_observations(rows, interval, as_of)
    if active_ids is not None:
        active_ids = set(active_ids)
        chosen = [item for item in accepted if item['point_id'] in active_ids]
        if len(chosen) != len(accepted):
            rejected['inactive_query_point'] = len(accepted) - len(chosen)
    else:
        chosen = accepted
    grouped, duplicates = group_segment_slots(chosen)
    if duplicates:
        rejected['duplicate_segment_slot'] = duplicates
    segments = {
        key: {slot: (item['timestamp'], item['speed'], item['row'])
              for slot, item in slots.items()}
        for key, slots in grouped.items()
    }
    candidates = {}
    for key, slots in sorted(segments.items()):
        windows = []
        for anchor in sorted(slots):
            required = range(anchor-history+1, anchor+max(horizons)+1)
            if all(step in slots for step in required):
                features = []
                for step in range(anchor-history+1, anchor+1):
                    phase = 2*math.pi*((step*interval+7*3600) % 86400)/86400
                    features.append([slots[step][1]/SPEED_SCALE, math.sin(phase), math.cos(phase)])
                targets = [anchor+h for h in horizons]
                windows.append((features, [slots[t][1]/SPEED_SCALE for t in targets], targets))
        candidates[key] = windows
    return content, rows, rejected, segments, candidates


FOUR_SPLITS = ('train', 'validation', 'test_local_aux', 'test_final')


def four_partitions(windows, start, end):
    if end - start < 7:
        raise ValueError('At least seven target slots are required')
    cutoffs = tuple(start + (end - start) * p // 100 for p in (50, 65, 80))
    partitions = {name: [] for name in FOUR_SPLITS}
    for window in windows:
        targets = window[2]
        low, high = min(targets), max(targets)
        index = bisect_right(cutoffs, low)
        if start <= low <= high < end and index == bisect_right(cutoffs, high):
            partitions[FOUR_SPLITS[index]].append(window)
    return partitions, cutoffs


def below_minimum_splits(sizes):
    return [name for name, count in sizes.items() if count < (3 if name == 'train' else 1)]


@lru_cache(maxsize=4)
def prepare(path, history=8, horizons=(1,), sample_minutes=15, active_ids=None, target_slots=None, cohort_path=None, cohort_branch=None):
    content, rows, rejected, segments, candidates = collect_windows(
        path, history, horizons, sample_minutes, active_ids)
    interval = sample_minutes * 60
    if target_slots is None:
        times = sorted({t for windows in candidates.values() for _,_,targets in windows for t in targets})
        if len(times) < 5:
            raise ValueError('Not enough distinct target times for chronological train/validation/test')
        train_cut, validation_cut = times[int(len(times) * .6)], times[int(len(times) * .8)]
    cohort = None
    if cohort_path is not None:
        if cohort_branch not in ('a', 'b'):
            raise ValueError('cohort_branch must be a or b')
        cohort_rows = list(csv.DictReader(Path(cohort_path).read_text().splitlines()))
        cohort = {row['segment_key']: row for row in cohort_rows}
        if len(cohort) != len(cohort_rows):
            raise ValueError('Duplicate segment keys in cohort manifest')
        missing = set(cohort) - set(candidates)
        if missing:
            raise ValueError(f'Cohort segments missing from snapshot: {sorted(missing)}')
    clients, excluded = [], []
    for key, windows in candidates.items():
        if target_slots is not None:
            partitions, cutoffs = four_partitions(windows, *target_slots)
        else:
            partitions = {'train': [], 'validation': [], 'test': []}
            for x, y, targets in windows:
                split = ('train' if max(targets) < train_cut else
                         'validation' if min(targets) >= train_cut and max(targets) < validation_cut else
                         'test' if min(targets) >= validation_cut else None)
                if split:
                    partitions[split].append((x, y, targets))
        sizes = {name:len(rows) for name,rows in partitions.items()}
        eligible = not below_minimum_splits(sizes)
        if cohort is not None:
            eligible = key in cohort and cohort[key][f'train_{cohort_branch}'] == '1'
            if eligible and sizes['train'] < 3:
                raise ValueError(f'Cohort client {key} has fewer than three train windows')
            if eligible and cohort[key]['evaluate_common'] == '1' and not sizes['validation']:
                raise ValueError(f'Common evaluation client {key} has no validation windows')
        if eligible:
            clients.append({'segment_key':key, 'partitions':partitions})
        else:
            excluded.append({'segment_key':key, 'sizes':sizes, 'reason':'outside selected cohort' if cohort is not None else 'minimum train=3 and one window per other partition not met'})
    if len(clients)<2:
        raise ValueError('Fewer than two eligible segment clients; collect more continuous data')
    def iso(slot):
        return datetime.fromtimestamp(slot*interval,timezone.utc).isoformat()
    manifest = {'sha256':hashlib.sha256(content).hexdigest(), 'raw_rows':len(rows),
        'segment_count':len(segments), 'rejected':dict(rejected), 'excluded_clients':excluded,
        'sample_minutes':sample_minutes,
        'history':history, 'horizons':list(horizons),
        'active_query_points':list(active_ids) if active_ids is not None else None,
        'split_policy':'Global chronological target boundaries; past context may cross a boundary. No target timestamp overlaps partitions. No interpolation.',
        'clients':[{'client_id':i,'segment_key':c['segment_key'],
             'sizes':{k:len(v) for k,v in c['partitions'].items()},
             'target_ranges':{k:([iso(min(t for _,_,ts in v for t in ts)),iso(max(t for _,_,ts in v for t in ts))] if v else None) for k,v in c['partitions'].items()}}
            for i,c in enumerate(clients)]}
    if cohort is not None:
        manifest['cohort_branch'] = cohort_branch
        manifest['cohort_sha256'] = hashlib.sha256(Path(cohort_path).read_bytes()).hexdigest()
        manifest['evaluation_client_ids'] = [i for i, client in enumerate(clients)
                                             if cohort[client['segment_key']]['evaluate_common'] == '1']
        if not manifest['evaluation_client_ids']:
            raise ValueError('Cohort has no common evaluation clients')
    if target_slots is None:
        manifest.update(train_targets_before=iso(train_cut),
                        validation_targets_before=iso(validation_cut),
                        test_targets_from=iso(validation_cut))
    else:
        manifest['target_range_utc'] = [iso(slot) for slot in target_slots]
        manifest['cutoffs_utc'] = [iso(slot) for slot in cutoffs]
    return clients, manifest


def prepared(config):
    d = config['dataset']
    active=tuple(sorted(d['active_query_points'])) if d.get('active_query_points') is not None else None
    return prepare(d['path'], d['hist_len'], tuple(d['horizons']), d['sample_minutes'], active,
                   tuple(d['target_slots']) if 'target_slots' in d else None,
                   d.get('cohort_path'), d.get('cohort_branch'))


def comparison_split(config):
    """Keep research tuning on validation and preserve the legacy pilot report."""
    return 'validation' if 'target_slots' in config['dataset'] else 'test'


def client_loaders(config, client_id, round_id=0):
    import numpy as np
    import torch
    from torch.utils.data import DataLoader, TensorDataset
    client = prepared(config)[0][client_id]
    seed_id = int(client['segment_key'][:8], 16) if config['dataset'].get('cohort_path') else client_id
    return {name:DataLoader(TensorDataset(
        torch.tensor(np.asarray([x for x,_,_ in rows]).reshape(-1, config['dataset']['hist_len'], 3),dtype=torch.float32),
        torch.tensor(np.asarray([y for _,y,_ in rows]).reshape(-1, len(config['dataset']['horizons'])),dtype=torch.float32)),
        batch_size=config['train']['batch_size'], shuffle=name=='train', num_workers=0,
        generator=torch.Generator().manual_seed(config['seed']+seed_id*100+round_id))
        for name,rows in client['partitions'].items()}
