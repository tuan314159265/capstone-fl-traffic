"""Train-only segment reliability metrics and quality-weighted server aggregation."""

from datetime import timedelta
import math
import statistics as stats


def _extract_confidence(row):
    if len(row) >= 5 and row[4] is not None and math.isfinite(row[4]):
        return float(row[4])
    return None


def longest_consecutive_run(gaps):
    """Return longest contiguous slot run length given inter-slot gap counts."""
    if gaps is None:
        return 0
    best = current = 1
    for gap in gaps:
        if gap == 0:
            current += 1
            best = max(best, current)
        else:
            current = 1
    return best


def segment_reliability(rows, stop, minutes):
    """Compute train-only coverage, gap continuity, confidence, and reliability score.

    `rows` must be sorted chronologically by `slot_utc` (element 0).
    """
    interval = timedelta(minutes=minutes)
    timestamps = [row[0] for row in rows]
    gaps = [(b - a) // interval - 1 for a, b in zip(timestamps, timestamps[1:])]
    expected = (stop - timestamps[0]) // interval if timestamps else 0
    coverage_q = len(rows) / expected if expected > 0 else None
    confidences = [c for row in rows if (c := _extract_confidence(row)) is not None]
    mean_conf = stats.mean(confidences) if confidences else None
    min_conf = min(confidences) if confidences else None
    if coverage_q is not None and mean_conf is not None:
        reliability = max(0.0, min(1.0, coverage_q * mean_conf))
    elif coverage_q is not None:
        reliability = max(0.0, min(1.0, coverage_q))
    else:
        reliability = None
    return {
        'train_slots': len(rows),
        'expected_train_slots_since_first': expected,
        'coverage_q': coverage_q,
        'largest_internal_gap_slots': max(gaps, default=None),
        'missing_slots_after_last': (stop - timestamps[-1]) // interval - 1 if timestamps else None,
        'longest_consecutive_run_slots': longest_consecutive_run(gaps) if rows else 0,
        'mean_confidence': mean_conf,
        'min_confidence': min_conf,
        'reliability_score': reliability,
    }


def server_quality_weights(counts, qualities):
    """Compute normalized server weights proportional to n_k * q_k.

    Guarantees:
    - When all q_k are equal and positive, weights match FedAvg n_k / sum(n_j).
    - When sum(n_k * q_k) == 0, falls back to FedAvg n_k / sum(n_j) (or uniform
      if all counts are 0) and returns `fallback_used=True` for logging.
    """
    if len(counts) != len(qualities):
        raise ValueError('counts and qualities must have the same length')
    if not counts:
        return [], False
    clean_counts = []
    clean_qualities = []
    for n_k, q_k in zip(counts, qualities):
        n_val = float(n_k)
        if not math.isfinite(n_val) or n_val < 0:
            raise ValueError('counts must be finite and nonnegative')
        if q_k is None:
            q_val = 0.0
        else:
            q_val = float(q_k)
            if not math.isfinite(q_val) or q_val < 0:
                raise ValueError('qualities must be finite and nonnegative')
        clean_counts.append(n_val)
        clean_qualities.append(q_val)

    raw = [n_val * q_val for n_val, q_val in zip(clean_counts, clean_qualities)]
    total = sum(raw)
    if total > 0:
        return [value / total for value in raw], False

    count_total = sum(clean_counts)
    if count_total > 0:
        return [n_val / count_total for n_val in clean_counts], True
    uniform = 1.0 / len(clean_counts)
    return [uniform] * len(clean_counts), True
