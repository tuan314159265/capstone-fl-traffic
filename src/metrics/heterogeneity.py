"""Train-only Non-IID heterogeneity, distribution skew, volatility, and shift metrics."""

from collections import defaultdict
import csv
from datetime import datetime, timedelta, timezone
import math
import statistics as stats

import numpy as np

from src.metrics.freshness import data_freshness
from src.metrics.reliability import segment_reliability

VN = timezone(timedelta(hours=7))
MIN_DAYS = 2
MIN_PEERS = 3
MIN_HOURS = 6
MIN_SHIFT_HALF_SLOTS = 12
SPEED_BIN_WIDTH_KMH = 10.0
SPEED_BIN_COUNT = 12


def train_slots(path, keys, start, stop):
    """Read deduplicated segment slots strictly inside [start, stop) with collected_at < stop."""
    grouped = {key: [] for key in keys}
    with path.open(newline='') as handle:
        for row in csv.DictReader(handle):
            key = row['segment_key']
            slot = datetime.fromisoformat(row['slot_utc'])
            collected = datetime.fromisoformat(row['collected_at'])
            if key not in grouped or not start <= slot < stop or collected >= stop:
                continue
            speed = float(row['current_speed_kmh'])
            free = float(row.get('free_flow_speed_kmh') or 'nan')
            ratio = speed / free if math.isfinite(free) and free > 0 else None
            raw_conf = row.get('confidence')
            conf = float(raw_conf) if raw_conf not in (None, '') else None
            if conf is not None and not math.isfinite(conf):
                conf = None
            grouped[key].append((slot, collected, speed, ratio, conf))
    return {key: sorted(rows, key=lambda item: (item[0], item[1])) for key, rows in grouped.items()}


def speed_histogram(values, bin_width=SPEED_BIN_WIDTH_KMH, num_bins=SPEED_BIN_COUNT):
    """Fixed physical speed bins [0, 10), [10, 20), ..., [110, inf) km/h."""
    counts = [0] * num_bins
    for value in values:
        if math.isfinite(value):
            index = min(num_bins - 1, max(0, int(value / bin_width)))
            counts[index] += 1
    return counts


def js_divergence(left, right):
    """Base-2 Jensen-Shannon divergence in [0, 1] between two nonnegative count/prob vectors."""
    a, b = sum(left), sum(right)
    if a <= 0 or b <= 0:
        return None
    p = [v / a for v in left]
    q = [v / b for v in right]
    mid = [(x + y) / 2.0 for x, y in zip(p, q)]
    left_kl = sum(x * math.log2(x / m) for x, m in zip(p, mid) if x > 0 and m > 0)
    right_kl = sum(y * math.log2(y / m) for y, m in zip(q, mid) if y > 0 and m > 0)
    return max(0.0, 0.5 * left_kl + 0.5 * right_kl)


def js_distance(left, right):
    """Jensen-Shannon distance sqrt(JS_base2) in [0, 1]."""
    div = js_divergence(left, right)
    return math.sqrt(div) if div is not None else None


def wasserstein_1d(u_values, v_values, u_weights=None, v_weights=None):
    """Exact 1D Wasserstein-1 distance between two (optionally weighted) empirical distributions."""
    u = np.asarray(list(u_values), dtype=np.float64)
    v = np.asarray(list(v_values), dtype=np.float64)
    if u.size == 0 or v.size == 0:
        return None
    if u_weights is None:
        uw = np.full(u.size, 1.0 / u.size, dtype=np.float64)
    else:
        uw = np.asarray(list(u_weights), dtype=np.float64)
        if uw.size != u.size or np.any(uw < 0) or uw.sum() <= 0:
            raise ValueError('u_weights must match u_values and have positive sum')
        uw = uw / uw.sum()
    if v_weights is None:
        vw = np.full(v.size, 1.0 / v.size, dtype=np.float64)
    else:
        vw = np.asarray(list(v_weights), dtype=np.float64)
        if vw.size != v.size or np.any(vw < 0) or vw.sum() <= 0:
            raise ValueError('v_weights must match v_values and have positive sum')
        vw = vw / vw.sum()

    u_order = np.argsort(u, kind='mergesort')
    v_order = np.argsort(v, kind='mergesort')
    u_sorted, uw_sorted = u[u_order], uw[u_order]
    v_sorted, vw_sorted = v[v_order], vw[v_order]

    all_values = np.concatenate((u_sorted, v_sorted))
    all_values.sort(kind='mergesort')
    deltas = np.diff(all_values)
    if deltas.size == 0:
        return 0.0

    u_cdf = np.concatenate(([0.0], np.cumsum(uw_sorted)))
    v_cdf = np.concatenate(([0.0], np.cumsum(vw_sorted)))
    u_idx = np.searchsorted(u_sorted, all_values[:-1], side='right')
    v_idx = np.searchsorted(v_sorted, all_values[:-1], side='right')
    return float(np.sum(np.abs(u_cdf[u_idx] - v_cdf[v_idx]) * deltas))


def gini_coefficient(values):
    """Exact Gini coefficient in [0, 1) for nonnegative client quantities."""
    clean = sorted(float(v) for v in values)
    if not clean:
        return None
    if any(v < 0 for v in clean):
        raise ValueError('Gini coefficient requires nonnegative values')
    total = sum(clean)
    n = len(clean)
    if total == 0:
        return 0.0
    weighted_sum = sum((2 * i - n - 1) * val for i, val in enumerate(clean, start=1))
    return weighted_sum / (n * total)


def quantity_skew_summary(counts_by_key):
    """Summarize quantity skew across clients using Gini, CV, tail ratios, and effective N."""
    values = sorted(float(v) for v in counts_by_key.values())
    n = len(values)
    if n == 0:
        return {'num_clients': 0}
    total = sum(values)
    mean = total / n
    std = stats.pstdev(values) if n > 1 else 0.0
    p10, p90 = (stats.quantiles(values, n=10, method='inclusive')[0],
                stats.quantiles(values, n=10, method='inclusive')[-1]) if n >= 2 else (values[0], values[0])
    top_count = max(1, math.ceil(n * 0.1))
    top_share = sum(values[-top_count:]) / total if total > 0 else 0.0
    sq_sum = sum(v * v for v in values)
    effective_n = (total * total) / sq_sum if sq_sum > 0 else 0.0
    return {
        'num_clients': n,
        'total': total,
        'min': values[0],
        'p10': p10,
        'median': stats.median(values),
        'mean': mean,
        'p90': p90,
        'max': values[-1],
        'std': std,
        'cv': std / mean if mean > 0 else 0.0,
        'gini': gini_coefficient(values),
        'p90_to_p10_ratio': (p90 / p10) if p10 > 0 else None,
        'top10_share': top_share,
        'effective_num_clients': effective_n,
    }


def time_profile(rows, by_day_type=False, min_days=MIN_DAYS):
    """Median speed/free-flow by local hour (or (hour, is_weekend)) with >= min_days support."""
    values, days = defaultdict(list), defaultdict(set)
    for row in rows:
        slot, ratio = row[0], row[3]
        if ratio is None:
            continue
        local = slot.astimezone(VN)
        key = (local.hour, local.weekday() >= 5) if by_day_type else local.hour
        values[key].append(ratio)
        days[key].add(local.date())
    medians = {key: stats.median(group) for key, group in values.items()
               if len(days[key]) >= min_days}
    return medians, {key: len(group) for key, group in days.items()}


def peer_differences(profiles, min_peers=MIN_PEERS, min_hours=MIN_HOURS):
    """Mean absolute deviation of each segment's hourly profile from leave-one-out peer median."""
    by_hour = defaultdict(dict)
    for key, profile in profiles.items():
        for hour, value in profile.items():
            by_hour[hour][key] = value
    result = {}
    for key, profile in profiles.items():
        distances = []
        for hour, value in sorted(profile.items()):
            peers = [v for other, v in by_hour[hour].items() if other != key]
            if len(peers) >= min_peers:
                distances.append(abs(value - stats.median(peers)))
        result[key] = (stats.mean(distances) if len(distances) >= min_hours else None,
                       len(distances))
    return result


def choose_lambda_by_h(profiles):
    """Assign Ditto lambda from train-only heterogeneity_h tertiles with 0.1 fallback."""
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


def _equal_client_reference(samples_by_key):
    """Return (values, weights) for an equal-client mixture over all non-empty clients."""
    non_empty = [vals for vals in samples_by_key.values() if vals]
    if not non_empty:
        return [], []
    values = []
    weights = []
    client_weight = 1.0 / len(non_empty)
    for vals in non_empty:
        per_sample = client_weight / len(vals)
        values.extend(vals)
        weights.extend([per_sample] * len(vals))
    return values, weights


def describe_segments(grouped, start, stop, minutes, clients):
    """Build train-only multi-dimensional Non-IID profiles for every segment.

    Covers all five operational Non-IID dimensions without using validation/test data:
    1. Quantity skew (windows, slots, days, share)
    2. Feature/Label distribution skew (speed JS/W1 vs pooled & equal-client, ratio W1)
    3. Diurnal / Spatiotemporal skew (hourly speed/free-flow profile & peer distance H)
    4. Volatility & Temporal shift (consecutive |Δv|, diurnal shift, intra-segment half shift)
    5. Reliability & Freshness (coverage q, gaps, confidence, data age, collection lag)
    """
    interval = timedelta(minutes=minutes)
    midpoint = start + ((stop - start) // interval // 2) * interval
    early = {key: [row for row in rows if row[0] < midpoint] for key, rows in grouped.items()}
    late = {key: [row for row in rows if row[0] >= midpoint] for key, rows in grouped.items()}

    full_profiles = {key: time_profile(rows) for key, rows in grouped.items()}
    h_full = peer_differences({key: item[0] for key, item in full_profiles.items()})
    h_early = peer_differences({key: time_profile(rows)[0] for key, rows in early.items()})
    h_late = peer_differences({key: time_profile(rows)[0] for key, rows in late.items()})

    speeds_by_key = {key: [row[2] for row in rows] for key, rows in grouped.items()}
    ratios_by_key = {key: [row[3] for row in rows if row[3] is not None] for key, rows in grouped.items()}
    hist_by_key = {key: speed_histogram(vals) for key, vals in speeds_by_key.items()}

    pooled_speeds = [v for vals in speeds_by_key.values() for v in vals]
    pooled_ratios = [v for vals in ratios_by_key.values() for v in vals]
    pooled_hist = [sum(hist_by_key[key][b] for key in grouped) for b in range(SPEED_BIN_COUNT)]

    equal_hist = [0.0] * SPEED_BIN_COUNT
    non_empty_hists = 0
    for hist in hist_by_key.values():
        total = sum(hist)
        if total > 0:
            non_empty_hists += 1
            for b in range(SPEED_BIN_COUNT):
                equal_hist[b] += hist[b] / total
    if non_empty_hists > 0:
        equal_hist = [val / non_empty_hists for val in equal_hist]

    eq_speed_vals, eq_speed_weights = _equal_client_reference(speeds_by_key)
    total_train_windows = sum(clients[key]['sizes']['train'] for key in grouped)

    result = {}
    for key, rows in grouped.items():
        hourly, daily_support = full_profiles[key]
        timestamps = [row[0] for row in rows]
        gaps = [(b - a) // interval - 1 for a, b in zip(timestamps, timestamps[1:])]
        changes = [abs(a[2] - b[2]) for a, b, gap in zip(rows, rows[1:], gaps) if gap == 0]

        earlier, _ = time_profile(early[key], by_day_type=True)
        later, _ = time_profile(late[key], by_day_type=True)
        matched = sorted(earlier.keys() & later.keys())
        diurnal_shift = (stats.mean(abs(earlier[h] - later[h]) for h in matched)
                         if len(matched) >= MIN_HOURS else None)

        speeds = speeds_by_key[key]
        ratios = ratios_by_key[key]
        half = len(speeds) // 2
        if half >= MIN_SHIFT_HALF_SLOTS and (len(speeds) - half) >= MIN_SHIFT_HALF_SLOTS:
            first_half, second_half = speeds[:half], speeds[half:]
            shift_js_halves = js_divergence(speed_histogram(first_half), speed_histogram(second_half))
            shift_w1_halves = wasserstein_1d(first_half, second_half)
            shift_half_counts = [len(first_half), len(second_half)]
        else:
            shift_js_halves = None
            shift_w1_halves = None
            shift_half_counts = [half, len(speeds) - half]

        rel = segment_reliability(rows, stop, minutes)
        fresh = data_freshness(rows, stop)
        train_windows = clients[key]['sizes']['train']

        js_pooled = js_divergence(hist_by_key[key], pooled_hist)
        js_equal = js_divergence(hist_by_key[key], equal_hist)

        result[key] = {
            'segment_key': key,
            # 1. Quantity skew
            'train_windows': train_windows,
            'train_window_share': (train_windows / total_train_windows) if total_train_windows > 0 else 0.0,
            'train_slots': rel['train_slots'],
            'train_days': len({at.astimezone(VN).date() for at in timestamps}),
            # 2. Reliability & coverage
            'expected_train_slots_since_first': rel['expected_train_slots_since_first'],
            'coverage_q': rel['coverage_q'],
            'largest_internal_gap_slots': rel['largest_internal_gap_slots'],
            'missing_slots_after_last': rel['missing_slots_after_last'],
            'longest_consecutive_run_slots': rel['longest_consecutive_run_slots'],
            'mean_confidence': rel['mean_confidence'],
            'min_confidence': rel['min_confidence'],
            'reliability_score': rel['reliability_score'],
            # 3. Freshness
            'last_train_collection_at': fresh['last_train_collection_at'],
            'data_age_minutes_at_train_cutoff': fresh['data_age_minutes_at_train_cutoff'],
            'median_collection_lag_seconds': fresh['median_collection_lag_seconds'],
            'max_abs_collection_lag_seconds': fresh['max_abs_collection_lag_seconds'],
            # 4. Distribution / feature-label skew (computable on all segments)
            'mean_speed_kmh': stats.mean(speeds) if speeds else None,
            'std_speed_kmh': stats.pstdev(speeds) if len(speeds) > 1 else (0.0 if speeds else None),
            'median_speed_kmh': stats.median(speeds) if speeds else None,
            'mean_speed_over_free_flow': stats.mean(ratios) if ratios else None,
            'speed_histogram_train': hist_by_key[key],
            'speed_js_vs_pooled': js_pooled,
            'speed_js_dist_vs_pooled': math.sqrt(js_pooled) if js_pooled is not None else None,
            'speed_js_vs_equal_client': js_equal,
            'speed_js_dist_vs_equal_client': math.sqrt(js_equal) if js_equal is not None else None,
            'speed_w1_vs_pooled_kmh': wasserstein_1d(speeds, pooled_speeds) if speeds else None,
            'speed_w1_vs_equal_client_kmh': (
                wasserstein_1d(speeds, eq_speed_vals, v_weights=eq_speed_weights) if speeds else None
            ),
            'ratio_w1_vs_pooled': wasserstein_1d(ratios, pooled_ratios) if ratios else None,
            # 5. Volatility
            'median_abs_speed_change_kmh': stats.median(changes) if changes else None,
            'p90_abs_speed_change_kmh': stats.quantiles(changes, n=10, method='inclusive')[-1] if changes else None,
            'consecutive_slot_pairs': len(changes),
            # 6. Diurnal / spatiotemporal skew (H)
            'hourly_median_speed_over_free_flow': hourly,
            'hourly_support_days': daily_support,
            'heterogeneity_h': h_full[key][0],
            'matched_peer_hours': h_full[key][1],
            'heterogeneity_h_early_train': h_early[key][0],
            'heterogeneity_h_late_train': h_late[key][0],
            # 7. Temporal shift
            'shift_early_to_late_train': diurnal_shift,
            'shift_matched_day_type_hours': len(matched),
            'shift_speed_js_halves': shift_js_halves,
            'shift_speed_w1_halves_kmh': shift_w1_halves,
            'shift_half_slot_counts': shift_half_counts,
        }
    return result


def _metric_distribution(profiles, field):
    values = sorted(row[field] for row in profiles.values() if row.get(field) is not None)
    n = len(values)
    if n == 0:
        return {'available_segments': 0, 'total_segments': len(profiles)}
    return {
        'available_segments': n,
        'total_segments': len(profiles),
        'min': values[0],
        'median': stats.median(values),
        'mean': stats.mean(values),
        'p90': stats.quantiles(values, n=10, method='inclusive')[-1] if n >= 2 else values[0],
        'max': values[-1],
    }


def dataset_non_iid_summary(profiles):
    """Aggregate dataset-level Non-IID summary across all dimensions."""
    paired_halves = [
        (row['heterogeneity_h_early_train'], row['heterogeneity_h_late_train'])
        for row in profiles.values()
        if row.get('heterogeneity_h_early_train') is not None
        and row.get('heterogeneity_h_late_train') is not None
    ]
    stability = None
    if len(paired_halves) >= 2:
        x, y = zip(*paired_halves)
        if len(set(x)) > 1 and len(set(y)) > 1:
            stability = stats.correlation(x, y, method='ranked')
    return {
        'total_segments': len(profiles),
        'quantity_skew_train_windows': quantity_skew_summary(
            {k: row['train_windows'] for k, row in profiles.items()}
        ),
        'distribution_skew': {
            'speed_js_vs_pooled': _metric_distribution(profiles, 'speed_js_vs_pooled'),
            'speed_js_vs_equal_client': _metric_distribution(profiles, 'speed_js_vs_equal_client'),
            'speed_w1_vs_pooled_kmh': _metric_distribution(profiles, 'speed_w1_vs_pooled_kmh'),
            'speed_w1_vs_equal_client_kmh': _metric_distribution(profiles, 'speed_w1_vs_equal_client_kmh'),
            'ratio_w1_vs_pooled': _metric_distribution(profiles, 'ratio_w1_vs_pooled'),
        },
        'diurnal_skew': {
            'heterogeneity_h': _metric_distribution(profiles, 'heterogeneity_h'),
            'segments_with_h_in_both_train_halves': len(paired_halves),
            'h_rank_correlation_train_halves': stability,
        },
        'volatility': {
            'median_abs_speed_change_kmh': _metric_distribution(profiles, 'median_abs_speed_change_kmh'),
            'p90_abs_speed_change_kmh': _metric_distribution(profiles, 'p90_abs_speed_change_kmh'),
        },
        'temporal_shift': {
            'shift_early_to_late_train': _metric_distribution(profiles, 'shift_early_to_late_train'),
            'shift_speed_js_halves': _metric_distribution(profiles, 'shift_speed_js_halves'),
            'shift_speed_w1_halves_kmh': _metric_distribution(profiles, 'shift_speed_w1_halves_kmh'),
        },
        'reliability': {
            'coverage_q': _metric_distribution(profiles, 'coverage_q'),
            'largest_internal_gap_slots': _metric_distribution(profiles, 'largest_internal_gap_slots'),
            'mean_confidence': _metric_distribution(profiles, 'mean_confidence'),
            'reliability_score': _metric_distribution(profiles, 'reliability_score'),
        },
        'freshness': {
            'data_age_minutes_at_train_cutoff': _metric_distribution(profiles, 'data_age_minutes_at_train_cutoff'),
            'median_collection_lag_seconds': _metric_distribution(profiles, 'median_collection_lag_seconds'),
        },
    }
