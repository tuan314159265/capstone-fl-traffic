"""Persist an audited source/OSM crosswalk and causal enrichment view on EC2."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import hashlib
import io
import json
from pathlib import Path
import tarfile

from deploy_flow_group_ssm import ssm,py

ROOT=Path(__file__).resolve().parents[2]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    args=parser.parse_args();folder=args.input
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    work='/var/lib/capstone-traffic/multisource/'+stamp
    ssm([f'install -d -m 755 {work}'],'Prepare source integration import')
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w:gz') as archive:
        for path,name in [(folder/'integration.json','integration.json'),
                          (ROOT/'data/scripts/import_multisource.py','import_multisource.py'),
                          (ROOT/'database/init/003_multisource_osm.sql','003_multisource_osm.sql')]:
            archive.add(path,arcname=name)
    content=stream.getvalue();encoded=base64.b64encode(content).decode()
    chunks=[encoded[i:i+3500] for i in range(0,len(encoded),3500)]
    batches=[list(enumerate(chunks))[i:i+4] for i in range(0,len(chunks),4)]
    def upload(batch):
        commands=[py(f"from pathlib import Path; Path('{work}/part_{i:04d}.b64').write_text('{chunk}')") for i,chunk in batch]
        return ssm(commands,'Upload source integration part '+str(batch[0][0]//4+1))
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(upload,batches))
    source=r'''
import base64,hashlib,json,pathlib,subprocess,tarfile
root=pathlib.Path('/opt/capstone-traffic');work=pathlib.Path(__WORK__)
encoded=''.join(p.read_text() for p in sorted(work.glob('part_*.b64')))
content=base64.b64decode(encoded)
if hashlib.sha256(content).hexdigest()!=__SHA__:raise RuntimeError('Integration archive hash mismatch')
(work/'integration.tar.gz').write_bytes(content)
with tarfile.open(work/'integration.tar.gz') as archive:archive.extractall(work,filter='data')
for name in ('integration.json','import_multisource.py','003_multisource_osm.sql'):(work/name).chmod(0o644)
subprocess.run(['install','-m','644',str(work/'003_multisource_osm.sql'),str(root/'database/init/003_multisource_osm.sql')],check=True)
with (work/'003_multisource_osm.sql').open('rb') as sql:
    subprocess.run(['docker','exec','-i','capstone-traffic-db','psql','-X','-q','-v','ON_ERROR_STOP=1','-U','capstone','-d','capstone_traffic'],stdin=sql,check=True)
compose=['docker','compose','-f','docker-compose.yml','-f','infra/aws/compose.here.yml','--profile','here']
command=compose+['run','--rm','--no-deps','--name','capstone-spatial-import-__STAMP__',
    '--volume',str(work)+':/integration:ro','--entrypoint','python','here_collector',
    '/integration/import_multisource.py','--data','/integration/integration.json']
query=lambda sql:subprocess.check_output(['docker','exec','capstone-traffic-db','psql','-X','-q','-t','-A','-v','ON_ERROR_STOP=1','-U','capstone','-d','capstone_traffic','-c',sql],text=True).strip()
subprocess.run(command,cwd=root,check=True,timeout=90)
before=query('SELECT count(*) FROM traffic_source_links')
subprocess.run(command,cwd=root,check=True,timeout=90)
after=query('SELECT count(*) FROM traffic_source_links')
if before!=after:raise RuntimeError('Reimport duplicated source links')
violations=int(query("SELECT count(*) FROM traffic_multisource_latest WHERE here_observation_id IS NOT NULL AND (here_collected_at>tomtom_collected_at OR here_source_updated_at>tomtom_collected_at)"))
if violations:raise RuntimeError('Future HERE data joined to earlier TomTom anchor')
rows=json.loads(query("""SELECT json_agg(row_to_json(v)) FROM (SELECT query_point_id,mapping_status,integration_readiness,
 osm_tags->>'name' road_name,tomtom_collected_at,tomtom_speed_kmh,here_collected_at,
 here_speed_kmh,here_availability_lag_s,here_feature_eligible FROM traffic_multisource_latest ORDER BY query_point_id) v"""))
summary=json.loads(query("""SELECT json_build_object('links',count(*),'spatially_matched',count(*) FILTER(WHERE mapping_status='matched_oneway'),
 'eligible_now',count(*) FILTER(WHERE here_feature_eligible),'with_recent_realtime_here',count(*) FILTER(WHERE here_observation_id IS NOT NULL),
 'mapping_statuses',(SELECT json_object_agg(mapping_status,n) FROM (SELECT mapping_status,count(*) n FROM traffic_multisource_latest GROUP BY mapping_status) g)) FROM traffic_multisource_latest"""))
summary.update({'future_join_violations':violations,'reimport_idempotency':'passed',
    'here_timer':subprocess.check_output(['systemctl','is-active','capstone-here.timer'],text=True).strip(),
    'tomtom_timer':subprocess.check_output(['systemctl','is-active','capstone-collector.timer'],text=True).strip()})
print('RESULT_JSON='+json.dumps({'summary':summary,'rows':rows},separators=(',',':')))
'''
    source=source.replace('__WORK__',repr(work)).replace('__SHA__',repr(hashlib.sha256(content).hexdigest())).replace('__STAMP__',stamp)
    compile(source,'remote-multisource-import','exec')
    output=ssm([py(source)],'Import OSM crosswalk and verify causal join',timeout=300)
    result=json.loads(output.split('RESULT_JSON=',1)[1].splitlines()[0])
    (folder/'deployment_receipt.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    import csv
    with (folder/'latest_multisource.csv').open('w') as f:
        writer=csv.DictWriter(f,fieldnames=list(result['rows'][0]));writer.writeheader();writer.writerows(result['rows'])
    print(json.dumps(result['summary'],ensure_ascii=False,indent=2),flush=True)


if __name__=='__main__':main()
