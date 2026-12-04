"""Shared evaluation, Non-IID heterogeneity, reliability, and freshness metrics."""

from src.metrics.evaluation import aggregate_nodes
from src.metrics.freshness import data_freshness, staleness_weight, update_staleness
from src.metrics.heterogeneity import (
    MIN_DAYS,
    MIN_HOURS,
    MIN_PEERS,
    VN,
    choose_lambda_by_h,
    dataset_non_iid_summary,
    describe_segments,
    gini_coefficient,
    js_distance,
    js_divergence,
    peer_differences,
    quantity_skew_summary,
    speed_histogram,
    time_profile,
    train_slots,
    wasserstein_1d,
)
from src.metrics.reliability import (
    longest_consecutive_run,
    segment_reliability,
    server_quality_weights,
)

__all__ = [
    'MIN_DAYS',
    'MIN_HOURS',
    'MIN_PEERS',
    'VN',
    'aggregate_nodes',
    'choose_lambda_by_h',
    'data_freshness',
    'dataset_non_iid_summary',
    'describe_segments',
    'gini_coefficient',
    'js_distance',
    'js_divergence',
    'longest_consecutive_run',
    'peer_differences',
    'quantity_skew_summary',
    'segment_reliability',
    'server_quality_weights',
    'speed_histogram',
    'staleness_weight',
    'time_profile',
    'train_slots',
    'update_staleness',
    'wasserstein_1d',
]
