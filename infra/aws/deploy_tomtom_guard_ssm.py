"""Install per-account stop handling; preserve counters, keys, and watcher cadence."""
import base64
from datetime import datetime,timezone
import hashlib
import io
from pathlib import Path
import tarfile

from deploy_flow_group_ssm import ssm,py

ROOT=Path(__file__).resolve().parents[2]


def main():
    work='/var/lib/capstone-traffic/deploy-tomtom-guard-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    files=['data/scripts/collect_tomtom.py','infra/aws/run_snapshot.py']
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w:gz') as archive:
        for name in files:archive.add(ROOT/name,arcname=name)
    content=stream.getvalue();encoded=base64.b64encode(content).decode()
    ssm([f'install -d -m 755 {work}'],'Prepare TomTom stop guard')
    for i in range(0,len(encoded),3500):
        ssm([py(f"from pathlib import Path; Path('{work}/part_{i:06d}').write_text('{encoded[i:i+3500]}')")],
            'Upload TomTom stop guard '+str(i//3500+1))
    source=r'''
import base64,fcntl,hashlib,json,pathlib,shutil,subprocess,tarfile,time
root=pathlib.Path('/opt/capstone-traffic');state=pathlib.Path('/var/lib/capstone-traffic');work=pathlib.Path(__WORK__)
raw=base64.b64decode(''.join(p.read_text() for p in sorted(work.glob('part_*'))))
assert hashlib.sha256(raw).hexdigest()==__SHA__
(work/'source.tar.gz').write_bytes(raw)
with tarfile.open(work/'source.tar.gz') as archive:archive.extractall(work/'source',filter='data')
groups=json.loads((root/'infra/aws/collection_groups.json').read_text())['groups']
def counters():return {g['id']:hashlib.sha256((state/g['budget_state']).read_bytes()).hexdigest() for g in groups}
subprocess.run(['systemctl','stop','capstone-collector.timer'],check=True)
try:
    with (state/'collection.lock').open('a') as lock:
        deadline=time.monotonic()+240
        while True:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);break
            except BlockingIOError:
                if time.monotonic()>deadline:raise TimeoutError('Snapshot still running')
                time.sleep(1)
        before=counters()
        for name in __FILES__:
            backup=work/'backup'/name;backup.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(root/name,backup);shutil.copy2(work/'source'/name,root/name)
            compile((root/name).read_text(),name,'exec')
        with (work/'build.log').open('w') as log:
            result=subprocess.run(['docker','compose','-f','docker-compose.yml','-f','infra/aws/compose.cloud.yml','--profile','collect','build','collector'],cwd=root,stdout=log,stderr=log)
        if result.returncode:
            for name in __FILES__:shutil.copy2(work/'backup'/name,root/name)
            raise RuntimeError('Collector build failed; source restored')
        assert before==counters(),'Unexpected budget mutation'
        print(json.dumps({'counters_preserved':True,'groups':len(groups),'http_401_403_429':'pause_until_manual_review','monthly_cap':'unchanged','new_api_calls':0}))
finally:subprocess.run(['systemctl','start','capstone-collector.timer'],check=True)
print('TomTom timer='+subprocess.check_output(['systemctl','is-active','capstone-collector.timer'],text=True).strip())
print('HERE timer='+subprocess.check_output(['systemctl','is-active','capstone-here.timer'],text=True).strip())
'''
    source=source.replace('__WORK__',repr(work)).replace('__SHA__',repr(hashlib.sha256(content).hexdigest())).replace('__FILES__',repr(files))
    print(ssm([py(source)],'Install TomTom stop guard without resetting counters',timeout=600))


if __name__=='__main__':main()
