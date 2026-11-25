"""Read-only live data/service audit through SSM; no provider calls or service changes.

The database session uses traffic_dashboard plus an explicit READ ONLY transaction.
Only whitelisted state values are emitted; no keys, passwords, auth cookies or raw
provider payloads enter the report. JSON is saved locally, not to the remote DB.
"""
import argparse
import base64
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path

from deploy_flow_group_ssm import ssm, py

ROOT=Path(__file__).resolve().parents[2]

REMOTE=r'''
import base64,datetime,gzip,json,os,pathlib,re,subprocess
root=pathlib.Path('/opt/capstone-traffic');state=pathlib.Path('/var/lib/capstone-traffic')
groups=json.loads((root/'infra/aws/collection_groups.json').read_text())['groups']
active=[]
for group in groups:
    for p in json.loads((root/group['points']).read_text()):
        active.append((p['intersection_id']+':'+p['approach_label'],group['id']))
assert len(active)==len({p[0] for p in active})
quote=lambda value:"'"+value.replace("'","''")+"'"
values=','.join('('+quote(p)+','+quote(g)+')' for p,g in active)
sql="""
WITH active(query_point_id,collection_group) AS (VALUES __ACTIVE__),
clock AS (SELECT now() t,floor((extract(epoch FROM now())-180)/900)::bigint last_slot),
scoped AS MATERIALIZED (
 SELECT a.collection_group,o.query_point_id,o.observation_id,o.segment_id,r.segment_key,
        o.collected_at,o.current_speed_kmh,o.confidence,
        round(extract(epoch FROM o.collected_at)/900)::bigint slot,
        COALESCE(o.current_speed_kmh>=0 AND o.current_speed_kmh<'Infinity'::float8
         AND o.confidence BETWEEN 0.7 AND 1 AND o.collected_at<=c.t
         AND abs(extract(epoch FROM o.collected_at)-round(extract(epoch FROM o.collected_at)/900)*900)<=180,FALSE) good
 FROM active a JOIN traffic_observations o USING(query_point_id)
 JOIN road_segments r USING(segment_id) CROSS JOIN clock c WHERE o.provider='tomtom'
), latest AS (
 SELECT DISTINCT ON(query_point_id) * FROM scoped ORDER BY query_point_id,collected_at DESC,observation_id DESC
), point_totals AS (
 SELECT a.query_point_id,a.collection_group,count(s.observation_id) raw_rows,
 min(s.collected_at) first_at,max(s.collected_at) last_at,
 count(DISTINCT s.segment_id) history_segments,
 count(DISTINCT s.slot) FILTER(WHERE good) valid_slots,
 count(*) FILTER(WHERE NOT good) rejected_rows,
 count(DISTINCT s.slot) FILTER(WHERE s.slot BETWEEN c.last_slot-95 AND c.last_slot) raw_slots_24h,
 count(DISTINCT s.slot) FILTER(WHERE good AND s.slot BETWEEN c.last_slot-95 AND c.last_slot) valid_slots_24h,
 count(DISTINCT s.slot) FILTER(WHERE good AND s.slot BETWEEN c.last_slot-671 AND c.last_slot) valid_slots_7d
 FROM active a LEFT JOIN scoped s USING(query_point_id) CROSS JOIN clock c
 GROUP BY a.query_point_id,a.collection_group
), per_group AS (
 SELECT p.collection_group,count(*) configured_points,sum(p.raw_rows) raw_rows,
 min(p.first_at) first_at,max(p.last_at) latest_at,
 round(min(p.valid_slots_24h)/96.0*100,2) min_qc_coverage_24h_pct,
 round(avg(p.valid_slots_24h)/96.0*100,2) mean_qc_coverage_24h_pct,
 round(avg(p.raw_slots_24h)/96.0*100,2) mean_raw_coverage_24h_pct,
 round(avg(p.valid_slots_7d)/672.0*100,2) mean_qc_coverage_7d_pct,
 min(p.raw_rows) min_rows_per_point,max(p.raw_rows) max_rows_per_point,
 count(*) FILTER(WHERE p.last_at>c.t-interval '30 minutes') fresh_points_30m,
 count(*) FILTER(WHERE p.valid_slots_7d>=605) points_qc_7d_at_least_90pct,
 sum(p.rejected_rows) rejected_rows,
 (SELECT count(DISTINCT l.segment_key) FROM latest l WHERE l.collection_group=p.collection_group) current_segments
 FROM point_totals p CROSS JOIN clock c GROUP BY p.collection_group
), segment_slots AS (
 SELECT segment_id,slot FROM scoped WHERE good GROUP BY segment_id,slot
), islands AS (
 SELECT *,slot-row_number() OVER(PARTITION BY segment_id ORDER BY slot) island FROM segment_slots
), runs AS (
 SELECT segment_id,count(*) n FROM islands GROUP BY segment_id,island
), candidates AS (
 SELECT segment_id,max(n) longest_run,sum(greatest(n-8,0)) windows_15m,
 sum(greatest(n-11,0)) windows_60m FROM runs GROUP BY segment_id
), daily AS (
 SELECT collection_group,(collected_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS local_date,
 count(*) raw_rows,count(*) FILTER(WHERE good) valid_rows
 FROM scoped WHERE collected_at>=now()-interval '9 days'
 GROUP BY collection_group,(collected_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date
), wxlatest AS (
 SELECT DISTINCT ON(cell_id) * FROM weather_observations ORDER BY cell_id,collected_at DESC,observation_id DESC
)
SELECT json_build_object(
 'as_of_utc',now(),'db_role',current_user,'db_read_only',current_setting('transaction_read_only'),
 'database_bytes',pg_database_size(current_database()),
 'tomtom',json_build_object(
  'stored_rows',(SELECT count(*) FROM traffic_observations WHERE provider='tomtom'),
  'active_rows',(SELECT count(*) FROM scoped),
  'active_points',(SELECT count(*) FROM active),
  'current_segments',(SELECT count(DISTINCT segment_key) FROM latest),
  'historical_segments',(SELECT count(DISTINCT segment_id) FROM scoped),
  'first_at',(SELECT min(collected_at) FROM scoped),'latest_at',(SELECT max(collected_at) FROM scoped),
  'distinct_segment_slots',(SELECT count(*) FROM segment_slots),
  'duplicate_segment_slots',(SELECT count(*) FROM scoped WHERE good)-(SELECT count(*) FROM segment_slots),
  'points_fresh_30m',(SELECT count(*) FROM latest WHERE collected_at>now()-interval '30 minutes'),
  'points_qc_7d_at_least_90pct',(SELECT count(*) FROM point_totals WHERE valid_slots_7d>=605),
  'candidate_windows_15m',(SELECT sum(windows_15m) FROM candidates),
  'candidate_windows_60m',(SELECT sum(windows_60m) FROM candidates),
  'groups',(SELECT json_agg(row_to_json(g) ORDER BY collection_group) FROM per_group g),
  'daily',(SELECT json_agg(row_to_json(d) ORDER BY local_date,collection_group) FROM daily d),
  'points',(SELECT json_agg(row_to_json(p) ORDER BY collection_group,query_point_id) FROM (
     SELECT p.*,l.confidence latest_confidence,l.current_speed_kmh latest_speed_kmh,
     l.segment_key current_segment_key FROM point_totals p LEFT JOIN latest l USING(query_point_id)) p)),
 'weather',json_build_object(
  'cells',(SELECT count(*) FROM weather_cells),'assignments',(SELECT count(*) FROM weather_point_assignments),
  'rows',(SELECT count(*) FROM weather_observations),'first_at',(SELECT min(collected_at) FROM weather_observations),
  'latest_at',(SELECT max(collected_at) FROM weather_observations),
  'fresh_cells_30m',(SELECT count(*) FROM wxlatest WHERE collected_at>now()-interval '30 minutes'),
  'runs_24h',(SELECT json_object_agg(status,n) FROM (SELECT status,count(*) n FROM weather_ingestion_runs WHERE collected_at>=now()-interval '24 hours' GROUP BY status) z),
  'eligible_latest_tomtom',(SELECT count(*) FROM traffic_weather_latest v JOIN active a USING(query_point_id) WHERE weather_feature_eligible),
  'future_joins',(SELECT count(*) FROM traffic_weather_latest WHERE weather_collected_at>tomtom_collected_at OR weather_observed_at>tomtom_collected_at),
  'daily',(SELECT json_agg(row_to_json(d) ORDER BY local_date) FROM (
     SELECT (collected_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS local_date,count(*) rows,count(DISTINCT cell_id) cells
     FROM weather_observations GROUP BY (collected_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date) d)),
 'osm',json_build_object('snapshots',(SELECT count(*) FROM osm_road_snapshots),
  'edges',(SELECT count(*) FROM osm_road_edges),'nodes',(SELECT count(*) FROM osm_road_nodes),
  'match_statuses',(SELECT json_object_agg(status,n) FROM (SELECT status,count(*) n FROM tomtom_osm_latest GROUP BY status) s),
  'approved_reviews',(SELECT count(*) FROM tomtom_osm_match_reviews WHERE decision='approved')),
 'here',json_build_object('rows',(SELECT count(*) FROM here_flow_observations),'latest_at',(SELECT max(collected_at) FROM here_flow_observations)),
 'coverage_policy',json_build_object('sample_minutes',15,'grace_seconds',180,'end_slot',(SELECT last_slot FROM clock),
  'slots_24h',96,'slots_7d',672,'min_confidence',0.7,
  'note','Fixed common 24h/7d slot windows; missing/off-grid/low-confidence rows reduce QC coverage. Window counts are continuous-history candidates, before split/eligibility.'));
""".replace('__ACTIVE__',values)
query=['docker','exec','capstone-traffic-db','psql','-X','-q','-t','-A','-v','ON_ERROR_STOP=1',
       '-U','traffic_dashboard','-d','capstone_traffic','-c',
       "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY; SET LOCAL statement_timeout='30000ms'; "+sql+' ROLLBACK;']
result=subprocess.run(query,capture_output=True,text=True,timeout=45)
if result.returncode:
    raise RuntimeError('Read-only DB audit failed: '+result.stderr[-900:])
report=json.loads(result.stdout)
assert report['db_role']=='traffic_dashboard' and report['db_read_only']=='on'
def get(command):
    p=subprocess.run(command,capture_output=True,text=True,timeout=12)
    return p.stdout.strip() if p.returncode==0 else 'unavailable'
units=['capstone-collector.timer','capstone-collector.service','capstone-weather.timer','capstone-weather.service',
       'capstone-here.timer','capstone-here.service','capstone-backup.timer','capstone-backup.service','capstone-expiry.timer']
report['units']={u:get(['systemctl','show',u,'--no-pager','-p','ActiveState','-p','SubState','-p','Result',
    '-p','ExecMainStatus','-p','ExecMainExitTimestamp','-p','NextElapseUSecRealtime']) for u in units}
report['containers']=get(['docker','ps','-a','--format','{{.Names}}\t{{.Status}}\t{{.Image}}'])
info={line.split(':')[0]:int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.split(':')[0] in ('MemTotal','MemAvailable','SwapTotal','SwapFree')}
disk=os.statvfs(state)
report['host']={'memory_kib':info,'disk_total_bytes':disk.f_blocks*disk.f_frsize,'disk_available_bytes':disk.f_bavail*disk.f_frsize,'load_average':os.getloadavg()}
now=datetime.datetime.now(datetime.timezone.utc);month=now.strftime('%Y-%m');day=now.strftime('%Y-%m-%d')
budget_names={g['budget_env'] for g in groups};limits={}
for raw in (root/'.env').read_text().splitlines():
    key,sep,value=raw.strip().partition('=')
    if sep and key in budget_names and value.strip().strip('"\'').isdigit():limits[key]=int(value.strip().strip('"\''))
report['tomtom_budgets']=[]
for group in groups:
    path=state/group['budget_state'];budget=json.loads(path.read_text()) if path.exists() else {}
    cap=limits.get(group['budget_env'],18000);used=budget.get(month,0);paused=budget.get('_paused') or {}
    report['tomtom_budgets'].append({'group':group['id'],'month_utc':month,'reserved_attempts':used,'local_cap':cap,
        'remaining_attempts':max(0,cap-used),'remaining_full_cycles':max(0,(cap-used)//15),
        'paused':bool(paused),'pause':{k:paused[k] for k in ('http_status','since_utc','reason') if k in paused}})
weather=state/'weather';budget_path=weather/'request-budget.json'
if budget_path.exists():
    budget=json.loads(budget_path.read_text());paused=budget.get('_paused') or {}
    report['weather_budget']={'month_utc':month,'reserved_month':budget.get(month,0),'day_utc':day,
        'reserved_day':budget.get(day,0),'paused':bool(paused),
        'pause':{k:paused[k] for k in ('http_status','at') if k in paused}}
weather_status=weather/'status.json'
if weather_status.exists():
    data=json.loads(weather_status.read_text());counts={}
    for cell in data.get('cells',[]):counts[cell.get('status','unknown')]=counts.get(cell.get('status','unknown'),0)+1
    report['weather_watcher']={'updated_at':data.get('updated_at'),'status':data.get('status'),'last_cell_outcomes':counts,
        'pending_spool':len(list((weather/'raw').glob('*.pending.json.gz'))),'disabled_marker':(weather/'disabled.json').exists()}
report['here_disabled_marker']=(state/'here/disabled.json').exists()
snapshot=state/'web-snapshot/traffic-snapshot.json'
if snapshot.exists():
    data=json.loads(snapshot.read_text());report['dashboard']={'synced_at':data.get('synced_at'),'latest_data_at':data.get('stats',{}).get('latest_utc')}
training=state/'training.json'
if training.exists():
    data=json.loads(training.read_text());wanted=('run_id','status','started_at','finished_at','completed_at','test_mae_kmh','selected_round','snapshot_rows','num_clients','reason','updated_at')
    slim=lambda x:{k:v for k,v in x.items() if k in wanted and isinstance(v,(str,int,float,bool,type(None)))}
    report['training']={'keys':list(data),'summary':slim(data)}
    for key in ('current','latest','last_success','latest_run'):
        if isinstance(data.get(key),dict):report['training'][key]=slim(data[key])
    if isinstance(data.get('history'),list):report['training']['history']=[slim(x) for x in data['history'][-3:] if isinstance(x,dict)]
bench=state/'reports.json'
if bench.exists():
    data=json.loads(bench.read_text());b=data.get('benchmark',{});q=data.get('quality',{})
    report['benchmark']={k:b.get(k) for k in ('run_id','generated_at','clients','sizes','snapshot_sha256','train_targets_before','test_targets_from')}
    report['benchmark']['methods']=[x.get('id') for x in b.get('methods',[])]
    report['benchmark']['raw_rows']=q.get('raw_rows')
backups=pathlib.Path('/var/backups/capstone-traffic')
if backups.exists():
    files=sorted((p for p in backups.iterdir() if p.is_file()),key=lambda p:p.stat().st_mtime,reverse=True)[:4]
    report['backups']=[{'name':p.name,'bytes':p.stat().st_size,'modified_at':datetime.datetime.fromtimestamp(p.stat().st_mtime,datetime.timezone.utc).isoformat()} for p in files]
payload=json.dumps(report,separators=(',',':')).encode();encoded=base64.b64encode(gzip.compress(payload)).decode()
if len(encoded)>21000:raise RuntimeError('Audit too large for bounded SSM output')
print('AUDIT_SHA256='+__import__('hashlib').sha256(payload).hexdigest())
print('AUDIT_B64='+encoded)
'''


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,help='Local JSON report path')
    args=parser.parse_args()
    compile(REMOTE,'remote-read-only-audit','exec')
    output=ssm([py(REMOTE)],'Read-only data, quota, watcher and host audit',timeout=120)
    digest=output.split('AUDIT_SHA256=',1)[1].splitlines()[0]
    payload=gzip.decompress(base64.b64decode(output.split('AUDIT_B64=',1)[1].splitlines()[0]))
    if hashlib.sha256(payload).hexdigest()!=digest:raise RuntimeError('Incomplete audit response')
    report=json.loads(payload)
    path=args.output or ROOT/'infra/aws/.state'/('data-audit-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():raise FileExistsError('Choose a new report path instead of overwriting an audit')
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');path.chmod(0o600)
    summary={k:v for k,v in report.items() if k not in ('containers','units','host','tomtom')}
    summary['tomtom']={k:v for k,v in report['tomtom'].items() if k not in ('points','daily')}
    summary['output']=str(path)
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)


if __name__=='__main__':main()
