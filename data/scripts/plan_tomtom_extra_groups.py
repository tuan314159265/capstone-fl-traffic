"""Prepare 3 x 15 OSM road candidates offline; never activate unprobed points."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import LineString,Point
from shapely.ops import transform

ROOT=Path(__file__).resolve().parents[2]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--osm-reference',type=Path,default=ROOT/'data/raw/multisource/20261104_integration/osm_reference.json')
    parser.add_argument('--output',type=Path,default=ROOT/'data/plans/tomtom_extra_45.json')
    args=parser.parse_args()
    reference=json.loads(args.osm_reference.read_text())
    project=Transformer.from_crs(4326,32648,always_xy=True).transform
    inverse=Transformer.from_crs(32648,4326,always_xy=True).transform
    active=[]
    for group in json.loads((ROOT/'infra/aws/collection_groups.json').read_text())['groups']:
        active.extend(Point(*project(p['longitude'],p['latitude'])) for p in json.loads((ROOT/group['points']).read_text()))
    pool=[]
    for edge in reference['physical_edges']:
        tags=edge['tags'];classes=tags.get('highway',[])
        if isinstance(classes,str):classes=[classes]
        if not set(classes)&{'trunk','primary','secondary','tertiary','residential','unclassified'}:continue
        geometry=transform(project,LineString(edge['geometry']['coordinates']))
        if geometry.length<40:continue
        midpoint=geometry.interpolate(.5,normalized=True)
        if any(midpoint.distance(point)<30 for point in active):continue
        pool.append((midpoint,edge))
    chosen=[]
    while pool and len(chosen)<45:
        anchors=[p for p,_ in chosen] or active
        index=max(range(len(pool)),key=lambda i:min(pool[i][0].distance(p) for p in anchors))
        candidate=pool.pop(index)
        if any(candidate[0].distance(point)<15 for point,_ in chosen):continue
        chosen.append(candidate)
    if len(chosen)!=45:raise SystemExit('Not enough distinct offline candidates; active configuration unchanged')
    groups=[]
    for n in range(1,4):
        group={'id':f'extra_{n}','key_env':f'API_TOMTOM_EXTRA_{n}',
               'budget_env':f'TOMTOM_EXTRA_{n}_MONTHLY_REQUEST_BUDGET',
               'budget_state':f'request-budget-extra-{n}.json','points':[]}
        for midpoint,edge in chosen[n-1::3]:
            lon,lat=inverse(midpoint.x,midpoint.y)
            group['points'].append({'planned_id':f'te{n}_{len(group["points"])+1:02d}',
                'latitude':round(lat,7),'longitude':round(lon,7),
                'osm_edge_key':edge['edge_key'],'osm_name':edge['tags'].get('name'),
                'highway':edge['tags'].get('highway'),'oneway':edge['tags'].get('oneway'),
                'tomtom_segment_key':None,'coverage_status':'not_probed'})
        groups.append(group)
    result={'created_at':datetime.now(timezone.utc).isoformat(),'activation_status':'planned_unverified',
            'source':'OpenStreetMap cached road reference','osm_snapshot_id':reference['snapshot_id'],
            'osm_fetched_at':reference['fetched_at'],'attribution':reference['attribution'],
            'license':reference['license'],'points':45,'groups':groups,
            'next_step':'Provide 3 independent account keys; probe coverage with counted requests, deduplicate returned TomTom segments, replace rejected candidates, then deploy. This file is not collector input.'}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print('Planned 45 OSM candidates in 3 groups; API calls=0; active configuration unchanged')


if __name__=='__main__':main()
