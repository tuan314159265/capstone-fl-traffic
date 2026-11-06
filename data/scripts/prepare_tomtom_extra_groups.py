"""Probe 3 fixed accounts for 15 new TomTom segments each, with durable receipts."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import random
import sys
import time
import uuid

from pyproj import Transformer
import requests
from shapely.geometry import LineString,Point
from shapely.ops import transform
from collect_tomtom import load_env_file,fetch_flow,flow_coordinates,stable_segment_key,TomTomAccessError

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'infra/aws'))
from deploy_flow_group_ssm import ssm,py

EXTRAS=[('extra_1','API_TOMTOM_2'),('extra_2','API_TOMTOM_TRAFFIC_2'),('extra_3','API_TOMTOM_TRAFFIC_FLOW_2')]


def main():
    import os
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--max-requests-per-group',type=int,default=150)
    args=parser.parse_args()
    load_env_file()
    names=['API_TOMTOM','API_TOMTOM_TRAFFIC','API_TOMTOM_TRAFFIC_FLOW']+[name for _,name in EXTRAS]
    keys=[os.environ.get(name) for name in names]
    if not all(keys) or len(set(keys))!=6:raise SystemExit('Need six nonempty, distinct credentials')
    query="SELECT COALESCE(json_agg(segment_key),'[]'::json) FROM road_segments WHERE provider='tomtom'"
    source="import subprocess;print(subprocess.check_output("+repr(['docker','exec','capstone-traffic-db','psql','-X','-q','-t','-A','-U','traffic_dashboard','-d','capstone_traffic','-c',query])+",text=True))"
    known=set(json.loads(ssm([py(source)],'Read existing TomTom segment keys before expansion',timeout=60)))
    baseline=set(known)
    plan=json.loads((ROOT/'data/plans/tomtom_extra_45.json').read_text())
    state_dir=ROOT/'infra/aws/.state';state_dir.mkdir(exist_ok=True)
    month=datetime.now(timezone.utc).strftime('%Y-%m')
    to_utm=Transformer.from_crs(4326,32648,always_xy=True).transform
    to_wgs=Transformer.from_crs(32648,4326,always_xy=True).transform
    folder=ROOT/'data/raw/tomtom_extra_probes';folder.mkdir(parents=True,exist_ok=True)
    receipts={}
    for gid,name in EXTRAS:
        path=state_dir/(gid+'-probe-receipt.json')
        receipt=json.loads(path.read_text()) if path.exists() else {
            'receipt_id':str(uuid.uuid4()),'month_utc':month,'attempts':0,'selected':[],
            'key_fingerprint':hashlib.sha256(os.environ[name].encode()).hexdigest(),'candidate_cursor':0,'attempt_log':[]}
        if receipt['month_utc']!=month:raise SystemExit('Archive previous-month probe receipt before continuing')
        if receipt['key_fingerprint']!=hashlib.sha256(os.environ[name].encode()).hexdigest():raise SystemExit('Credential changed since receipt; review accounting')
        receipts[gid]=receipt
        known.update(p['provider_config']['initial_segment_key'] for p in receipt['selected'])
    for group_index,(gid,name) in enumerate(EXTRAS):
        receipt=receipts[gid];path=state_dir/(gid+'-probe-receipt.json');key=os.environ[name]
        def persist():
            temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n');temporary.chmod(0o600);temporary.replace(path)
        persist()
        if receipt.get('paused'):raise SystemExit(gid+' paused after provider access error; review account')
        candidates=[{**p,'kind':'osm'} for p in plan['groups'][group_index]['points']]
        wide=[]
        for i in range(10):
            for j in range(12):
                lat=10.69+i*.027+group_index*.003;lon=106.55+j*.027+group_index*.003
                wide.append({'latitude':lat,'longitude':lon,'kind':'metro_grid'})
        random.Random(42+group_index).shuffle(wide)
        ordered=[]
        while wide:
            index=max(range(len(wide)),key=lambda i:min(
                (wide[i]['latitude']-p['latitude'])**2+(wide[i]['longitude']-p['longitude'])**2 for p in ordered)) if ordered else 0
            ordered.append(wide.pop(index))
        candidates+=ordered
        def request(point):
            if receipt['attempts']>=args.max_requests_per_group:raise RuntimeError('probe_budget_reached')
            # Reserve before HTTP, including unsuccessful probes and rechecks.
            receipt['attempts']+=1
            entry={'latitude':point['latitude'],'longitude':point['longitude'],'status':'reserved'}
            receipt['attempt_log'].append(entry);persist()
            time.sleep(.26)
            with requests.Session() as session:flow,_=fetch_flow(session,key,{'intersection_id':gid+'_probe',**point})
            (folder/f'{gid}_{receipt["attempts"]:04d}.json').write_text(json.dumps(flow)+'\n')
            entry['status']='fetched';persist()
            return flow,entry
        while len(receipt['selected'])<15 and receipt['candidate_cursor']<len(candidates):
            if receipt['attempts']>=args.max_requests_per_group:break
            candidate=candidates[receipt['candidate_cursor']];receipt['candidate_cursor']+=1;persist()
            try:
                flow,entry=request(candidate)
                line=flow_coordinates(flow);segment=stable_segment_key(line)
                road=transform(to_utm,LineString(line));position=Point(*to_utm(candidate['longitude'],candidate['latitude']))
                distance=road.distance(position)
                if segment in known:entry['status']='duplicate';persist();continue
                if distance>2500:entry['status']='too_far';persist();continue
                closest=road.interpolate(road.project(position));lon,lat=to_wgs(closest.x,closest.y)
                point={'latitude':lat,'longitude':lon}
                flow,entry=request(point);line=flow_coordinates(flow);segment=stable_segment_key(line)
                snap=transform(to_utm,LineString(line)).distance(closest)
                confidence=flow.get('confidence')
                if segment in known:entry['status']='duplicate_recheck'
                elif snap>25:entry['status']='recheck_too_far'
                elif confidence is None or confidence<.7:entry['status']='low_confidence'
                else:
                    entry['status']='accepted';number=len(receipt['selected'])+1
                    selected={'intersection_id':f'te{group_index+1}_{number:02d}',
                        'name':f'HCMC bổ sung {chr(68+group_index)}{number:02d}',
                        'city':'Ho Chi Minh City','country_code':'VN','latitude':lat,'longitude':lon,
                        'approach_label':'road_point','assigned_provider':'tomtom','acquisition_mode':'flow_segment',
                        'provider_config':{'collection_group':gid,'credential_env':name,'initial_segment_key':segment,
                            'coverage_checked_at':datetime.now(timezone.utc).isoformat(),'initial_snap_distance_m':round(snap,2),
                            'coordinate_status':'Position on returned TomTom road rechecked; road name unverified',
                            'candidate_source':candidate['kind'],'osm_candidate_edge':candidate.get('osm_edge_key')}}
                    receipt['selected'].append(selected);known.add(segment)
                persist()
                print(f'group={gid} attempts={receipt["attempts"]} result={entry["status"]} selected={len(receipt["selected"])}/15',flush=True)
            except TomTomAccessError as exc:
                receipt['paused']={'http_status':exc.status_code};persist()
                raise SystemExit(gid+' stopped after HTTP '+str(exc.status_code)) from None
            except (RuntimeError,ValueError,requests.RequestException):
                receipt['attempt_log'][-1]['status']='failed';persist()
        if len(receipt['selected'])!=15:raise SystemExit(gid+' has fewer than 15 validated segments; active configuration unchanged')
        target=ROOT/f'data/sample_tomtom_{gid}_15.json'
        target.write_text(json.dumps(receipt['selected'],ensure_ascii=False,indent=2)+'\n')
        print(f'group={gid} validated=15 probe_attempts={receipt["attempts"]}',flush=True)
    chosen=[p for receipt in receipts.values() for p in receipt['selected']]
    new_keys={p['provider_config']['initial_segment_key'] for p in chosen}
    assert len(chosen)==len(new_keys)==45 and not new_keys&baseline
    result={'validated_points':45,'new_distinct_segment_keys':45,'overlap_old_segments':0,
            'baseline_segments':len(baseline),'groups':[{'id':gid,'key_env':name,'points':f'data/sample_tomtom_{gid}_15.json',
            'budget_env':f'TOMTOM_EXTRA_{i+1}_MONTHLY_REQUEST_BUDGET','budget_state':f'request-budget-extra-{i+1}.json',
            'probe_receipt':gid+'-probe-receipt.json','probe_attempts':receipts[gid]['attempts']}
            for i,(gid,name) in enumerate(EXTRAS)]}
    (state_dir/'extra-groups-preparation.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2),flush=True)


if __name__=='__main__':main()
