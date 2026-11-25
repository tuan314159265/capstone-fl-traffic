"""Data integrity checks for the real-data forecasting split (stdlib only)."""
import csv
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from src.data.traffic import comparison_split, prepare

class TrafficWindows(unittest.TestCase):
    def test_segment_dedup_and_global_target_split(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'snapshot.csv'
            rows=[]
            origin=round(datetime(2026,1,1,tzinfo=timezone.utc).timestamp()/900)
            for segment in ['a','b']:
                for index in range(19):
                    row={'segment_key':segment,'collected_at':datetime.fromtimestamp((origin+index)*900,timezone.utc).isoformat(),
                         'current_speed_kmh':20+index,'confidence':.9}
                    rows.extend([row,row.copy()])
            # Discontinuous series must not be interpolated to eligible windows.
            rows.extend([dict(row,segment_key='gap') for row in rows if int(datetime.fromisoformat(row['collected_at']).timestamp()/900)%2==0])
            rows.append(dict(rows[0], confidence=.2))
            rows.append(dict(rows[0], collected_at='2026-01-01T00:05:00+00:00'))
            with path.open('w') as handle:
                writer=csv.DictWriter(handle,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
            clients,manifest=prepare(str(path))
            self.assertEqual(len(clients),2)
            self.assertGreater(manifest['rejected']['duplicate_segment_slot'],0)
            self.assertEqual(manifest['rejected']['invalid_speed_or_confidence'],1)
            self.assertEqual(manifest['rejected']['off_grid_or_future'],1)
            self.assertEqual(len(manifest['excluded_clients']),1)
            for client in clients:
                self.assertEqual({k:len(v) for k,v in client['partitions'].items()},{'train':6,'validation':2,'test':3})
                target_sets=[{t for _,_,ts in client['partitions'][k] for t in ts} for k in ['train','validation','test']]
                self.assertLess(max(target_sets[0]),min(target_sets[1]))
                self.assertLess(max(target_sets[1]),min(target_sets[2]))
                for partition in client['partitions'].values():
                    for x,y,targets in partition:
                        self.assertEqual(len(x),8)
                        self.assertAlmostEqual(y[0]-x[-1][0],1/100)

            target_slots = (origin + 8, origin + 19)
            research_clients, research_manifest = prepare(str(path), target_slots=target_slots)
            self.assertEqual(len(research_clients), 2)
            self.assertEqual(len(research_manifest['cutoffs_utc']), 3)
            self.assertNotIn('test_targets_from', research_manifest)
            self.assertEqual(comparison_split({'dataset': {'target_slots': target_slots}}), 'validation')
            for client in research_clients:
                partitions = client['partitions']
                self.assertEqual({name: len(windows) for name, windows in partitions.items()},
                                 {'train': 5, 'validation': 2, 'test_local_aux': 1, 'test_final': 3})
                first_final_target = partitions['test_final'][0][2][0]
                self.assertEqual(first_final_target, origin + 16)

    def test_cohort_includes_early_client_with_empty_final_partition(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'snapshot.csv'
            cohort_path = Path(temp) / 'cohorts.csv'
            origin = 1990000
            with path.open('w') as handle:
                writer = csv.DictWriter(handle, fieldnames=['segment_key', 'collected_at', 'current_speed_kmh', 'confidence'])
                writer.writeheader()
                for key, length in [('a', 40), ('b', 40), ('c', 24)]:
                    for step in range(length):
                        writer.writerow({'segment_key': key,
                                         'collected_at': datetime.fromtimestamp((origin + step) * 900, timezone.utc).isoformat(),
                                         'current_speed_kmh': 30, 'confidence': .9})
            cohort_path.write_text('segment_key,train_a,train_b,evaluate_common\na,1,1,1\nb,1,1,1\nc,0,1,0\n')
            common = dict(target_slots=(origin + 8, origin + 40), cohort_path=str(cohort_path))
            a, ma = prepare(str(path), cohort_branch='a', **common)
            b, mb = prepare(str(path), cohort_branch='b', **common)
            self.assertEqual([c['segment_key'] for c in a], ['a', 'b'])
            self.assertEqual([c['segment_key'] for c in b], ['a', 'b', 'c'])
            self.assertEqual(a, b[:2])
            self.assertEqual(mb['evaluation_client_ids'], [0, 1])
            self.assertEqual(b[2]['partitions']['test_final'], [])
            self.assertIsNone(mb['clients'][2]['target_ranges']['test_final'])
            self.assertEqual(ma['cohort_sha256'], mb['cohort_sha256'])

if __name__=='__main__': unittest.main()
