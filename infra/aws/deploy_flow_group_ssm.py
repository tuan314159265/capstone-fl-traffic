"""Add the third collector group over SSM; transfer its key only as RSA ciphertext."""

import base64
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import tarfile
import time

ROOT = Path(__file__).resolve().parents[2]
INSTANCE = 'i-0b8aa823ebd3c885e'
REGION = 'ap-southeast-2'


def aws(*args):
    result = subprocess.run(['aws', *args, '--region', REGION, '--output', 'json'],
                            capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError('AWS command failed: '+args[0]+' '+args[1])
    return json.loads(result.stdout)


def ssm(commands, label, timeout=600):
    result=aws('ssm','send-command','--cli-input-json',json.dumps({
        'DocumentName':'AWS-RunShellScript','InstanceIds':[INSTANCE],
        'Comment':label,'Parameters':{'commands':['set -eu',*commands],
                                     'executionTimeout':[str(timeout)]}}))
    command_id=result['Command']['CommandId']
    print(label+' command='+command_id,flush=True)
    deadline=time.monotonic()+timeout+60
    while time.monotonic()<deadline:
        time.sleep(3)
        try:
            invocation=aws('ssm','get-command-invocation','--command-id',command_id,'--instance-id',INSTANCE)
        except RuntimeError:
            continue
        if invocation['Status'] in ('Pending','InProgress','Delayed'):
            continue
        if invocation['Status']!='Success':
            print(invocation.get('StandardOutputContent',''),flush=True)
            print(invocation.get('StandardErrorContent','')[-2000:],flush=True)
            raise RuntimeError(label+' failed: '+invocation['Status'])
        return invocation.get('StandardOutputContent','')
    raise TimeoutError(label)


def py(source):
    return 'python3 -c '+shlex.quote(source)


def main():
    os.umask(0o077)
    values={}
    for raw in (ROOT/'.env').read_text().splitlines():
        line=raw.strip()
        if line and not line.startswith('#') and '=' in line:
            key,value=line.split('=',1)
            values[key.removeprefix('export ').strip()]=value.strip().strip("\"'")
    key=values.get('API_TOMTOM_TRAFFIC_FLOW')
    if not key or '\n' in key:
        raise SystemExit('Missing/invalid API_TOMTOM_TRAFFIC_FLOW')
    points=json.loads((ROOT/'data/sample_tomtom_flow_15.json').read_text())
    assert len(points)==15 and len({p['provider_config']['initial_segment_key'] for p in points})==15
    receipt=json.loads((ROOT/'infra/aws/.state/flow-probe-receipt.json').read_text())
    path='/var/lib/capstone-traffic/deploy-flow-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    public=ssm([f'install -d -m 700 {path}',
        f'openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out {path}/transfer.pem 2>/dev/null',
        f'openssl pkey -in {path}/transfer.pem -pubout'], 'Prepare encrypted flow key transfer')
    public=public[public.index('-----BEGIN PUBLIC KEY-----'):public.index('-----END PUBLIC KEY-----')+len('-----END PUBLIC KEY-----')]
    local=ROOT/'infra/aws/.state/flow-transfer-public.pem'
    local.write_text(public+'\n')
    encrypted=subprocess.run(['openssl','pkeyutl','-encrypt','-pubin','-inkey',str(local),
        '-pkeyopt','rsa_padding_mode:oaep','-pkeyopt','rsa_oaep_md:sha256'],
        input=key.encode(),capture_output=True,check=True).stdout
    cipher=base64.b64encode(encrypted).decode()
    files=['infra/aws/collection_groups.json','infra/aws/Dockerfile.collector',
           'infra/aws/Dockerfile.dashboard','data/sample_tomtom_flow_15.json']
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w:gz') as archive:
        for name in files: archive.add(ROOT/name,arcname=name)
    encoded=base64.b64encode(stream.getvalue()).decode()
    chunks=[encoded[i:i+3500] for i in range(0,len(encoded),3500)]
    for index,chunk in enumerate(chunks):
        ssm([py(f"from pathlib import Path; p=Path('{path}/code.b64'); "
                f"p.open('{'w' if index==0 else 'a'}').write('{chunk}')")],
            f'Upload flow group code {index+1}/{len(chunks)}')
    # Public code and RSA ciphertext may enter SSM history; the API key never does.
    source=r'''
import base64,fcntl,json,os,pathlib,subprocess,time,tarfile
root=pathlib.Path('/opt/capstone-traffic')
state=pathlib.Path('/var/lib/capstone-traffic')
work=pathlib.Path(__WORK__)
run=lambda args,**kw:subprocess.run(args,check=True,**kw)
run(['systemctl','stop','capstone-collector.timer'])
try:
    deadline=time.monotonic()+250
    while subprocess.check_output(['systemctl','show','capstone-collector.service','-p','ActiveState','--value'],text=True).strip() in ('activating','active'):
        if time.monotonic()>deadline: raise TimeoutError('Existing collector still active')
        time.sleep(2)
    (work/'code.tar.gz').write_bytes(base64.b64decode((work/'code.b64').read_text()))
    with tarfile.open(work/'code.tar.gz') as archive:
        archive.extractall(root,filter='data')
    secret=subprocess.run(['openssl','pkeyutl','-decrypt','-inkey',str(work/'transfer.pem'),
        '-pkeyopt','rsa_padding_mode:oaep','-pkeyopt','rsa_oaep_md:sha256'],
        input=base64.b64decode(__CIPHER__),capture_output=True,check=True).stdout.decode()
    env=root/'.env'; lines=env.read_text().splitlines()
    replacements={'API_TOMTOM_TRAFFIC_FLOW':secret,'TOMTOM_FLOW_MONTHLY_REQUEST_BUDGET':__BUDGET__}
    fresh=[line for line in lines if line.split('=',1)[0].strip() not in replacements]
    fresh.extend(k+'='+v for k,v in replacements.items())
    tmp=env.with_suffix('.flow-tmp'); tmp.write_text('\n'.join(fresh)+'\n'); tmp.chmod(0o600)
    stat=env.stat(); os.chown(tmp,stat.st_uid,stat.st_gid); tmp.replace(env)
    del secret,replacements,fresh,lines
    (work/'transfer.pem').unlink()
    # Repeated deployment accounts only newly attempted probes, preserving usage.
    receipt=__RECEIPT__
    budget=state/'request-budget-flow.json'
    current=json.loads(budget.read_text()) if budget.exists() else {}
    receipts=current.setdefault('_probe_receipt_counts',{})
    prior=receipts.get(receipt['receipt_id'],0)
    current[receipt['month_utc']]=current.get(receipt['month_utc'],0)+max(0,receipt['attempts']-prior)
    receipts[receipt['receipt_id']]=max(prior,receipt['attempts'])
    tmp=budget.with_suffix('.tmp'); tmp.write_text(json.dumps(current)+'\n'); tmp.chmod(0o600); tmp.replace(budget)
    compose=['docker','compose','-f','docker-compose.yml','-f','infra/aws/compose.cloud.yml','-f','infra/aws/compose.dashboard.yml']
    with (work/'build.log').open('w') as log:
        run(compose+['build','collector','dashboard_sync'],cwd=root,stdout=log,stderr=subprocess.STDOUT,timeout=360)
    run(compose+['up','-d','--no-deps','--force-recreate','dashboard_sync'],cwd=root,timeout=90)
    run(['python3','infra/aws/run_snapshot.py','--group','traffic_flow'],cwd=root,timeout=180)
finally:
    run(['systemctl','start','capstone-collector.timer'])
sql="""SELECT json_build_object('new_points',count(DISTINCT q.query_point_id),
 'new_segments',count(DISTINCT o.segment_id),'observations',count(o.observation_id),
 'latest_utc',max(o.collected_at)) FROM sample_query_points q
 JOIN traffic_observations o USING(query_point_id) WHERE q.intersection_id LIKE 'tf_%'"""
run(['docker','exec','capstone-traffic-db','psql','-X','-q','-t','-A','-v','ON_ERROR_STOP=1',
     '-U','capstone','-d','capstone_traffic','-c',sql])
print('collector_timer='+subprocess.check_output(['systemctl','is-active','capstone-collector.timer'],text=True).strip())
print('flow_group_deployed=true')
'''
    source=source.replace('__WORK__',repr(path)).replace('__CIPHER__',repr(cipher)).replace('__BUDGET__',repr(values.get('TOMTOM_FLOW_MONTHLY_REQUEST_BUDGET','18000'))).replace('__RECEIPT__',repr(receipt))
    compile(source,'remote-flow-deployment','exec')
    print(ssm([py(source)],'Deploy and collect 15 flow points',timeout=900),flush=True)
    verify=r'''
import json,pathlib,time
p=pathlib.Path('/var/lib/capstone-traffic/web-snapshot/traffic-snapshot.json')
for _ in range(20):
    d=json.loads(p.read_text())
    points=[v for v in d['points'] if v.get('group')=='traffic_flow' and v.get('is_active')]
    if len(points)==15:
        print(json.dumps({'active_points':d['stats']['active_points'],'new_active_points':len(points),
            'new_points_with_data':sum(v.get('collected_at') is not None for v in points),
            'generated_at':d['generated_at'],'budgets':d.get('budgets')}));break
    time.sleep(3)
else: raise RuntimeError('Web snapshot has not published the new group')
'''
    print(ssm([py(verify)],'Verify flow points in web snapshot',timeout=90),flush=True)


if __name__=='__main__':
    main()
