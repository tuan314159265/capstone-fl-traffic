import csv
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from experiments.run_ditto_profiles import choose_lambda, differences, train_slots


class DittoProfileTests(unittest.TestCase):
    def test_cutoff_filters_future_slots_and_late_collection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'slots.csv'
            with path.open('w', newline='') as handle:
                writer = csv.writer(handle)
                writer.writerow(['segment_key', 'slot_utc', 'collected_at',
                                 'current_speed_kmh', 'free_flow_speed_kmh'])
                writer.writerow(['a', '2026-11-06T03:00:00+00:00', '2026-11-06T03:00:01+00:00', 20, 40])
                writer.writerow(['a', '2026-11-06T03:15:00+00:00', '2026-11-06T03:30:00+00:00', 30, 40])
                writer.writerow(['a', '2026-11-06T03:30:00+00:00', '2026-11-06T03:29:59+00:00', 40, 40])
            start = datetime(2026, 11, 6, tzinfo=timezone.utc)
            stop = start.replace(hour=3, minute=30)
            grouped = train_slots(path, ['a'], start, stop)
            self.assertEqual([row[3] for row in grouped['a']], [0.5])

    def test_profile_excludes_itself_and_falls_back_if_peer_support_is_low(self):
        profiles = {key: {hour: value for hour in range(6)} for key, value in
                    [('a', 0.1), ('b', 0.4), ('c', 0.6), ('d', 0.9)]}
        profiles['sparse'] = {}
        distances = differences(profiles)
        self.assertAlmostEqual(distances['a'][0], .5)
        self.assertEqual(distances['sparse'], (None, 0))
        result = {key: {'heterogeneity_h': value} for key, value in
                  [('a', .5), ('b', .2), ('c', .3), ('d', .4), ('sparse', None)]}
        choose_lambda(result)
        self.assertEqual(result['sparse']['selected_lambda'], .1)
        self.assertEqual(result['a']['selected_lambda'], .01)
        self.assertEqual(result['b']['selected_lambda'], 1.0)


if __name__ == '__main__':
    unittest.main()
