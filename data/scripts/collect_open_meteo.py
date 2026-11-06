"""Bounded current model-weather collection; original response is stored before DB ingestion."""
from datetime import datetime,timezone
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
FIELDS='temperature_2m,relative_humidity_2m,precipitation,rain,weather_code,wind_speed_10m'


def atomic(path,value):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value)+'\n');tmp.chmod(0o600);tmp.replace(path)


def reserve(state,now,config,cell_id):
    path=state/'request-budget.json';value=json.loads(path.read_text()) if path.exists() else {}
    month=now.strftime('%Y-%m');day=now.strftime('%Y-%m-%d');hour=now.strftime('%Y-%m-%dT%H');slot=int(now.timestamp())//900
    if value.get('_paused'):return False,'account_paused'
    if value.get('_slots',{}).get(cell_id)==slot:return False,'already_attempted_slot'
    for key,limit in ((month,config['monthly_cap']),(day,config['daily_cap']),(hour,config['hourly_cap'])):
        if value.get(key,0)>=limit:return False,'budget_reached'
    for key in (month,day,hour):value[key]=value.get(key,0)+1
    value.setdefault('_slots',{})[cell_id]=slot;atomic(path,value)
    return True,None


def normalize(payload,collected_at):
    current=payload['current'];units=payload['current_units']
    expected={'temperature_2m':'°C','relative_humidity_2m':'%','precipitation':'mm','rain':'mm','wind_speed_10m':'km/h'}
    if any(units.get(k)!=v for k,v in expected.items()):raise ValueError('Unexpected weather units')
    if isinstance(current['time'],bool) or not isinstance(current['time'],(int,float)):raise ValueError('Unix source time required')
    observed=datetime.fromtimestamp(current['time'],timezone.utc)
    if observed>collected_at or (collected_at-observed).total_seconds()>2700:raise ValueError('Future or stale weather')
    interval=current['interval']
    if not isinstance(interval,int) or not 0<interval<=3600:raise ValueError('Invalid weather interval')
    def number(name,lo,hi):
        value=current.get(name)
        if value is None:return None
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not lo<=value<=hi:raise ValueError('Invalid weather number')
        return float(value)
    code=number('weather_code',0,99)
    if code is not None and code!=int(code):raise ValueError('Weather code must be an integer')
    latitude=payload['latitude'];longitude=payload['longitude']
    if not -90<=latitude<=90 or not -180<=longitude<=180:raise ValueError('Invalid model grid coordinates')
    return {'observed_at':observed,'interval_seconds':interval,'temperature_c':number('temperature_2m',-90,65),
        'relative_humidity_pct':number('relative_humidity_2m',0,100),'precipitation_mm':number('precipitation',0,1000),
        'rain_mm':number('rain',0,1000),'wind_speed_kmh':number('wind_speed_10m',0,500),
        'weather_code':int(code) if code is not None else None,'model_latitude':latitude,'model_longitude':longitude}


def ingest(conn,envelope):
    payload=envelope.get('payload');digest=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest() if payload else None
    status='failed';error=envelope.get('error_type');row=None
    if envelope['http_status']==200:
        try:row=normalize(payload,datetime.fromisoformat(envelope['collected_at']));status='succeeded'
        except (ValueError,TypeError,KeyError,OverflowError):status='invalid_payload';error='normalization_failed'
    with conn.transaction(),conn.cursor() as cur:
        cur.execute('''INSERT INTO weather_ingestion_runs(run_id,cell_id,slot_start,collected_at,http_status,status,error_type,payload_sha256,raw_payload)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(run_id) DO NOTHING RETURNING run_id''',
            (envelope['run_id'],envelope['cell_id'],envelope['slot_start'],envelope['collected_at'],envelope['http_status'],status,error,digest,Jsonb(payload)))
        if cur.fetchone() is None:return 'already_ingested'
        if row:
            names=list(row)
            cur.execute('''INSERT INTO weather_observations(run_id,cell_id,collected_at,payload_sha256,
                observed_at,interval_seconds,temperature_c,relative_humidity_pct,precipitation_mm,rain_mm,wind_speed_kmh,weather_code,model_latitude,model_longitude)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(cell_id,observed_at,payload_sha256) DO NOTHING''',
                (envelope['run_id'],envelope['cell_id'],envelope['collected_at'],digest,*[row[n] for n in names]))
    return status


def main():
    import fcntl
    state=Path('/state');state.mkdir(exist_ok=True);raw=state/'raw';raw.mkdir(exist_ok=True)
    config=json.loads((ROOT/'infra/aws/weather_watcher.json').read_text())
    grid=json.loads((ROOT/'data/weather_grid.json').read_text());now=datetime.now(timezone.utc)
    if (state/'disabled.json').exists() or now>=datetime.fromisoformat(config['collection_end_utc']):return 0
    with (state/'watcher.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return 0
        with psycopg.connect(os.environ['DATABASE_URL'],connect_timeout=5,options='-c statement_timeout=15000') as conn:
            with conn.transaction(),conn.cursor() as cur:
                for c in grid['cells']:
                    cur.execute('INSERT INTO weather_cells(cell_id,location,cell_size_degrees) VALUES (%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s) ON CONFLICT DO NOTHING',(c['cell_id'],c['longitude'],c['latitude'],c['cell_size_degrees']))
                for a in grid['assignments']:
                    cur.execute('INSERT INTO weather_point_assignments(config_version,query_point_id,cell_id) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING',(grid['version'],a['query_point_id'],a['cell_id']))
            for path in sorted(raw.glob('*.pending.json.gz'))[:100]:
                ingest(conn,json.loads(gzip.decompress(path.read_bytes())));path.rename(path.with_name(path.name.replace('.pending.','.stored.')))
            outcomes=[]
            with requests.Session() as session:
                for cell in grid['cells']:
                    now=datetime.now(timezone.utc)
                    if now>=datetime.fromisoformat(config['collection_end_utc']):break
                    allowed,reason=reserve(state,now,config,cell['cell_id'])
                    if not allowed:outcomes.append({'cell':cell['cell_id'],'status':reason});continue
                    slot=datetime.fromtimestamp(int(now.timestamp())//900*900,timezone.utc).isoformat()
                    envelope={'run_id':str(uuid.uuid4()),'cell_id':cell['cell_id'],'slot_start':slot,'http_status':None,'payload':None,'error_type':None}
                    try:
                        response=session.get('https://api.open-meteo.com/v1/forecast',params={'latitude':cell['latitude'],'longitude':cell['longitude'],
                            'current':FIELDS,'timezone':'UTC','timeformat':'unixtime','wind_speed_unit':'kmh','forecast_days':1},timeout=(5,12),allow_redirects=False)
                        envelope['http_status']=response.status_code
                        if response.status_code==200:
                            if len(response.content)>1024*1024:raise ValueError('Weather payload too large')
                            envelope['payload']=response.json()
                        else:envelope['error_type']='HTTP_'+str(response.status_code)
                    except (requests.RequestException,ValueError):envelope['error_type']='request_failed'
                    envelope['collected_at']=datetime.now(timezone.utc).isoformat()
                    path=raw/(envelope['run_id']+'.pending.json.gz');tmp=path.with_suffix('.tmp');tmp.write_bytes(gzip.compress(json.dumps(envelope).encode()));tmp.chmod(0o600);tmp.replace(path)
                    status=ingest(conn,envelope);path.rename(path.with_name(path.name.replace('.pending.','.stored.')))
                    outcomes.append({'cell':cell['cell_id'],'status':status})
                    if envelope['http_status'] in (401,403,429):
                        budget=json.loads((state/'request-budget.json').read_text());budget['_paused']={'http_status':envelope['http_status'],'at':envelope['collected_at']};atomic(state/'request-budget.json',budget);break
            failed=any(o['status'] in ('failed','invalid_payload') for o in outcomes)
            atomic(state/'status.json',{'updated_at':datetime.now(timezone.utc).isoformat(),'status':'failed' if failed else 'completed','cells':outcomes,'config_version':grid['version'],'caps':config})
            print(json.dumps({'weather_cells':len(outcomes),'succeeded':sum(o['status']=='succeeded' for o in outcomes)}),flush=True)
    return int(failed)


if __name__=='__main__':raise SystemExit(main())
