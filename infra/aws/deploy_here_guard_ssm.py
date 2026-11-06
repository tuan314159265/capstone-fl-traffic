"""Install bounded HERE watcher requests, preserving history and durable usage."""
import base64
from datetime import datetime,timezone
import hashlib
import io
import json
from pathlib import Path
import tarfile

from deploy_flow_group_ssm import ssm,py

ROOT=Path(__file__).resolve().parents[2]


def main():
    work='/var/lib/capstone-traffic/deploy-here-guard-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    files=['data/scripts/collect_here.py','infra/aws/run_here_snapshot.py','infra/aws/here_watcher.json']
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w:gz') as archive:
        for name in files+['tests/test_here_watcher.py']:archive.add(ROOT/name,arcname=name)
    content=stream.getvalue();encoded=base64.b64encode(content).decode()
    ssm([f'install -d -m 755 {work}'],'Prepare HERE daily and monthly guard')
    for i in range(0,len(encoded),3500):
        ssm([py(f"from pathlib import Path; Path('{work}/part_{i:06d}').write_text('{encoded[i:i+3500]}')")],
            'Upload HERE guard '+str(i//3500+1))
    source=r'''
import base64,datetime,fcntl,hashlib,json,os,pathlib,shutil,subprocess,tarfile,time
root=pathlib.Path('/opt/capstone-traffic');state=pathlib.Path('/var/lib/capstone-traffic/here');work=pathlib.Path(__WORK__)
raw=base64.b64decode(''.join(p.read_text() for p in sorted(work.glob('part_*'))))
assert hashlib.sha256(raw).hexdigest()==__SHA__
(work/'source.tar.gz').write_bytes(raw)
with tarfile.open(work/'source.tar.gz') as archive:archive.extractall(work/'source',filter='data')
subprocess.run(['systemctl','stop','capstone-here.timer'],check=True)
try:
    with (state/'watcher.lock').open('a') as lock:
        deadline=time.monotonic()+240
        while True:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);break
            except BlockingIOError:
                if time.monotonic()>deadline:raise TimeoutError('HERE watcher still running')
                time.sleep(1)
        for name in __FILES__:
            backup=work/'backup'/name;backup.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(root/name,backup);shutil.copy2(work/'source'/name,root/name)
        now=datetime.datetime.now(datetime.timezone.utc);month=now.strftime('%Y-%m');day=now.strftime('%Y-%m-%d')
        query="""SELECT json_build_object('month_runs',count(*) FILTER (WHERE collected_at>=date_trunc('month',now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'),
          'today_runs',count(*) FILTER (WHERE collected_at>=date_trunc('day',now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC')) FROM here_ingestion_runs"""
        counts=json.loads(subprocess.check_output(['docker','exec','capstone-traffic-db','psql','-X','-q','-t','-A','-v','ON_ERROR_STOP=1','-U','traffic_dashboard','-d','capstone_traffic','-c',query],text=True))
        budget_path=state/'request-budget.json';before=json.loads(budget_path.read_text())
        shutil.copy2(budget_path,work/'backup/request-budget.json')
        budget=json.loads(json.dumps(before));used=budget.get(month,0)
        if counts['month_runs']>used:raise RuntimeError('DB records exceed monthly attempts; reconcile before deployment')
        # Assign all attempts absent from the DB (including old probes or failed
        # writes) to today conservatively, rather than silently dropping them.
        seed=min(used,counts['today_runs']+max(0,used-counts['month_runs']))
        budget.setdefault('_daily',{})[day]=max(budget.get('_daily',{}).get(day,0),seed)
        budget.setdefault('_daily_tracking_started_on',day)
        budget['_daily_seed_audit']={'at':now.isoformat(),'db_today_runs':counts['today_runs'],
            'db_month_runs':counts['month_runs'],'monthly_attempts':used,'conservative_today_count':budget['_daily'][day]}
        assert all(budget.get(k)==v for k,v in before.items() if not k.startswith('_'))
        temporary=budget_path.with_suffix('.tmp');temporary.write_text(json.dumps(budget)+'\n');temporary.chmod(0o600);temporary.replace(budget_path)
        env=root/'.env';stat=env.stat();shutil.copy2(env,work/'backup/env.private');(work/'backup/env.private').chmod(0o600)
        values={'HERE_MONTHLY_REQUEST_CAP':'3000','HERE_DAILY_REQUEST_CAP':'100'}
        lines=[line for line in env.read_text().splitlines() if line.split('=',1)[0].strip() not in values]
        lines.extend(k+'='+v for k,v in values.items())
        temporary=env.with_suffix('.guard-tmp');temporary.write_text('\n'.join(lines)+'\n');temporary.chmod(stat.st_mode&0o777);os.chown(temporary,stat.st_uid,stat.st_gid);temporary.replace(env)
        compose=['docker','compose','-f','docker-compose.yml','-f','infra/aws/compose.here.yml','--profile','here']
        with (work/'build.log').open('w') as log:
            result=subprocess.run(compose+['build','here_collector'],cwd=root,stdout=log,stderr=log)
        if result.returncode:raise RuntimeError('HERE image build failed; inspect private deployment log')
        test_code="import sys,unittest;sys.path.insert(0,'/validation');suite=unittest.defaultTestLoader.discover('/validation/tests','test_here_watcher.py');r=unittest.TextTestRunner().run(suite);raise SystemExit(not r.wasSuccessful())"
        result=subprocess.run(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL',
            '--security-opt','no-new-privileges','--tmpfs','/tmp:size=16m','--volume',str(work/'source')+':/validation:ro',
            '--entrypoint','python','capstone-here-collector:latest','-c',test_code],capture_output=True,text=True,timeout=60)
        if result.returncode:
            print(result.stderr[-1800:]);raise RuntimeError('HERE image guard tests failed')
        config=json.loads((root/'infra/aws/here_watcher.json').read_text())
        receipt={'as_of_utc':now.isoformat(),'monthly_cap':config['monthly_request_cap'],'daily_cap':config['daily_request_cap'],
            'monthly_attempts_preserved':used,'daily_seed':budget['_daily'][day],
            'http_401_403_429':'pause_until_manual_review','tests_in_image':8,'new_api_calls':0,
            'expiry_preserved':config['collection_end_utc']}
        (work/'verification.json').write_text(json.dumps(receipt,indent=2)+'\n')
        print('RESULT_JSON='+json.dumps(receipt))
finally:subprocess.run(['systemctl','start','capstone-here.timer'],check=True)
print('HERE timer='+subprocess.check_output(['systemctl','is-active','capstone-here.timer'],text=True).strip())
print('TomTom timer='+subprocess.check_output(['systemctl','is-active','capstone-collector.timer'],text=True).strip())
'''
    source=source.replace('__WORK__',repr(work)).replace('__SHA__',repr(hashlib.sha256(content).hexdigest())).replace('__FILES__',repr(files))
    output=ssm([py(source)],'Install HERE guard and seed usage without additional requests',timeout=600)
    print(output)
    result=json.loads(output.split('RESULT_JSON=',1)[1].splitlines()[0])
    (ROOT/'infra/aws/.state/here-guard-deployment.json').write_text(json.dumps({'remote_work':work,**result},indent=2)+'\n')


if __name__=='__main__':main()
