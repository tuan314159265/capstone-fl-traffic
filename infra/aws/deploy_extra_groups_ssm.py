"""Deploy 45 validated points, encrypted credentials and the OSM dashboard to EC2."""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile

from deploy_flow_group_ssm import ssm,py

ROOT=Path(__file__).resolve().parents[2]
FRONTEND=ROOT.parent/'traffic-observatory-site/dist/aws-client'


def main():
    os.umask(0o077)
    prep=json.loads((ROOT/'infra/aws/.state/extra-groups-preparation.json').read_text())
    groups=json.loads((ROOT/'infra/aws/collection_groups.json').read_text())['groups']
    assert len(groups)==6 and prep['validated_points']==45
    values={}
    for raw in (ROOT/'.env').read_text().splitlines():
        if '=' in raw and not raw.lstrip().startswith('#'):
            k,v=raw.split('=',1);values[k.removeprefix('export ').strip()]=v.strip().strip("\"'")
    credentials={g['key_env']:values[g['key_env']] for g in prep['groups']}
    assert len(set(credentials.values()))==3
    for group in prep['groups']:
        receipt=json.loads((ROOT/'infra/aws/.state'/group['probe_receipt']).read_text())
        assert receipt['key_fingerprint']==hashlib.sha256(credentials[group['key_env']].encode()).hexdigest()
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    work='/var/lib/capstone-traffic/deploy-extra-'+stamp
    public=ssm([f'install -d -m 700 {work}',f'openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:4096 -out {work}/transfer.pem 2>/dev/null',
        f'openssl pkey -in {work}/transfer.pem -pubout'],'Prepare encrypted expansion key transfer')
    public=public[public.index('-----BEGIN PUBLIC KEY-----'):public.index('-----END PUBLIC KEY-----')+len('-----END PUBLIC KEY-----')]
    keyfile=ROOT/'infra/aws/.state/extra-transfer-public.pem';keyfile.write_text(public+'\n')
    encrypted=subprocess.run(['openssl','pkeyutl','-encrypt','-pubin','-inkey',str(keyfile),
        '-pkeyopt','rsa_padding_mode:oaep','-pkeyopt','rsa_oaep_md:sha256'],input=json.dumps(credentials).encode(),capture_output=True,check=True).stdout
    cipher=base64.b64encode(encrypted).decode()
    del credentials
    files=['data/scripts/collect_tomtom.py','dashboard/sync_site.py','dashboard/database_browser.py','dashboard/auth_server.py',
        'infra/aws/run_snapshot.py','infra/aws/collection_groups.json','infra/aws/Dockerfile.collector',
        'infra/aws/Dockerfile.dashboard','infra/aws/Dockerfile.web-auth','infra/aws/requirements-collector.txt',
        'database/init/004_osm_reference_nodes.sql','database/maintenance/004_dashboard_browser_grants.sql',
        'data/osm_reference_nodes.json']+[g['points'] for g in groups]
    receipts={g['id']:{k:v for k,v in json.loads((ROOT/'infra/aws/.state'/g['probe_receipt']).read_text()).items()
        if k in ('receipt_id','month_utc','attempts')} for g in prep['groups']}
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w:gz') as archive:
        for name in files:archive.add(ROOT/name,arcname=name)
        archive.add(FRONTEND,arcname='frontend')
    content=stream.getvalue();encoded=base64.b64encode(content).decode()
    chunks=[encoded[i:i+3500] for i in range(0,len(encoded),3500)]
    batches=[list(enumerate(chunks))[i:i+4] for i in range(0,len(chunks),4)]
    def upload(batch):
        return ssm([py(f"from pathlib import Path; Path('{work}/part_{i:04d}.b64').write_text('{chunk}')") for i,chunk in batch],
            'Upload expansion '+str(batch[0][0]//4+1))
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(upload,batches))
    source=r'''
import base64,datetime,fcntl,hashlib,json,os,pathlib,shutil,subprocess,tarfile,time
root=pathlib.Path('/opt/capstone-traffic');state=pathlib.Path('/var/lib/capstone-traffic');work=pathlib.Path(__WORK__)
run=lambda args,**kw:subprocess.run(args,check=True,**kw)
raw=base64.b64decode(''.join(p.read_text() for p in sorted(work.glob('part_*.b64'))))
assert hashlib.sha256(raw).hexdigest()==__SHA__
(work/'source.tar.gz').write_bytes(raw)
with tarfile.open(work/'source.tar.gz') as archive:archive.extractall(work/'source',filter='data')
assert (state/'here/disabled.json').is_file(),'HERE stop marker must be preserved'
old_groups=json.loads((root/'infra/aws/collection_groups.json').read_text())['groups']
subprocess.run(['systemctl','stop','capstone-collector.timer'],check=True)
try:
    with (state/'collection.lock').open('a') as lock:
        deadline=time.monotonic()+240
        while True:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);break
            except BlockingIOError:
                if time.monotonic()>deadline:raise TimeoutError('Existing collector still active')
                time.sleep(1)
        old_counters={g['id']:hashlib.sha256((state/g['budget_state']).read_bytes()).hexdigest() for g in old_groups if not g['id'].startswith('extra_')}
        for name in __FILES__:
            target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():
                backup=work/'backup'/name;backup.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,backup)
            shutil.copy2(work/'source'/name,target);target.chmod(0o644)
        decoded=run(['openssl','pkeyutl','-decrypt','-inkey',str(work/'transfer.pem'),
            '-pkeyopt','rsa_padding_mode:oaep','-pkeyopt','rsa_oaep_md:sha256'],input=base64.b64decode(__CIPHER__),capture_output=True).stdout
        replacements=json.loads(decoded)
        env=root/'.env';stat=env.stat();lines=env.read_text().splitlines()
        old={line.split('=',1)[0].strip():line.split('=',1)[1].strip().strip("\"'") for line in lines if '=' in line and not line.lstrip().startswith('#')}
        assert len(set([old[n] for n in ('API_TOMTOM','API_TOMTOM_TRAFFIC','API_TOMTOM_TRAFFIC_FLOW')]+list(replacements.values())))==6
        for group in __EXTRAS__:replacements[group['budget_env']]='18000'
        fresh=[line for line in lines if line.split('=',1)[0].strip() not in replacements]
        fresh.extend(k+'='+v for k,v in replacements.items())
        temporary=env.with_suffix('.extra-tmp');temporary.write_text('\n'.join(fresh)+'\n');temporary.chmod(0o600);os.chown(temporary,stat.st_uid,stat.st_gid);temporary.replace(env)
        del decoded,replacements,fresh,old,lines
        (work/'transfer.pem').unlink()
        for group in __EXTRAS__:
            receipt=__RECEIPTS__[group['id']];path=state/group['budget_state']
            current=json.loads(path.read_text()) if path.exists() else {}
            handled=current.setdefault('_probe_receipt_counts',{});prior=handled.get(receipt['receipt_id'],0)
            current[receipt['month_utc']]=current.get(receipt['month_utc'],0)+max(0,receipt['attempts']-prior)
            handled[receipt['receipt_id']]=max(prior,receipt['attempts'])
            temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(current)+'\n');temporary.chmod(0o600);temporary.replace(path)
        for name in ('database/init/004_osm_reference_nodes.sql','database/maintenance/004_dashboard_browser_grants.sql'):
            with (root/name).open('rb') as file:run(['docker','exec','-i','capstone-traffic-db','psql','-X','-q','-v','ON_ERROR_STOP=1','-U','capstone','-d','capstone_traffic'],stdin=file)
        nodes=json.loads((root/'data/osm_reference_nodes.json').read_text());snapshot=nodes['snapshot_id']
        assert len(snapshot)==64 and all(c in '0123456789abcdef' for c in snapshot)
        data=json.dumps(nodes['nodes'],separators=(',',':'))
        sql="INSERT INTO osm_road_nodes(snapshot_id,node_id,location,street_count) SELECT '"+snapshot+"',id,ST_SetSRID(ST_MakePoint(longitude,latitude),4326),street_count FROM jsonb_to_recordset($nodes$"+data+"$nodes$::jsonb) AS r(id bigint,latitude double precision,longitude double precision,street_count integer) ON CONFLICT(snapshot_id,node_id) DO UPDATE SET location=EXCLUDED.location,street_count=EXCLUDED.street_count;"
        run(['docker','exec','-i','capstone-traffic-db','psql','-X','-q','-v','ON_ERROR_STOP=1','-U','capstone','-d','capstone_traffic'],input=sql,text=True)
        compose=['docker','compose','-f','docker-compose.yml','-f','infra/aws/compose.cloud.yml','-f','infra/aws/compose.dashboard.yml','-f','infra/aws/compose.web.yml']
        with (work/'build.log').open('w') as log:
            run(compose+['build','collector','dashboard_sync','web_auth'],cwd=root,stdout=log,stderr=subprocess.STDOUT,timeout=420)
            run(compose+['up','-d','--no-deps','dashboard_sync','web_auth'],cwd=root,stdout=log,stderr=subprocess.STDOUT,timeout=90)
        static=root/'web/static';shutil.copytree(static,work/'backup/static',dirs_exist_ok=True)
        for file in (work/'source/frontend').rglob('*'):
            if file.is_file() and file.name!='index.html':
                target=static/file.relative_to(work/'source/frontend');target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(file,target);target.chmod(0o644)
        temporary=static/'index.new';shutil.copyfile(work/'source/frontend/index.html',temporary);temporary.chmod(0o644);temporary.replace(static/'index.html')
        assert all(hashlib.sha256((state/g['budget_state']).read_bytes()).hexdigest()==old_counters[g['id']] for g in old_groups if g['id'] in old_counters)
    # Initial collections obtain only the new groups, using the normal budget guard.
    for group in __EXTRAS__:run(['python3','infra/aws/run_snapshot.py','--group',group['id']],cwd=root,timeout=180)
finally:run(['systemctl','start','capstone-collector.timer'])
assert (state/'here/disabled.json').exists()
assert subprocess.run(['systemctl','is-active','capstone-here.timer'],capture_output=True,text=True).stdout.strip()=='inactive'
print('Expansion deployed; original counters preserved; HERE remains stopped.')
'''
    source=source.replace('__WORK__',repr(work)).replace('__SHA__',repr(hashlib.sha256(content).hexdigest())).replace('__FILES__',repr(files)).replace('__CIPHER__',repr(cipher)).replace('__EXTRAS__',repr(prep['groups'])).replace('__RECEIPTS__',repr(receipts))
    compile(source,'remote-extra-deploy','exec')
    print(ssm([py(source)],'Deploy 45 extra points and OSM topology',timeout=900))
    qa=r'''
import json,pathlib,subprocess,time
state=pathlib.Path('/var/lib/capstone-traffic');root=pathlib.Path('/opt/capstone-traffic')
groups=json.loads((root/'infra/aws/collection_groups.json').read_text())['groups']
for _ in range(25):
    data=json.loads((state/'web-snapshot/traffic-snapshot.json').read_text())
    extra=[p for p in data['points'] if p['group'].startswith('extra_') and p['is_active']]
    if len(extra)==45 and all(p['collected_at'] for p in extra) and data['stats']['active_points']==90:break
    time.sleep(3)
else:raise RuntimeError('90-point snapshot not ready')
oldkeys={p['segment_key'] for p in data['points'] if p['is_active'] and not p['group'].startswith('extra_')}
newkeys={p['segment_key'] for p in extra}
assert len(newkeys)==45 and not oldkeys&newkeys
auth_code=r"""
import json,pathlib,urllib.request,urllib.error
import auth_server
config=json.loads(pathlib.Path('/config/auth.json').read_text())
headers={'Cookie':auth_server.COOKIE+'='+auth_server.create_session(config,300)}
def read(path):
    with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8080'+path,headers=headers),timeout=20) as r:return json.load(r)
osm=read('/api/osm');assert len(osm['nodes'])==240 and len(osm['features'])==360
assert osm['snapshot'] and not osm['truncated']
schema=read('/api/database/schema');assert len(schema['relations'])==15
table=read('/api/database/table?name=osm_road_nodes');assert table['total_rows']==240 and len(table['rows'])==10
try:urllib.request.urlopen('http://127.0.0.1:8080/api/osm')
except urllib.error.HTTPError as e:assert e.code==401
else:raise RuntimeError('OSM endpoint must require authentication')
print(json.dumps({'osm_nodes':len(osm['nodes']),'osm_edges':len(osm['features']),'points_with_nearby_osm':len(osm['matches']),'relations':len(schema['relations']),'auth_gate':'passed'}))
"""
result=subprocess.run(['docker','exec','capstone-traffic-web-auth','python','-c',auth_code],capture_output=True,text=True,timeout=120)
if result.returncode:
    print(result.stderr[-2000:]);raise RuntimeError('Authenticated API verification failed')
apis=json.loads(result.stdout)
month=__MONTH__
budgets={g['id']:json.loads((state/g['budget_state']).read_text()).get(month,0) for g in groups}
receipt={'active_points':data['stats']['active_points'],'new_points':len(extra),'new_segments':len(newkeys),
 'old_active_segments':len(oldkeys),'overlap':len(oldkeys&newkeys),'web_generated_at':data['generated_at'],
 'budgets':budgets,'apis':apis,'here_stopped':(state/'here/disabled.json').exists() and subprocess.run(['systemctl','is-active','capstone-here.timer'],capture_output=True,text=True).stdout.strip()=='inactive',
 'tomtom_timer':subprocess.check_output(['systemctl','is-active','capstone-collector.timer'],text=True).strip()}
print('RESULT_JSON='+json.dumps(receipt))
'''
    qa=qa.replace('__MONTH__',repr(datetime.now(timezone.utc).strftime('%Y-%m')))
    output=ssm([py(qa)],'Verify 90 live points and OSM API',timeout=240)
    result=json.loads(output.split('RESULT_JSON=',1)[1].splitlines()[0])
    (ROOT/'infra/aws/.state/extra-groups-deployment.json').write_text(json.dumps({'remote_work':work,**result},indent=2)+'\n')
    print(json.dumps(result,indent=2),flush=True)


if __name__=='__main__':main()
