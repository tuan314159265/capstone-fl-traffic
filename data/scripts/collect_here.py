"""Collect/replay HERE Flow batches with raw provenance and idempotent PostGIS writes."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import uuid

import psycopg
from psycopg.types.json import Jsonb
import requests

ROOT=Path(__file__).resolve().parents[2]
ENDPOINT='https://data.traffic.hereapi.com/v7/flow'


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)


def timestamp(value):
    if not isinstance(value,str):raise ValueError('Timestamp must be an ISO string')
    stamp=datetime.fromisoformat(value.replace('Z','+00:00'))
    if stamp.tzinfo is None: raise ValueError('Timezone required')
    return stamp


def normalize(row):
    location=row['location']; flow=row['currentFlow']
    lines=[]
    for link in location.get('shape',{}).get('links',[]):
        points=[[round(float(p['lng']),6),round(float(p['lat']),6)] for p in link['points']]
        if len(points)<2: raise ValueError('Short shape link')
        if any(not(-180<=x<=180 and -90<=y<=90) for x,y in points): raise ValueError('Invalid coordinates')
        lines.append(points)
    if not lines: raise ValueError('Missing shape')
    geometry={'type':'MultiLineString','coordinates':lines}
    def number(key,lo=0,hi=None,multiplier=1):
        value=flow.get(key)
        if value is None:return None
        value=float(value)
        if not math.isfinite(value) or value<lo or (hi is not None and value>hi):
            raise ValueError('Invalid numeric field')
        return value*multiplier
    confidence=number('confidence',hi=1)
    basis=('unknown' if confidence is None or confidence==0 else 'real_time' if confidence>.7
           else 'historical' if confidence>.5 else 'speed_limit')
    length=location.get('length')
    if length is not None and (not math.isfinite(float(length)) or float(length)<0):
        raise ValueError('Invalid length')
    return {'segment_key':hashlib.sha256(canonical(geometry).encode()).hexdigest(),
        'description':location.get('description'),'length_m':length,'geometry':geometry,
        'current_speed_kmh':number('speed',multiplier=3.6),
        'free_flow_speed_kmh':number('freeFlow',multiplier=3.6),
        'speed_uncapped_kmh':number('speedUncapped',multiplier=3.6),
        'confidence':confidence,'data_basis':basis,'jam_factor':number('jamFactor',hi=10),
        'traversability':flow.get('traversability'),
        'item_sha256':hashlib.sha256(canonical(row).encode()).hexdigest()}


def response_exit_code(envelope):
    return {401:41,403:43,429:49}.get(envelope.get('http_status'))


def fetch(area,key,slot):
    envelope={'run_id':str(uuid.uuid4()),'area_id':area['id'],'slot_start':slot,
              'request':{'in':area['in'],'locationReferencing':'shape'},'http_status':None,
              'status':'failed','payload':None,'error_type':None}
    try:
        with requests.get(ENDPOINT,params={**envelope['request'],'apiKey':key},
                          timeout=(5,25),stream=True,allow_redirects=False) as response:
            envelope['http_status']=response.status_code
            if response.status_code!=200:
                envelope['error_type']='HTTP_'+str(response.status_code)
            else:
                chunks=[];size=0
                for chunk in response.iter_content(65536):
                    size+=len(chunk)
                    if size>4*1024*1024: raise ValueError('Response too large')
                    chunks.append(chunk)
                body=b''.join(chunks).replace(key.encode(),b'[REDACTED]')
                envelope['payload']=json.loads(body)
                envelope['status']='fetched'
    except (requests.RequestException,ValueError) as exc:
        # Exceptions can contain the apiKey query parameter: log type only.
        envelope['error_type']=type(exc).__name__
    envelope['collected_at']=datetime.now(timezone.utc).isoformat()
    return envelope


def ingest(conn,envelope):
    payload=envelope.get('payload'); status=envelope['status']; updated=None
    rows=[]; rejected=0; errors=Counter()
    if status=='fetched':
        try:
            updated=timestamp(payload['sourceUpdated'])
            if updated.timestamp()>timestamp(envelope['collected_at']).timestamp()+300:
                raise ValueError('Future source clock')
            if not isinstance(payload['results'],list):raise ValueError('Expected results list')
            for item in payload['results']:
                try: rows.append(normalize(item))
                except (KeyError,ValueError,TypeError,OverflowError) as exc:
                    rejected+=1;errors[type(exc).__name__]+=1
            status='partial' if rejected else 'succeeded'
        except (KeyError,ValueError,TypeError) as exc:
            status='schema_error';envelope['error_type']=type(exc).__name__
    digest=hashlib.sha256(canonical(payload).encode()).hexdigest() if payload is not None else None
    inserted=duplicates=0
    with conn.transaction(),conn.cursor() as cur:
        cur.execute('''INSERT INTO here_ingestion_runs
            (run_id,area_id,slot_start,collected_at,source_updated_at,http_status,status,
             payload_sha256,raw_payload,rejected_records,error_type)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(run_id) DO NOTHING RETURNING run_id''',
            (envelope['run_id'],envelope['area_id'],timestamp(envelope['slot_start']),
             timestamp(envelope['collected_at']),updated,envelope.get('http_status'),status,digest,
             Jsonb(payload) if payload is not None else None,rejected,envelope.get('error_type')))
        if cur.fetchone() is None:
            return {'status':'already_ingested','inserted':0,'duplicates':0,'rejected':0}
        if status in ('succeeded','partial'):
            for row in rows:
                # A malformed DB row cannot discard valid observations in the batch.
                try:
                    with conn.transaction():
                        cur.execute('''INSERT INTO here_flow_segments
                            (segment_key,description,length_m,geometry,first_seen_at,last_seen_at)
                            VALUES (%s,%s,%s,ST_SetSRID(ST_GeomFromGeoJSON(%s),4326),%s,%s)
                            ON CONFLICT(segment_key) DO UPDATE SET last_seen_at=EXCLUDED.last_seen_at''',
                            (row['segment_key'],row['description'],row['length_m'],canonical(row['geometry']),
                             timestamp(envelope['collected_at']),timestamp(envelope['collected_at'])))
                        cur.execute('''INSERT INTO here_flow_observations
                            (run_id,segment_key,source_updated_at,collected_at,current_speed_kmh,
                             free_flow_speed_kmh,speed_uncapped_kmh,confidence,data_basis,jam_factor,
                             traversability,item_sha256) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                            ON CONFLICT(segment_key,source_updated_at,item_sha256) DO NOTHING''',
                            (envelope['run_id'],row['segment_key'],updated,timestamp(envelope['collected_at']),
                             row['current_speed_kmh'],row['free_flow_speed_kmh'],row['speed_uncapped_kmh'],
                             row['confidence'],row['data_basis'],row['jam_factor'],row['traversability'],row['item_sha256']))
                        inserted+=cur.rowcount; duplicates+=1-cur.rowcount
                except psycopg.Error:
                    rejected+=1;status='partial';errors['database_row_rejected']+=1
        cur.execute('''UPDATE here_ingestion_runs SET inserted_records=%s,duplicate_records=%s,
            rejected_records=%s,status=%s WHERE run_id=%s''',(inserted,duplicates,rejected,status,envelope['run_id']))
    return {'status':status,'inserted':inserted,'duplicates':duplicates,'rejected':rejected,
            'source_updated_at':updated.isoformat() if updated else None,'quality_errors':dict(errors)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--area',default='ben_thanh')
    parser.add_argument('--slot')
    parser.add_argument('--raw-dir',type=Path,default=Path('/raw'))
    parser.add_argument('--replay',type=Path)
    args=parser.parse_args()
    args.raw_dir.mkdir(parents=True,exist_ok=True)
    database=os.environ['DATABASE_URL']
    # Replay any completed spool file that was not acknowledged after DB commit.
    pending=[args.replay] if args.replay else sorted(args.raw_dir.glob('*.pending.json.gz'))[:20]
    with psycopg.connect(database,autocommit=True,connect_timeout=10,
                         options='-c statement_timeout=30000 -c lock_timeout=10000') as conn:
        for path in pending:
            envelope=json.loads(gzip.decompress(path.read_bytes()))
            result=ingest(conn,envelope)
            if path.name.endswith('.pending.json.gz'):
                path.rename(path.with_name(path.name.replace('.pending.json.gz','.stored.json.gz')))
            print(json.dumps({'replay_run':envelope['run_id'],**result}),flush=True)
        if args.replay:return 0
        key=os.environ.get('HERE_API')
        if not key:raise SystemExit('HERE_API is missing')
        area=next(a for a in json.loads((ROOT/'data/here_areas.json').read_text()) if a['id']==args.area)
        now=datetime.now(timezone.utc)
        slot=args.slot or datetime.fromtimestamp(int(now.timestamp())//900*900,timezone.utc).isoformat()
        envelope=fetch(area,key,slot)
        path=args.raw_dir/(envelope['run_id']+'.pending.json.gz')
        temporary=path.with_suffix('.tmp')
        temporary.write_bytes(gzip.compress(canonical(envelope).encode()))
        temporary.chmod(0o600);temporary.replace(path)
        access_exit=response_exit_code(envelope)
        try:result=ingest(conn,envelope)
        except psycopg.Error:
            # Durable raw spool remains pending; still report the provider's
            # stop response if recording that response in PostgreSQL fails.
            if access_exit:return access_exit
            raise
        path.rename(path.with_name(path.name.replace('.pending.json.gz','.stored.json.gz')))
        print(json.dumps({'run_id':envelope['run_id'],'area':args.area,**result}),flush=True)
        return access_exit or (0 if result['status']=='succeeded' else 1)


if __name__=='__main__':
    try:raise SystemExit(main())
    except (psycopg.Error,requests.RequestException) as exc:
        raise SystemExit('HERE collector failed: '+type(exc).__name__) from None
