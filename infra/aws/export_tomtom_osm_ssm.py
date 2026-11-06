"""Freeze current TomTom and stored OSM geometry via read-only SSM; no provider calls."""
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
    args=parser.parse_args();stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder=args.output or ROOT/'data/raw/tomtom_osm'/stamp
    folder.mkdir(parents=True,exist_ok=True)
    source=r'''
import base64,gzip,hashlib,json,pathlib,subprocess
root=pathlib.Path('/opt/capstone-traffic')
active=[]
for group in json.loads((root/'infra/aws/collection_groups.json').read_text())['groups']:
    active.extend(p['intersection_id']+':'+p['approach_label'] for p in json.loads((root/group['points']).read_text()))
query="""WITH s AS (SELECT * FROM osm_road_snapshots ORDER BY fetched_at DESC,snapshot_id DESC LIMIT 1)
SELECT json_build_object('exported_at',now(),
 'osm',(SELECT json_build_object('snapshot_id',snapshot_id,'fetched_at',fetched_at,'osm_base_at',osm_base_at,'metadata',metadata) FROM s),
 'osm_edges',(SELECT COALESCE(json_agg(row_to_json(e)),'[]'::json) FROM (
    SELECT edge_key,tags,directed_edges,ST_AsGeoJSON(geometry)::json geometry FROM osm_road_edges
    WHERE snapshot_id=(SELECT snapshot_id FROM s) ORDER BY edge_key) e),
 'osm_nodes',(SELECT COALESCE(json_agg(row_to_json(n)),'[]'::json) FROM (
    SELECT node_id,ST_X(location) longitude,ST_Y(location) latitude FROM osm_road_nodes
    WHERE snapshot_id=(SELECT snapshot_id FROM s) ORDER BY node_id) n),
 'tomtom_points',(SELECT json_agg(row_to_json(t)) FROM (
    SELECT q.query_point_id,i.name,ST_X(q.location) longitude,ST_Y(q.location) latitude,
      a.provider_config->>'collection_group' collection_group,
      o.observation_id,o.collected_at,o.confidence,r.segment_id,r.segment_key,
      r.functional_road_class,ST_AsGeoJSON(r.geometry)::json geometry
    FROM sample_query_points q JOIN sample_intersections i USING(intersection_id)
    LEFT JOIN data_source_assignments a USING(intersection_id)
    LEFT JOIN LATERAL (SELECT observation_id,collected_at,confidence,segment_id FROM traffic_observations
      WHERE query_point_id=q.query_point_id AND provider='tomtom' ORDER BY collected_at DESC,observation_id DESC LIMIT 1) o ON true
    LEFT JOIN road_segments r USING(segment_id) ORDER BY q.query_point_id) t))"""
result=json.loads(subprocess.check_output(['docker','exec','capstone-traffic-db','psql','-X','-q','-t','-A','-v','ON_ERROR_STOP=1','-U','traffic_dashboard','-d','capstone_traffic','-c',query],text=True))
result['tomtom_points']=[p for p in result['tomtom_points'] if p['query_point_id'] in active]
assert len(result['tomtom_points'])==len(active)
payload=json.dumps(result,separators=(',',':')).encode()
encoded=base64.b64encode(gzip.compress(payload)).decode()
path=pathlib.Path('/var/lib/capstone-traffic/tomtom-osm-export-__STAMP__.b64');path.write_text(encoded);path.chmod(0o600)
print(json.dumps({'path':str(path),'length':len(encoded),'sha256':hashlib.sha256(payload).hexdigest()}))
'''.replace('__STAMP__',stamp)
    meta=json.loads(ssm([py(source)],'Freeze TomTom and OSM reference without API calls'))
    def read(start):
        return ssm([py(f"from pathlib import Path;print(Path({meta['path']!r}).read_text()[{start}:{start+16000}])")],
                   'Read TomTom OSM export '+str(start//16000+1)).strip()
    with ThreadPoolExecutor(max_workers=3) as pool:
        encoded=''.join(pool.map(read,range(0,meta['length'],16000)))
    assert len(encoded)==meta['length']
    content=gzip.decompress(base64.b64decode(encoded));assert hashlib.sha256(content).hexdigest()==meta['sha256']
    (folder/'sources.json').write_bytes(content)
    data=json.loads(content)
    print(json.dumps({'folder':str(folder),'points':len(data['tomtom_points']),
        'segments':len({p['segment_key'] for p in data['tomtom_points'] if p['segment_key']}),
        'osm_edges':len(data['osm_edges']),'osm_nodes':len(data['osm_nodes']),'osm_fetched_at':data['osm']['fetched_at']},indent=2))


if __name__=='__main__':main()
