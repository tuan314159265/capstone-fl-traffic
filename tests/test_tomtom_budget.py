"""Account budgets and provider stop responses never rotate another key in."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from data.scripts.collect_tomtom import fetch_flow,TomTomAccessError
from infra.aws.run_snapshot import collect_group


class TomTomBudgetTests(unittest.TestCase):
    def test_http_access_errors_do_not_disclose_credentials(self):
        session=Mock()
        for status in (401,403,429):
            session.get.return_value=SimpleNamespace(status_code=status)
            with self.assertRaises(TomTomAccessError) as error:
                fetch_flow(session,'private-key',{'intersection_id':'p','latitude':10,'longitude':106})
            self.assertEqual(error.exception.status_code,status)
            self.assertNotIn('private-key',str(error.exception))

    def test_limit_pauses_and_other_groups_remain_independent(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'points.json').write_text(json.dumps([{'assigned_provider':'tomtom'}]*15))
            group={'id':'extra_1','key_env':'NEW_KEY','budget_env':'BUDGET',
                   'points':'points.json','budget_state':'counter.json'}
            env={'NEW_KEY':'private-key','BUDGET':'30'}
            with patch('infra.aws.run_snapshot.subprocess.run',return_value=SimpleNamespace(returncode=49)) as run:
                self.assertEqual(collect_group(root,root,group,env),49)
                state=json.loads((root/'counter.json').read_text())
                self.assertEqual(state['_paused']['http_status'],429)
                self.assertEqual(collect_group(root,root,group,env),0)
                self.assertEqual(run.call_count,1)
                other={**group,'id':'extra_2','budget_state':'other.json'}
                self.assertEqual(collect_group(root,root,other,env),49)
                self.assertEqual(run.call_count,2)

    def test_budget_blocks_before_request_and_keeps_usage(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'points.json').write_text(json.dumps([{'assigned_provider':'tomtom'}]*15))
            group={'id':'g','key_env':'KEY','budget_env':'CAP','points':'points.json','budget_state':'budget.json'}
            with patch('infra.aws.run_snapshot.subprocess.run',return_value=SimpleNamespace(returncode=0)) as run:
                env={'KEY':'private','CAP':'15'}
                self.assertEqual(collect_group(root,root,group,env),0)
                before=(root/'budget.json').read_text()
                self.assertEqual(collect_group(root,root,group,env),0)
                self.assertEqual((root/'budget.json').read_text(),before)
                self.assertEqual(run.call_count,1)


if __name__=='__main__':unittest.main()
