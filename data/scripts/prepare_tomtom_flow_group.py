"""Select 15 spatially spread, distinct TomTom segments from a local OSM graph."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random
import uuid

import osmnx as ox
from pyproj import Transformer
import requests
from shapely.geometry import LineString, Point
from shapely.ops import transform

from collect_tomtom import load_env_file, fetch_flow, flow_coordinates, stable_segment_key

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--graph', type=Path)
    parser.add_argument('--wide-region', action='store_true', help='Spread points across metropolitan HCMC')
    parser.add_argument('--max-requests', type=int, default=45)
    args = parser.parse_args()
    load_env_file()
    key = os.environ.get('API_TOMTOM_TRAFFIC_FLOW')
    if not key:
        raise SystemExit('API_TOMTOM_TRAFFIC_FLOW is missing')
    if key in (os.environ.get('API_TOMTOM'), os.environ.get('API_TOMTOM_TRAFFIC')):
        raise SystemExit('New key equals an existing group key; independent budget cannot be assumed')
    groups = json.loads((ROOT/'infra/aws/collection_groups.json').read_text())['groups']
    known = set()
    for group in groups:
        if group['id'] != 'traffic_flow':
            for point in json.loads((ROOT/group['points']).read_text()):
                value = point.get('provider_config', {}).get('initial_segment_key')
                if value:
                    known.add(value)
    if not args.wide_region and not args.graph:
        parser.error('--graph or --wide-region is required')
    edges = ox.graph_to_gdfs(ox.load_graphml(args.graph), nodes=False).to_crs(32648) if args.graph else []
    to_wgs = Transformer.from_crs(32648,4326,always_xy=True).transform
    to_utm = Transformer.from_crs(4326,32648,always_xy=True).transform
    candidates, coordinates = [], set()
    for _, edge in edges.iterrows() if args.graph else []:
        classes = edge['highway'] if isinstance(edge['highway'], list) else [edge['highway']]
        if not set(classes) & {'trunk','primary','secondary','tertiary','residential'}:
            continue
        if edge.geometry.length < 80:
            continue
        p = edge.geometry.interpolate(.5, normalized=True)
        cell = (round(p.x,1),round(p.y,1))
        if cell in coordinates:
            continue
        coordinates.add(cell)
        lon,lat = to_wgs(p.x,p.y)
        name = edge.get('name')
        if isinstance(name,list): name=' / '.join(map(str,name))
        if not isinstance(name,str): name='OSM road (unnamed)'
        candidates.append({'x':p.x,'y':p.y,'latitude':lat,'longitude':lon,'osm_name':name})
    if args.wide_region:
        candidates=[]
        for lat in (10.70,10.74,10.78,10.82,10.86,10.90):
            for lon in (106.56,106.61,106.66,106.71,106.76,106.81):
                x,y=to_utm(lon,lat)
                candidates.append({'x':x,'y':y,'latitude':lat,'longitude':lon,'osm_name':'HCMC flow cohort road'})
    # Deterministic farthest-point ordering prevents all probes falling on one street.
    random.Random(42).shuffle(candidates)
    ordered = []
    while candidates and len(ordered)<args.max_requests:
        index = max(range(len(candidates)), key=lambda i:min(
            (candidates[i]['x']-p['x'])**2+(candidates[i]['y']-p['y'])**2 for p in ordered)) if ordered else 0
        ordered.append(candidates.pop(index))
    state = ROOT/'infra/aws/.state'
    state.mkdir(parents=True,exist_ok=True)
    receipt_path = state/'flow-probe-receipt.json'
    month = datetime.now(timezone.utc).strftime('%Y-%m')
    receipt = json.loads(receipt_path.read_text()) if receipt_path.exists() else {}
    if receipt and receipt['month_utc'] != month:
        raise SystemExit('Previous-month probe receipt must be archived first')
    if not receipt:
        receipt = {'receipt_id':str(uuid.uuid4()),'month_utc':month,'attempts':0}
    selected, attempts = [], []
    folder=ROOT/'data/raw/flow_group_probes'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder.mkdir(parents=True,exist_ok=True)
    def persist():
        tmp=receipt_path.with_suffix('.tmp')
        tmp.write_text(json.dumps(receipt)+'\n'); tmp.chmod(0o600); tmp.replace(receipt_path)
        (folder/'audit.json').write_text(json.dumps({'attempts':attempts,'selected':selected},ensure_ascii=False,indent=2)+'\n')
    def request(point):
        if len(attempts)>=args.max_requests:
            raise RuntimeError('Bounded request count reached')
        receipt['attempts']+=1
        persist()
        entry={'latitude':point['latitude'],'longitude':point['longitude'],'status':'pending'}
        attempts.append(entry)
        with requests.Session() as session:
            flow,_=fetch_flow(session,key,point)
        (folder/f'response_{len(attempts):02d}.json').write_text(json.dumps(flow)+'\n')
        entry['status']='fetched'
        return flow,entry
    for candidate in ordered:
        point = {'intersection_id':f'probe_{len(attempts)+1}', **candidate}
        try:
            flow,entry=request(point)
            line=flow_coordinates(flow)
            segment_key=stable_segment_key(line)
            road=transform(to_utm,LineString(line))
            snap=road.distance(Point(candidate['x'],candidate['y']))
            if args.wide_region and segment_key not in known and 0<snap<=2500:
                # Arbitrary sample points may move onto the returned road. Re-query
                # this actual coordinate before publishing it as a checked point.
                entry.update(status='repositioning',segment_key=segment_key,snap_distance_m=round(snap,2))
                closest=road.interpolate(road.project(Point(candidate['x'],candidate['y'])))
                lon,lat=to_wgs(closest.x,closest.y)
                candidate={**candidate,'latitude':lat,'longitude':lon,'x':closest.x,'y':closest.y}
                flow,entry=request({'intersection_id':point['intersection_id'],**candidate})
                line=flow_coordinates(flow); segment_key=stable_segment_key(line)
                snap=transform(to_utm,LineString(line)).distance(closest)
            reason = 'duplicate' if segment_key in known else 'snap_too_far' if snap>150 else 'accepted'
            entry.update(segment_key=segment_key,snap_distance_m=round(snap,2),status=reason)
            if reason=='accepted':
                known.add(segment_key)
                selected.append({'intersection_id':f'tf_{len(selected)+1:02d}',
                    'name':(f'HCMC flow cohort point {len(selected)+1:02d}' if args.wide_region else candidate['osm_name']+' · Thủ Đức'), 'city':'Ho Chi Minh City','country_code':'VN',
                    'latitude':candidate['latitude'],'longitude':candidate['longitude'],
                    'approach_label':'road_point','assigned_provider':'tomtom','acquisition_mode':'flow_segment',
                    'provider_config':{'collection_group':'traffic_flow','credential_env':'API_TOMTOM_TRAFFIC_FLOW',
                        'initial_segment_key':segment_key,'coverage_checked_at':datetime.now(timezone.utc).isoformat(),
                        'initial_snap_distance_m':round(snap,2),
                        'coordinate_status':'Point positioned on returned road geometry and rechecked; road name unverified' if args.wide_region else 'OSM edge midpoint; TomTom coverage checked; provider road name unverified'}})
            print(f'probe={len(attempts)} result={reason} selected={len(selected)}',flush=True)
        except (RuntimeError,ValueError,requests.RequestException) as exc:
            if attempts: attempts[-1].update(status='failed',error_type=type(exc).__name__)
            print(f'probe={len(attempts)} result=failed type={type(exc).__name__}',flush=True)
        persist()
        if len(attempts)>=args.max_requests and len(selected)<15:
            break
        if len(selected)==15:
            output=ROOT/'data/sample_tomtom_flow_15.json'
            output.write_text(json.dumps(selected,ensure_ascii=False,indent=2)+'\n')
            print(f'Saved {len(selected)} distinct segments to {output}; receipt_attempts={receipt["attempts"]}',flush=True)
            return
    raise SystemExit('Could not find 15 distinct covered segments within bounded request budget')


if __name__=='__main__':
    main()
