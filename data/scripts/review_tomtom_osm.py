"""Append an evidence-based review; no automatic approvals or mutation of frozen matches."""
import argparse
import json
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


def record_review(connection,point,decision,direction,reviewer,evidence,run_id=None):
    if len(reviewer.strip())<2 or len(evidence.strip())<20:raise ValueError('Reviewer and specific evidence required')
    if decision not in ('approved','rejected') or direction not in ('forward','reverse','unknown'):raise ValueError('Invalid review')
    with connection.transaction():
        if run_id is None:
            row=connection.execute('SELECT run_id FROM tomtom_osm_match_runs ORDER BY built_at DESC,run_id DESC LIMIT 1').fetchone()
            if row is None:raise ValueError('No crosswalk imported')
            run_id=row['run_id']
        row=connection.execute('SELECT * FROM tomtom_osm_matches WHERE run_id=%s AND query_point_id=%s FOR SHARE',(run_id,point)).fetchone()
        if row is None:raise ValueError('Point not in selected run')
        if decision=='approved':
            if row['status']!='review_direction' or row['geometry_status']!='geometry_pass':raise ValueError('Resolve geometric ambiguity/coverage before approving direction')
            if direction=='unknown' or not row['osm_'+direction+'_allowed']:raise ValueError('Direction conflicts with the selected OSM chain')
            latest=connection.execute("SELECT segment_id FROM traffic_observations WHERE query_point_id=%s AND provider='tomtom' ORDER BY collected_at DESC,observation_id DESC LIMIT 1",(point,)).fetchone()
            if latest is None or latest['segment_id']!=row['tomtom_segment_id']:raise ValueError('TomTom geometry changed; build a new crosswalk')
        return connection.execute('''INSERT INTO tomtom_osm_match_reviews(run_id,query_point_id,decision,travel_direction,reviewer,evidence)
            VALUES (%s,%s,%s,%s,%s,%s) RETURNING review_id,reviewed_at''',(run_id,point,decision,direction,reviewer.strip(),evidence.strip())).fetchone()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--point',required=True);parser.add_argument('--run-id')
    parser.add_argument('--decision',choices=['approved','rejected'],required=True)
    parser.add_argument('--direction',choices=['forward','reverse','unknown'],default='unknown')
    parser.add_argument('--reviewer',required=True);parser.add_argument('--evidence-file',type=Path,required=True)
    args=parser.parse_args()
    with psycopg.connect(os.environ['DATABASE_URL'],row_factory=dict_row,connect_timeout=5) as connection:
        result=record_review(connection,args.point,args.decision,args.direction,args.reviewer,args.evidence_file.read_text(),args.run_id)
    print(json.dumps(result,default=str))


if __name__=='__main__':main()
