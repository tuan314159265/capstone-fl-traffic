"""Independent HERE quarter-hour watcher with durable reservation and expiry."""

import argparse
from datetime import datetime, timezone
try:
    import fcntl
except ImportError:
    class _FcntlDummy:
        LOCK_EX = 1
        LOCK_NB = 2
        @staticmethod
        def flock(fd, op): pass
    fcntl = _FcntlDummy()
import json
import os
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[2]


def atomic(path,value):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value)+'\n')
    tmp.chmod(0o600);tmp.replace(path)


def reserve(path,month,limit,day=None,daily_limit=None):
    state=json.loads(path.read_text()) if path.exists() else {}
    used=state.get(month,0)
    if state.get('_paused') or used>=limit:return False,used
    if day is not None:
        if daily_limit is None or daily_limit<=0:raise ValueError('Invalid daily request cap')
        # Existing deployments must seed today's count before enabling the daily
        # guard. Never silently reset a day with previous untracked requests.
        if used and '_daily_tracking_started_on' not in state:return False,used
        daily=state.setdefault('_daily',{})
        if daily.get(day,0)>=daily_limit:return False,used
        state.setdefault('_daily_tracking_started_on',day)
        daily[day]=daily.get(day,0)+1
    state[month]=used+1;atomic(path,state)
    return True,used+1


def pause_account(path,exit_code,now):
    if exit_code not in (41,43,49):return False
    state=json.loads(path.read_text())
    state['_paused']={'http_status':{41:401,43:403,49:429}[exit_code],
                      'since_utc':now.isoformat(),'reason':'manual_account_review_required'}
    atomic(path,state)
    return True


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state-dir',type=Path,default=Path('/var/lib/capstone-traffic/here'))
    args=parser.parse_args();state=args.state_dir
    state.mkdir(parents=True,exist_ok=True)
    if (state/'disabled.json').exists():
        print('here_watcher=disabled_by_user');return 0
    config=json.loads((ROOT/'infra/aws/here_watcher.json').read_text())
    now=datetime.now(timezone.utc)
    def status(**values):
        atomic(state/'status.json',{'updated_at':now.isoformat(),**values})
    if now>=datetime.fromisoformat(config['collection_end_utc']):
        status(status='expired');print('here_watcher=expired');return 0
    credentials={}
    for raw in (ROOT/'.env').read_text().splitlines():
        if '=' in raw and not raw.lstrip().startswith('#'):
            name,value=raw.split('=',1)
            if name.strip() in ('HERE_API','HERE_MONTHLY_REQUEST_CAP','HERE_DAILY_REQUEST_CAP'):
                credentials[name.strip()]=value.strip().strip("\"'")
    key=os.environ.get('HERE_API') or credentials.get('HERE_API')
    if not key:
        status(status='missing_credential');print('here_watcher=missing_credential');return 1
    limit=min(int(os.environ.get('HERE_MONTHLY_REQUEST_CAP') or credentials.get('HERE_MONTHLY_REQUEST_CAP') or config['monthly_request_cap']),config['monthly_request_cap'])
    daily_limit=min(int(os.environ.get('HERE_DAILY_REQUEST_CAP') or credentials.get('HERE_DAILY_REQUEST_CAP') or config['daily_request_cap']),config['daily_request_cap'])
    if limit<=0 or daily_limit<=0:raise ValueError('Invalid HERE request caps')
    areas=json.loads((ROOT/config['areas_file']).read_text())
    slot=datetime.fromtimestamp(int(now.timestamp())//900*900,timezone.utc).isoformat()
    with (state/'watcher.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            print('here_watcher=already_running');return 0
        budget_path=state/'request-budget.json'
        budget=json.loads(budget_path.read_text()) if budget_path.exists() else {}
        if budget.get('_paused'):
            status(status='account_paused',pause=budget['_paused'],monthly_request_cap=limit,daily_request_cap=daily_limit)
            print('here_watcher=account_paused');return 0
        failed=False;outcomes=[];paused=False;blocked=False
        for area in areas:
            receipt=state/(area['id']+'-last-slot.json')
            previous=json.loads(receipt.read_text()) if receipt.exists() else {}
            if previous.get('slot')==slot:
                outcomes.append({'area':area['id'],'status':'already_attempted_slot'});continue
            allowed,used=reserve(budget_path,now.strftime('%Y-%m'),limit,now.strftime('%Y-%m-%d'),daily_limit)
            if not allowed:
                current=json.loads(budget_path.read_text()) if budget_path.exists() else {}
                reason=('monthly_budget_reached' if used>=limit else 'daily_counter_uninitialized'
                        if used and '_daily_tracking_started_on' not in current else 'daily_budget_reached')
                outcomes.append({'area':area['id'],'status':reason});blocked=True;continue
            # Reserve once per slot even if the process dies after the HTTP request.
            # This watcher deliberately retries next slot, not in a tight loop.
            atomic(receipt,{'slot':slot,'reserved_requests':used})
            environment={**os.environ,'HERE_API':key}
            try:
                result=subprocess.run(['docker','compose','-f','docker-compose.yml',
                    '-f','infra/aws/compose.here.yml','--profile','here','run','--rm',
                    '--no-deps','here_collector','--area',area['id'],'--slot',slot],
                    cwd=ROOT,env=environment,check=False,timeout=100)
                code=result.returncode
            except subprocess.TimeoutExpired:
                subprocess.run(['docker','rm','-f','capstone-here-collector'],
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)
                code=124
            failed=failed or code!=0
            outcomes.append({'area':area['id'],'exit_code':code,'reserved_requests':used})
            if pause_account(budget_path,code,now):paused=True;break
        outcome='account_paused' if paused else 'failed' if failed else 'budget_reached' if blocked else 'completed'
        current=json.loads(budget_path.read_text()) if budget_path.exists() else {}
        status(status=outcome,slot=slot,areas=outcomes,monthly_request_cap=limit,
               daily_request_cap=daily_limit,daily_reserved=current.get('_daily',{}).get(now.strftime('%Y-%m-%d'),0),
               collection_end_utc=config['collection_end_utc'])
        print(json.dumps({'here_watcher':outcome,'areas':outcomes}),flush=True)
        return int(failed)


if __name__=='__main__':
    raise SystemExit(main())
