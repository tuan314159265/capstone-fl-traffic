"""Data freshness at cutoff and federated update staleness metrics."""

import math
import statistics as stats


def data_freshness(rows, stop):
    """Compute train-only data age at cutoff and slot-to-collection lag statistics.

    Each item in `rows` has `(slot_utc, collected_at, ...)`.
    Scope note: measures collection timestamp relative to slot/cutoff, not provider
    source-update age.
    """
    last = max((row[1] for row in rows), default=None)
    lags = [(row[1] - row[0]).total_seconds() for row in rows]
    abs_lags = [abs(lag) for lag in lags]
    return {
        'last_train_collection_at': last.isoformat() if last else None,
        'data_age_minutes_at_train_cutoff': (stop - last).total_seconds() / 60.0 if last else None,
        'median_collection_lag_seconds': stats.median(lags) if lags else None,
        'max_abs_collection_lag_seconds': max(abs_lags) if abs_lags else None,
    }


def update_staleness(received_round, created_round):
    """Return update staleness tau_k = received_round - created_round."""
    if not isinstance(received_round, int) or not isinstance(created_round, int):
        raise ValueError('round indices must be integers')
    if created_round < 0 or received_round < created_round:
        raise ValueError('received_round must be >= created_round >= 0')
    return received_round - created_round


def staleness_weight(staleness_rounds, decay=1.0):
    """Exponential freshness factor decay**tau_k in (0, 1] for delayed updates."""
    if staleness_rounds < 0:
        raise ValueError('staleness_rounds must be nonnegative')
    if not math.isfinite(decay) or not (0.0 < decay <= 1.0):
        raise ValueError('decay must be finite and in (0, 1]')
    return float(decay ** staleness_rounds)
