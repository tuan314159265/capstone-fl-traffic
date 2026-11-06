"""Deploy an independent HERE watcher using encrypted key transfer over SSM."""

import base64
from datetime import datetime,timezone
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile

from deploy_flow_group_ssm import ssm,py

ROOT=Path(__file__).resolve().parents[2]


def main():
    os.umask(0o077)
    values={}
    for raw in (ROOT/'.env').read_text().splitlines():
        line=raw.strip()
        if line and not line.startswith('#') and '=' in line:
            name,value=line.split('=',1)
            values[name.removeprefix('export ').strip()]=value.strip().strip("\"'")
    key=values.get('HERE_API') or values.get('HERE_API_KEY')
    if not key:raise SystemExit('HERE_API is missing')
    work='/var/lib/capstone-traffic/deploy-here-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    public=ssm([f'install -d -m 700 {work}',
        'df -h /var/lib/docker',
        f'openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out {work}/transfer.pem 2>/dev/null',
        f'openssl pkey -in {work}/transfer.pem -pubout'],'Prepare HERE watcher encrypted transfer')
    public=public[public.index('-----BEGIN PUBLIC KEY-----'):public.index('-----END PUBLIC KEY-----')+len('-----END PUBLIC KEY-----')]
    path=ROOT/'infra/aws/.state/here-transfer-public.pem';path.write_text(public+'\n')
    encrypted=subprocess.run(['openssl','pkeyutl','-encrypt','-pubin','-inkey',str(path),
        '-pkeyopt','rsa_padding_mode:oaep','-pkeyopt','rsa_oaep_md:sha256'],
        input=key.encode(),capture_output=True,check=True).stdout
    files=['data/scripts/collect_here.py','data/here_areas.json','database/init/002_here_watcher.sql',
           'infra/aws/Dockerfile.here','infra/aws/compose.here.yml','infra/aws/here_watcher.json',
           'infra/aws/run_here_snapshot.py','infra/aws/capstone-here.service','infra/aws/capstone-here.timer',
           'infra/aws/capstone-expiry.service']
    content=io.BytesIO()
    with tarfile.open(fileobj=content,mode='w:gz') as archive:
        for name in files:archive.add(ROOT/name,arcname=name)
    encoded=base64.b64encode(content.getvalue()).decode()
    chunks=[encoded[i:i+3500] for i in range(0,len(encoded),3500)]
    # One SSM batch of append commands; all content is public source/config.
    commands=[]
    for i,chunk in enumerate(chunks):
        commands.append(py(f"from pathlib import Path; p=Path('{work}/code.b64'); p.open('{'w' if i==0 else 'a'}').write('{chunk}')"))
    ssm(commands,'Upload HERE watcher code')
    source=r'''
import base64,json,os,pathlib,subprocess,tarfile,time
root=pathlib.Path('/opt/capstone-traffic');work=pathlib.Path(__WORK__)
run=lambda args,**kw:subprocess.run(args,check=True,**kw)
# The service may not exist on first installation; a timer stop is safe and idempotent.
subprocess.run(['systemctl','stop','capstone-here.timer'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
deadline=time.monotonic()+150
while subprocess.run(['systemctl','show','capstone-here.service','-p','ActiveState','--value'],
                     capture_output=True,text=True).stdout.strip() in ('active','activating'):
    if time.monotonic()>deadline:raise TimeoutError('HERE watcher is still active')
    time.sleep(2)
(work/'code.tar.gz').write_bytes(base64.b64decode((work/'code.b64').read_text()))
with tarfile.open(work/'code.tar.gz') as archive:archive.extractall(root,filter='data')
secret=subprocess.run(['openssl','pkeyutl','-decrypt','-inkey',str(work/'transfer.pem'),
    '-pkeyopt','rsa_padding_mode:oaep','-pkeyopt','rsa_oaep_md:sha256'],
    input=base64.b64decode(__CIPHER__),capture_output=True,check=True).stdout.decode()
env=root/'.env';stat=env.stat()
replacements={'HERE_API':secret,'HERE_MONTHLY_REQUEST_CAP':__CAP__}
lines=[line for line in env.read_text().splitlines() if line.split('=',1)[0].strip() not in replacements]
lines.extend(k+'='+v for k,v in replacements.items())
tmp=env.with_suffix('.here-tmp');tmp.write_text('\n'.join(lines)+'\n');tmp.chmod(0o600)
os.chown(tmp,stat.st_uid,stat.st_gid);tmp.replace(env)
del secret,replacements,lines
(work/'transfer.pem').unlink()
state=pathlib.Path('/var/lib/capstone-traffic/here');state.mkdir(mode=0o700,exist_ok=True)
raw=state/'raw';raw.mkdir(exist_ok=True);os.chown(raw,10001,10001);raw.chmod(0o700)
budget=state/'request-budget.json';current=json.loads(budget.read_text()) if budget.exists() else {}
# Account once for the successful pre-watcher API probe made on November 3.
receipt='here_probe_20261103T032443Z'
if receipt not in current.get('_seed_receipts',[]):
    current['2026-11']=current.get('2026-11',0)+1
    current.setdefault('_seed_receipts',[]).append(receipt)
    tmp=budget.with_suffix('.tmp');tmp.write_text(json.dumps(current)+'\n');tmp.chmod(0o600);tmp.replace(budget)
with (root/'database/init/002_here_watcher.sql').open('rb') as sql:
    run(['docker','exec','-i','capstone-traffic-db','psql','-X','-q','-v','ON_ERROR_STOP=1',
         '-U','capstone','-d','capstone_traffic'],stdin=sql)
compose=['docker','compose','-f','docker-compose.yml','-f','infra/aws/compose.here.yml','--profile','here']
with (work/'build.log').open('w') as log:
    run(compose+['build','here_collector'],cwd=root,stdout=log,stderr=subprocess.STDOUT,timeout=360)
for name in ('capstone-here.service','capstone-here.timer','capstone-expiry.service'):
    run(['install','-m','644',str(root/'infra/aws'/name),'/etc/systemd/system/'+name])
run(['systemctl','daemon-reload'])
run(['systemctl','start','capstone-here.service'],timeout=125)
run(['systemctl','enable','--now','capstone-here.timer'])
print('here_timer='+subprocess.check_output(['systemctl','is-active','capstone-here.timer'],text=True).strip())
print('tomtom_timer='+subprocess.check_output(['systemctl','is-active','capstone-collector.timer'],text=True).strip())
print('next_here_utc='+subprocess.check_output(['systemctl','show','capstone-here.timer','-p','NextElapseUSecRealtime','--value'],text=True).strip())
sql="""SELECT json_build_object('runs',(SELECT count(*) FROM here_ingestion_runs),
 'observations',(SELECT count(*) FROM here_flow_observations),'segments',(SELECT count(*) FROM here_flow_segments),
 'real_time',(SELECT count(*) FROM here_flow_observations WHERE data_basis='real_time'),
 'historical',(SELECT count(*) FROM here_flow_observations WHERE data_basis='historical'),
 'latest_run',(SELECT row_to_json(r) FROM (SELECT run_id,area_id,status,source_updated_at,collected_at,
    inserted_records,rejected_records FROM here_ingestion_runs ORDER BY collected_at DESC LIMIT 1) r))"""
query=lambda text:subprocess.check_output(['docker','exec','capstone-traffic-db','psql','-X','-q','-t','-A',
    '-v','ON_ERROR_STOP=1','-U','capstone','-d','capstone_traffic','-c',text],text=True).strip()
print(query(sql))
stored=sorted(raw.glob('*.stored.json.gz'))
if not stored:raise RuntimeError('No durable raw batch after first collection')
before=query('SELECT count(*) FROM here_flow_observations')
run(compose+['run','--rm','--no-deps','here_collector','--replay','/raw/'+stored[-1].name],cwd=root,timeout=90)
after=query('SELECT count(*) FROM here_flow_observations')
if before!=after:raise RuntimeError('Replay duplicated observations')
print('replay_idempotency=passed')
print('status='+str(json.loads((state/'status.json').read_text())))
'''
    source=source.replace('__WORK__',repr(work)).replace('__CIPHER__',repr(base64.b64encode(encrypted).decode())).replace('__CAP__',repr(values.get('HERE_MONTHLY_REQUEST_CAP','3200')))
    compile(source,'remote-here-watcher','exec')
    print(ssm([py(source)],'Deploy HERE watcher and verify replay',timeout=900),flush=True)


if __name__=='__main__':main()
