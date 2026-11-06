"""Read-only export of current source geometry and watcher audit through bounded SSM chunks."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import gzip
import hashlib
import json
from pathlib import Path

from deploy_flow_group_ssm import ssm,py

ROOT=Path(__file__).resolve().parents[2]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--refresh-live-keys',action='store_true')
    args=parser.parse_args()
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder=args.output or ROOT/'data/raw/multisource'/stamp
    folder.mkdir(parents=True,exist_ok=True)
    if args.refresh_live_keys:
        sql="SELECT json_build_object('as_of',now(),'active_keys',(SELECT json_agg(DISTINCT segment_key) FROM here_flow_observations WHERE run_id=(SELECT run_id FROM here_ingestion_runs WHERE area_id='ben_thanh' AND status='succeeded' ORDER BY collected_at DESC LIMIT 1)))"
        command=py("import subprocess; print(subprocess.check_output("+repr(['docker','exec','capstone-traffic-db','psql','-X','-q','-t','-A','-v','ON_ERROR_STOP=1','-U','capstone','-d','capstone_traffic','-c',sql])+",text=True))")
        payload=ssm([command],'Read currently active HERE geometry keys')
        data=json.loads(payload)
        (folder/'active_here_keys.json').write_text(json.dumps(data)+'\n')
        print('Active HERE keys: '+str(len(data['active_keys'])))
        return
    source=r'''
import base64,datetime,gzip,hashlib,json,pathlib,subprocess
root=pathlib.Path('/opt/capstone-traffic')
query=lambda sql:json.loads(subprocess.check_output(['docker','exec','capstone-traffic-db','psql','-X','-q','-t','-A','-v','ON_ERROR_STOP=1','-U','capstone','-d','capstone_traffic','-c',sql],text=True))
active=[]
for group in json.loads((root/'infra/aws/collection_groups.json').read_text())['groups']:
    active.extend(p['intersection_id']+':'+p['approach_label'] for p in json.loads((root/group['points']).read_text()))
sql="""SELECT json_build_object('exported_at',now(),
'here_segments',(SELECT json_agg(json_build_object('key',segment_key,'description',description,'geometry',ST_AsGeoJSON(geometry)::json)) FROM here_flow_segments),
'tomtom_points',(SELECT json_agg(row_to_json(p)) FROM (
 SELECT q.query_point_id,q.intersection_id,ST_X(q.location) longitude,ST_Y(q.location) latitude,
 o.segment_key,o.collected_at,ST_AsGeoJSON(o.geometry)::json geometry FROM sample_query_points q
 JOIN LATERAL (SELECT r.segment_key,r.geometry,t.collected_at FROM traffic_observations t JOIN road_segments r USING(segment_id)
 WHERE t.query_point_id=q.query_point_id AND t.provider='tomtom' ORDER BY collected_at DESC LIMIT 1) o ON true) p),
'here_runs',(SELECT json_agg(row_to_json(r)) FROM (SELECT run_id,area_id,slot_start,collected_at,source_updated_at,status,inserted_records,rejected_records FROM here_ingestion_runs ORDER BY collected_at) r),
'here_totals',json_build_object('observations',(SELECT count(*) FROM here_flow_observations),
'segments',(SELECT count(*) FROM here_flow_segments),'conflict_groups',(SELECT count(*) FROM (SELECT segment_key,source_updated_at FROM here_flow_observations GROUP BY segment_key,source_updated_at HAVING count(*)>1) x)))"""
data=query(sql)
data['tomtom_points']=[p for p in data['tomtom_points'] if p['query_point_id'] in active]
state=pathlib.Path('/var/lib/capstone-traffic/here')
data['watcher_status']=json.loads((state/'status.json').read_text())
data['watcher_config']=json.loads((root/'infra/aws/here_watcher.json').read_text())
data['watcher_budget']=json.loads((state/'request-budget.json').read_text())
data['pending_raw']=len(list((state/'raw').glob('*.pending.json.gz')))
data['units']={unit:subprocess.check_output(['systemctl','show',unit,'-p','ActiveState','-p','Result','-p','NextElapseUSecRealtime'],text=True).strip() for unit in ('capstone-here.timer','capstone-here.service','capstone-collector.timer')}
payload=json.dumps(data,separators=(',',':')).encode()
encoded=base64.b64encode(gzip.compress(payload)).decode()
path=pathlib.Path('/var/lib/capstone-traffic/multisource-export-__STAMP__.b64');path.write_text(encoded);path.chmod(0o600)
print(json.dumps({'path':str(path),'length':len(encoded),'sha256':hashlib.sha256(payload).hexdigest()}))
'''.replace('__STAMP__',stamp)
    meta=json.loads(ssm([py(source)],'Export source geometry and HERE audit'))
    def get_chunk(start):
        return ssm([py(f"from pathlib import Path; print(Path({meta['path']!r}).read_text()[{start}:{start+16000}])")],
                   'Read geometry export chunk '+str(start//16000+1)).strip()
    starts=list(range(0,meta['length'],16000))
    with ThreadPoolExecutor(max_workers=3) as pool:
        encoded=''.join(pool.map(get_chunk,starts))
    if len(encoded)!=meta['length']:raise RuntimeError('Incomplete SSM export')
    payload=gzip.decompress(base64.b64decode(encoded))
    if hashlib.sha256(payload).hexdigest()!=meta['sha256']:raise RuntimeError('Export hash mismatch')
    (folder/'sources.json').write_bytes(payload)
    (folder/'export_receipt.json').write_text(json.dumps(meta,indent=2)+'\n')
    data=json.loads(payload)
    print(json.dumps({'output':str(folder),'tomtom_points':len(data['tomtom_points']),
                      'here_segments':len(data['here_segments']),'here_runs':len(data['here_runs'])}),flush=True)


if __name__=='__main__':main()
