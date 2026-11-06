"""Atomically persist a frozen, credential-free OSM/source crosswalk."""
import argparse
import hashlib
import json
import os
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data',type=Path,required=True)
    args=parser.parse_args();content=args.data.read_bytes();data=json.loads(content)
    integration_id=hashlib.sha256(content).hexdigest();osm=data['osm'];sid=osm['snapshot_id']
    with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=10,
                         options='-c statement_timeout=30000 -c lock_timeout=10000') as conn:
        with conn.cursor() as cur:
            cur.execute('''INSERT INTO osm_road_snapshots(snapshot_id,fetched_at,osm_base_at,metadata)
                VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING''',
                (sid,osm['fetched_at'],osm.get('osm_base_at'),Jsonb({k:v for k,v in osm.items() if k!='physical_edges'})))
            for edge in osm['physical_edges']:
                cur.execute('''INSERT INTO osm_road_edges(snapshot_id,edge_key,tags,directed_edges,geometry)
                    VALUES (%s,%s,%s,%s,ST_SetSRID(ST_GeomFromGeoJSON(%s),4326)) ON CONFLICT DO NOTHING''',
                    (sid,edge['edge_key'],Jsonb(edge['tags']),Jsonb(edge['directed_edges']),json.dumps(edge['geometry'])))
            cur.execute('''INSERT INTO traffic_integration_runs
                (integration_id,osm_snapshot_id,built_at,method,source_geometry_sha256,audit)
                VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING''',
                (integration_id,sid,data['generated_at'],data['method'],data['source_geometry_sha256'],
                 Jsonb({'watcher':data['watcher_audit'],'status_counts':data['status_counts'],
                        'score_note':data['score_note'],'time_policy':data['time_policy'],
                        'active_here_geometry_as_of':data.get('active_here_geometry_as_of')})))
            for row in data['mappings']:
                cur.execute('''INSERT INTO traffic_source_links
                    (integration_id,query_point_id,tomtom_segment_key,here_segment_key,
                     osm_snapshot_id,osm_edge_key,status,spatial_score,direction_resolved,metrics)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING''',
                    (integration_id,row['query_point_id'],row['tomtom_segment_key'],row['here_segment_key'],
                     sid,row['osm_edge_key'],row['status'],row['score'],row['direction_resolved'],
                     Jsonb({k:row[k] for k in ('query_distance_m','tomtom_alignment','here_alignment','candidates')})))
    print(json.dumps({'integration_id':integration_id,'osm_edges':len(osm['physical_edges']),
                      'point_links':len(data['mappings']),'status_counts':data['status_counts']}))


if __name__=='__main__':main()
