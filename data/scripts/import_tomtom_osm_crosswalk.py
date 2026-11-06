"""Persist one immutable crosswalk with real FKs; replaying identical input is idempotent."""
import argparse
import hashlib
import json
import os
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb


def import_data(connection,content):
    data=json.loads(content);run_id=hashlib.sha256(content).hexdigest();sid=data['osm_snapshot_id']
    points=[r['query_point_id'] for r in data['mappings']]
    if len(points)!=len(set(points)):raise ValueError('Duplicate point in crosswalk')
    with connection.transaction(),connection.cursor() as cur:
        cur.execute('SELECT 1 FROM osm_road_snapshots WHERE snapshot_id=%s',(sid,))
        if cur.fetchone() is None:raise ValueError('OSM snapshot must already exist')
        cur.execute('''INSERT INTO tomtom_osm_match_runs
            (run_id,osm_snapshot_id,built_at,source_exported_at,source_sha256,policy,summary)
            VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(run_id) DO NOTHING RETURNING run_id''',
            (run_id,sid,data['built_at'],data['source_exported_at'],data['source_sha256'],Jsonb(data['policy']),Jsonb(data['summary'])))
        inserted=cur.fetchone() is not None
        if not inserted:return {'run_id':run_id,'already_imported':True,'points':len(points)}
        for row in data['mappings']:
            if row['segment_id'] is not None:
                cur.execute('SELECT segment_key FROM road_segments WHERE segment_id=%s',(row['segment_id'],))
                actual=cur.fetchone()
                if actual is None or actual[0]!=row['tomtom_segment_key']:raise ValueError('Source segment identity mismatch')
            cur.execute('''INSERT INTO tomtom_osm_matches(run_id,query_point_id,osm_snapshot_id,
                tomtom_segment_id,tomtom_segment_key,source_observation_id,source_collected_at,
                status,geometry_status,direction_status,osm_forward_allowed,osm_reverse_allowed,score,metrics,alternatives)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                (run_id,row['query_point_id'],sid,row['segment_id'],row['tomtom_segment_key'],row['observation_id'],
                 row['observation_collected_at'],row['status'],row['geometry_status'],'unverified',
                 row['osm_forward_allowed'],row['osm_reverse_allowed'],row['score'],Jsonb(row['metrics']),Jsonb(row['alternatives'])))
            for e in row['edges']:
                cur.execute('''INSERT INTO tomtom_osm_match_edges(run_id,query_point_id,osm_snapshot_id,osm_edge_key,
                    sequence,from_node_id,to_node_id,geometry_forward,forward_allowed,reverse_allowed,covered_tomtom_m,reference_weight)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                    (run_id,row['query_point_id'],sid,e['osm_edge_key'],e['sequence'],e['from_node_id'],e['to_node_id'],
                     e['geometry_forward'],e['forward_allowed'],e['reverse_allowed'],e['covered_tomtom_m'],e['reference_weight']))
    return {'run_id':run_id,'already_imported':False,'points':len(points),'edges':sum(len(r['edges']) for r in data['mappings'])}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--data',type=Path,required=True)
    args=parser.parse_args()
    with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10,
            options='-c statement_timeout=30000 -c lock_timeout=5000') as connection:
        print(json.dumps(import_data(connection,args.data.read_bytes())),flush=True)


if __name__=='__main__':main()
