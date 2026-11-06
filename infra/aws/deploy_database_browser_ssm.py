"""Deploy the authenticated live DB explorer without exposing the database port."""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import tarfile

from deploy_flow_group_ssm import ssm, py

ROOT=Path(__file__).resolve().parents[2]
FRONTEND=ROOT.parent/'traffic-observatory-site/dist/aws-client'


def main():
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    work='/var/lib/capstone-traffic/deploy-database-'+stamp
    if not (FRONTEND/'index.html').is_file():raise SystemExit('Build AWS frontend first')
    stream=io.BytesIO()
    files=['dashboard/database_browser.py','dashboard/auth_server.py','dashboard/sync_site.py',
           'infra/aws/Dockerfile.dashboard','infra/aws/Dockerfile.web-auth',
           'infra/aws/compose.dashboard.yml','infra/aws/compose.web.yml',
           'database/maintenance/004_dashboard_browser_grants.sql']
    with tarfile.open(fileobj=stream,mode='w:gz') as archive:
        for name in files:archive.add(ROOT/name,arcname=name)
        archive.add(FRONTEND,arcname='frontend')
    content=stream.getvalue();encoded=base64.b64encode(content).decode()
    chunks=[encoded[i:i+3500] for i in range(0,len(encoded),3500)]
    ssm([f'install -d -m 755 {work}'],'Prepare live database explorer')
    batches=[list(enumerate(chunks))[i:i+4] for i in range(0,len(chunks),4)]
    def upload(batch):
        return ssm([py(f"from pathlib import Path; Path('{work}/part_{i:04d}.b64').write_text('{chunk}')") for i,chunk in batch],
                   'Upload database explorer '+str(batch[0][0]//4+1))
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(upload,batches))
    source=r'''
import base64,hashlib,json,pathlib,shutil,subprocess,tarfile
root=pathlib.Path('/opt/capstone-traffic');work=pathlib.Path(__WORK__)
content=base64.b64decode(''.join(p.read_text() for p in sorted(work.glob('part_*.b64'))))
assert hashlib.sha256(content).hexdigest()==__SHA__
(work/'source.tar.gz').write_bytes(content)
with tarfile.open(work/'source.tar.gz') as archive:archive.extractall(work/'source',filter='data')
stage=work/'source'
for name in __FILES__:
    target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
    if target.is_file():
        backup=work/'backup'/name;backup.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,backup)
    shutil.copy2(stage/name,target);target.chmod(0o644)
with (root/'database/maintenance/004_dashboard_browser_grants.sql').open('rb') as source:
    subprocess.run(['docker','exec','-i','capstone-traffic-db','psql','-X','-q','-v','ON_ERROR_STOP=1','-U','capstone','-d','capstone_traffic'],stdin=source,check=True)
compose=['docker','compose','-f','docker-compose.yml','-f','infra/aws/compose.cloud.yml',
         '-f','infra/aws/compose.dashboard.yml','-f','infra/aws/compose.web.yml']
with (work/'build.log').open('w') as log:
    result=subprocess.run(compose+['up','-d','--no-deps','--build','dashboard_sync','web_auth'],cwd=root,stdout=log,stderr=log)
if result.returncode:raise RuntimeError('Explorer containers failed; inspect deployment build.log')
# Retain old hashed assets for already-open clients; swap index only after copying assets.
static=root/'web/static';shutil.copytree(static,work/'backup/static',dirs_exist_ok=True)
for file in (stage/'frontend').rglob('*'):
    if file.is_file() and file.name!='index.html':
        target=static/file.relative_to(stage/'frontend');target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(file,target);target.chmod(0o644)
temporary=static/'index.new';shutil.copyfile(stage/'frontend/index.html',temporary);temporary.chmod(0o644);temporary.replace(static/'index.html')
print('Explorer deployed; auth configuration and collection services preserved.')
'''
    source=source.replace('__WORK__',repr(work)).replace('__SHA__',repr(hashlib.sha256(content).hexdigest())).replace('__FILES__',repr(files))
    print(ssm([py(source)],'Deploy database explorer services and UI',timeout=600))
    qa=r'''
import json,os,sys,urllib.request
sys.path.insert(0,'/app/dashboard')
import psycopg
from database_browser import RELATIONS
with psycopg.connect(os.environ['DATABASE_URL']) as db:
    role,readonly=db.execute('SELECT current_user,current_setting(\'transaction_read_only\')').fetchone()
    assert role=='traffic_dashboard' and readonly=='on'
    for name in RELATIONS:
        assert not any(db.execute("SELECT has_table_privilege(current_user,%s,'INSERT'),has_table_privilege(current_user,%s,'UPDATE'),has_table_privilege(current_user,%s,'DELETE')",(name,name,name)).fetchone())
schema=json.load(urllib.request.urlopen('http://127.0.0.1:8081/schema',timeout=15))
assert len(schema['relations'])==len(RELATIONS)
counts={}
for name in RELATIONS:
    data=json.load(urllib.request.urlopen('http://127.0.0.1:8081/table?name='+name,timeout=18))
    assert data['name']==name and len(data['rows'])<=10
    assert len(data['rows'])==min(data['total_rows'],10)
    counts[name]={'total':data['total_rows'],'shown':len(data['rows'])}
composite=[l for l in schema['links'] if l['source']=='traffic_source_links' and l['target']=='osm_road_edges'][0]
assert composite['source_columns']==['osm_snapshot_id','osm_edge_key']
assert composite['target_columns']==['snapshot_id','edge_key']
print(json.dumps({'role':role,'read_only':readonly,'relations':len(schema['relations']),'foreign_keys':sum(l['kind']=='foreign_key' for l in schema['links']),'tables':counts}))
'''
    auth_qa=r'''
import json,pathlib,urllib.request,urllib.error
import auth_server
config=json.loads(pathlib.Path('/config/auth.json').read_text())
base='http://127.0.0.1:8080'
headers={'Cookie':auth_server.COOKIE+'='+auth_server.create_session(config,300)}
def request(path,authenticated=True,method='GET'):
    try:
        with urllib.request.urlopen(urllib.request.Request(base+path,headers=headers if authenticated else {},method=method),timeout=20) as response:
            return response.status,response.read()
    except urllib.error.HTTPError as e:return e.code,e.read()
assert request('/api/database/schema',False)[0]==401
assert request('/api/database/table?name=traffic_observations',False)[0]==401
status,body=request('/api/database/schema');assert status==200
assert len(json.loads(body)['relations'])==25
status,body=request('/api/database/table?name=traffic_multisource_latest');assert status==200
data=json.loads(body);assert len(data['rows'])==10
assert request('/api/database/table?name=pg_authid')[0]==400
assert request('/api/database/table?name=traffic_observations&limit=1000')[0]==400
assert request('/api/database/schema',method='POST')[0]==403
assert request('/api/traffic')[0]==200
assert b'postgresql://' not in body and b'session_key' not in body
print(json.dumps({'auth_gate':'passed','table_allowlist':'passed','write_route':'blocked','traffic_api':'passed','live_fetched_at':data['fetched_at']}))
'''
    remote=r'''
import json,pathlib,subprocess
work=pathlib.Path(__WORK__)
results={}
for name,container,code in [('database','capstone-dashboard-sync',__QA__),('authentication','capstone-traffic-web-auth',__AUTH_QA__)]:
    result=subprocess.run(['docker','exec',container,'python','-c',code],capture_output=True,text=True,timeout=180)
    if result.returncode:
        print(result.stderr[-1800:]);raise RuntimeError(name+' verification failed')
    results[name]=json.loads(result.stdout)
results['timers']={name:subprocess.run(['systemctl','is-active',name],capture_output=True,text=True).stdout.strip() for name in ['capstone-here.timer','capstone-collector.timer','capstone-weather.timer']}
assert results['timers']['capstone-here.timer']=='inactive'
(work/'verification.json').write_text(json.dumps(results,indent=2))
print('RESULT_JSON='+json.dumps(results))
'''
    remote=remote.replace('__WORK__',repr(work)).replace('__QA__',repr(qa)).replace('__AUTH_QA__',repr(auth_qa))
    result=ssm([py(remote)],'Verify live database explorer and read-only access',timeout=300)
    receipt=json.loads(result.split('RESULT_JSON=',1)[1].splitlines()[0])
    path=ROOT/'infra/aws/.state/database-browser-deployment.json'
    path.write_text(json.dumps({'deployed_at':stamp,'remote_work':work,**receipt},indent=2)+'\n')
    print(json.dumps(receipt,indent=2),flush=True)


if __name__=='__main__':main()
