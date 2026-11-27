from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import unittest

from src.metrics.freshness import data_freshness, staleness_weight, update_staleness
from src.metrics.heterogeneity import (
    dataset_non_iid_summary,
    describe_segments,
    gini_coefficient,
    js_distance,
    js_divergence,
    quantity_skew_summary,
    speed_histogram,
    train_slots,
    wasserstein_1d,
)
from src.metrics.reliability import segment_reliability, server_quality_weights


ROOT = Path(__file__).resolve().parents[1]


class NonIidMetricsTests(unittest.TestCase):
    def test_quantity_skew_gini_and_summary(self):
        self.assertAlmostEqual(gini_coefficient([10, 10, 10, 10]), 0.0)
        skewed = quantity_skew_summary({'a': 10, 'b': 10, 'c': 10, 'd': 970})
        self.assertEqual(skewed['num_clients'], 4)
        self.assertGreater(skewed['gini'], 0.7)
        self.assertGreater(skewed['cv'], 1.5)
        self.assertAlmostEqual(skewed['top10_share'], 0.97)
        self.assertLess(skewed['effective_num_clients'], 1.2)

    def test_js_and_wasserstein_exact_properties(self):
        h1 = speed_histogram([5, 15, 25])
        h2 = speed_histogram([55, 65, 75])
        self.assertAlmostEqual(js_divergence(h1, h1), 0.0)
        self.assertAlmostEqual(js_distance(h1, h1), 0.0)
        self.assertAlmostEqual(js_divergence(h1, h2), 1.0)
        self.assertAlmostEqual(js_distance(h1, h2), 1.0)
        self.assertAlmostEqual(js_divergence(h1, h2), js_divergence(h2, h1))

        # Analytic 1D Wasserstein-1: shift by +10 km/h has W1 == 10.0
        self.assertAlmostEqual(wasserstein_1d([10, 20, 30], [20, 30, 40]), 10.0)
        self.assertAlmostEqual(wasserstein_1d([10, 20, 30], [10, 20, 30]), 0.0)
        # Weighted mixture: 50% at 0, 50% at 10 vs point mass at 0 -> W1 == 5.0
        self.assertAlmostEqual(
            wasserstein_1d([0.0], [0.0, 10.0], u_weights=[1.0], v_weights=[0.5, 0.5]),
            5.0,
        )

    def test_reliability_and_server_quality_weights(self):
        start = datetime(2026, 11, 6, 0, 0, tzinfo=timezone.utc)
        stop = start + timedelta(minutes=75)
        # Slots at 0, 15, 45 (gap of 1 at 30, missing 1 at 60)
        rows = [
            (start, start + timedelta(seconds=10), 30.0, 0.75, 0.9),
            (start + timedelta(minutes=15), start + timedelta(minutes=15, seconds=5), 32.0, 0.8, 0.8),
            (start + timedelta(minutes=45), start + timedelta(minutes=45, seconds=20), 28.0, 0.7, 1.0),
        ]
        rel = segment_reliability(rows, stop, 15)
        self.assertEqual(rel['train_slots'], 3)
        self.assertEqual(rel['expected_train_slots_since_first'], 5)
        self.assertAlmostEqual(rel['coverage_q'], 0.6)
        self.assertEqual(rel['largest_internal_gap_slots'], 1)
        self.assertEqual(rel['missing_slots_after_last'], 1)
        self.assertEqual(rel['longest_consecutive_run_slots'], 2)
        self.assertAlmostEqual(rel['mean_confidence'], 0.9)
        self.assertAlmostEqual(rel['reliability_score'], 0.54)

        # Constant positive q must match FedAvg exactly
        weights, fallback = server_quality_weights([10, 30, 60], [0.8, 0.8, 0.8])
        self.assertFalse(fallback)
        self.assertEqual(weights, [0.1, 0.3, 0.6])

        # Zero quality total falls back to FedAvg with fallback flag
        weights_fb, fallback_fb = server_quality_weights([10, 30], [0.0, 0.0])
        self.assertTrue(fallback_fb)
        self.assertEqual(weights_fb, [0.25, 0.75])

    def test_freshness_and_staleness(self):
        start = datetime(2026, 11, 6, 0, 0, tzinfo=timezone.utc)
        stop = start + timedelta(minutes=30)
        rows = [
            (start, start + timedelta(seconds=15), 25.0, 0.5, 0.9),
            (start + timedelta(minutes=15), start + timedelta(minutes=15, seconds=45), 27.0, 0.54, 0.95),
        ]
        fresh = data_freshness(rows, stop)
        self.assertAlmostEqual(fresh['data_age_minutes_at_train_cutoff'], 14.25)
        self.assertAlmostEqual(fresh['median_collection_lag_seconds'], 30.0)
        self.assertAlmostEqual(fresh['max_abs_collection_lag_seconds'], 45.0)

        self.assertEqual(update_staleness(5, 2), 3)
        self.assertAlmostEqual(staleness_weight(3, decay=0.5), 0.125)
        with self.assertRaises(ValueError):
            update_staleness(2, 5)

    def test_describe_segments_matches_archived_ditto_profiles(self):
        archived_path = ROOT / 'results/ditto_profiles_20261125_seed42/train_profiles.json'
        manifest_path = ROOT / 'results/cohort_main_20261124_seed42_verified/b/data_manifest.json'
        slots_path = ROOT / 'data/raw/research_20261124/audit/segment_slots.csv'
        if not (archived_path.exists() and manifest_path.exists() and slots_path.exists()):
            self.skipTest('Research snapshot artifacts not present')

        manifest = json.loads(manifest_path.read_text())
        archived = {row['segment_key']: row for row in json.loads(archived_path.read_text())}
        start = datetime.fromisoformat(manifest['target_range_utc'][0])
        stop = datetime.fromisoformat(manifest['cutoffs_utc'][0])
        clients = {row['segment_key']: row for row in manifest['clients']}

        grouped = train_slots(slots_path, clients, start, stop)
        profiles = describe_segments(grouped, start, stop, manifest['sample_minutes'], clients)
        self.assertEqual(set(profiles), set(archived))

        # Every archived scalar field matches numerically; new Non-IID metrics cover all 82 segments
        for key, old in archived.items():
            new = profiles[key]
            for field in (
                'train_windows', 'train_slots', 'expected_train_slots_since_first',
                'coverage_q', 'train_days', 'largest_internal_gap_slots',
                'missing_slots_after_last', 'data_age_minutes_at_train_cutoff',
                'median_abs_speed_change_kmh', 'p90_abs_speed_change_kmh',
                'heterogeneity_h', 'matched_peer_hours', 'shift_early_to_late_train',
            ):
                if old[field] is None:
                    self.assertIsNone(new[field], f'{key}.{field}')
                else:
                    self.assertTrue(math.isclose(old[field], new[field], rel_tol=1e-9, abs_tol=1e-9),
                                    f'{key}.{field}: {old[field]} vs {new[field]}')
            self.assertIsNotNone(new['speed_js_vs_pooled'])
            self.assertIsNotNone(new['speed_w1_vs_pooled_kmh'])
            self.assertIsNotNone(new['speed_w1_vs_equal_client_kmh'])
            self.assertIsNotNone(new['shift_speed_w1_halves_kmh'])
            self.assertIsNotNone(new['mean_confidence'])
            self.assertIsNotNone(new['reliability_score'])

        summary = dataset_non_iid_summary(profiles)
        self.assertEqual(summary['total_segments'], 82)
        self.assertEqual(summary['distribution_skew']['speed_w1_vs_pooled_kmh']['available_segments'], 82)
        self.assertEqual(summary['temporal_shift']['shift_speed_w1_halves_kmh']['available_segments'], 82)


if __name__ == '__main__':
    unittest.main()
