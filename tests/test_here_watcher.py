"""Check provider semantics and quota guarantees without network/credentials."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from data.scripts.collect_here import normalize,timestamp,response_exit_code
from infra.aws.run_here_snapshot import reserve,pause_account
from infra.aws import run_here_snapshot as watcher
from datetime import datetime,timezone


class HereWatcherTests(unittest.TestCase):
    def row(self):
        return {'location':{'shape':{'links':[
            {'points':[{'lat':10.77,'lng':106.69},{'lat':10.78,'lng':106.69}]},
            {'points':[{'lat':10.79,'lng':106.69},{'lat':10.80,'lng':106.69}]}]}},
            'currentFlow':{'speed':10,'freeFlow':20,'confidence':.7,'jamFactor':3}}

    def test_provider_units_and_historical_boundary(self):
        row=self.row();result=normalize(row)
        self.assertEqual(result['current_speed_kmh'],36)
        self.assertEqual(result['free_flow_speed_kmh'],72)
        self.assertEqual(result['data_basis'],'historical')
        for value,expected in ((.71,'real_time'),(.5,'speed_limit'),(0,'unknown')):
            row['currentFlow']['confidence']=value
            self.assertEqual(normalize(row)['data_basis'],expected)

    def test_disconnected_links_are_not_joined_and_direction_is_preserved(self):
        row=self.row();before=normalize(row)
        self.assertEqual(len(before['geometry']['coordinates']),2)
        reverse=deepcopy(row)
        reverse['location']['shape']['links'].reverse()
        for link in reverse['location']['shape']['links']:link['points'].reverse()
        self.assertNotEqual(before['segment_key'],normalize(reverse)['segment_key'])
        row['currentFlow']['speed']=9
        self.assertEqual(before['segment_key'],normalize(row)['segment_key'])
        self.assertNotEqual(before['item_sha256'],normalize(row)['item_sha256'])

    def test_bad_values_and_unknown_timestamp_rejected(self):
        for field,value in (('confidence',1.01),('speed',-1),('jamFactor',11)):
            row=self.row();row['currentFlow'][field]=value
            with self.assertRaises(ValueError):normalize(row)
        for value in (None,123,'2026-11-03T10:00:00'):
            with self.assertRaises(ValueError):timestamp(value)

    def test_budget_persists_and_month_boundary_keeps_previous_usage(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'budget.json'
            self.assertEqual(reserve(path,'2026-11',2),(True,1))
            self.assertEqual(reserve(path,'2026-11',2),(True,2))
            self.assertEqual(reserve(path,'2026-11',2),(False,2))
            self.assertEqual(reserve(path,'2026-12',2),(True,1))
            self.assertEqual(json.loads(path.read_text())['2026-11'],2)

    def test_daily_cap_and_midnight_keep_monthly_usage(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'budget.json'
            self.assertEqual(reserve(path,'2026-11',10,'2026-11-05',2),(True,1))
            self.assertEqual(reserve(path,'2026-11',10,'2026-11-05',2),(True,2))
            before=path.read_text()
            self.assertEqual(reserve(path,'2026-11',10,'2026-11-05',2),(False,2))
            self.assertEqual(path.read_text(),before)
            self.assertEqual(reserve(path,'2026-11',10,'2026-11-06',2),(True,3))
            self.assertEqual(json.loads(path.read_text())['_daily']['2026-11-05'],2)

    def test_existing_unseeded_day_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'budget.json';path.write_text('{"2026-11":199}')
            self.assertEqual(reserve(path,'2026-11',3000,'2026-11-05',100),(False,199))
            self.assertEqual(json.loads(path.read_text()),{'2026-11':199})

    def test_access_error_pauses_account_across_month_boundary(self):
        for http,code in ((401,41),(403,43),(429,49)):
            self.assertEqual(response_exit_code({'http_status':http}),code)
            with tempfile.TemporaryDirectory() as folder:
                path=Path(folder)/'budget.json'
                self.assertEqual(reserve(path,'2026-11',3000,'2026-11-05',100),(True,1))
                self.assertTrue(pause_account(path,code,datetime.now(timezone.utc)))
                self.assertEqual(json.loads(path.read_text())['_paused']['http_status'],http)
                self.assertEqual(reserve(path,'2026-11',3000,'2026-11-05',100),(False,1))
                self.assertEqual(reserve(path,'2026-12',3000,'2026-12-01',100),(False,0))
        self.assertIsNone(response_exit_code({'http_status':200}))
        self.assertIsNone(response_exit_code({'http_status':503}))

    def test_watcher_stops_all_areas_after_429_and_does_not_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'infra/aws').mkdir(parents=True)
            (root/'.env').write_text('HERE_API=testing-key\n')
            (root/'areas.json').write_text(json.dumps([{'id':'a'},{'id':'b'}]))
            (root/'infra/aws/here_watcher.json').write_text(json.dumps({
                'monthly_request_cap':3000,'daily_request_cap':100,
                'areas_file':'areas.json','collection_end_utc':'2999-01-01T00:00:00+00:00'}))
            with patch.object(watcher,'ROOT',root),patch('sys.argv',['watcher','--state-dir',str(root/'state')]),patch.dict(
                'os.environ',{'HERE_API':'testing-key','HERE_MONTHLY_REQUEST_CAP':'999999','HERE_DAILY_REQUEST_CAP':'999999'}),patch.object(
                    watcher.subprocess,'run',return_value=SimpleNamespace(returncode=49)) as run:
                self.assertEqual(watcher.main(),1)
                self.assertEqual(run.call_count,1)
                self.assertEqual(watcher.main(),0)
                self.assertEqual(run.call_count,1)
            state=json.loads((root/'state/request-budget.json').read_text())
            status=json.loads((root/'state/status.json').read_text())
            self.assertEqual(state['_paused']['http_status'],429)
            self.assertEqual(status['status'],'account_paused')
            self.assertEqual(status['monthly_request_cap'],3000)
            self.assertEqual(status['daily_request_cap'],100)

    def test_user_disable_stops_before_loading_credentials_or_reserving(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'disabled.json').write_text('{"reason":"user_requested_stop"}')
            budget=root/'request-budget.json';budget.write_text('{"2026-11":199}')
            with patch.object(watcher,'ROOT',root/'missing-app'),patch('sys.argv',['watcher','--state-dir',str(root)]),patch.object(watcher.subprocess,'run') as run:
                self.assertEqual(watcher.main(),0)
                run.assert_not_called()
            self.assertEqual(json.loads(budget.read_text()),{'2026-11':199})


if __name__=='__main__':unittest.main()
