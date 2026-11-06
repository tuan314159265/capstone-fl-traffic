"""Build versioned TomTom-to-OSM chains from one frozen export; never calls providers."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from pyproj import Transformer
from shapely.geometry import Point,shape
from shapely.ops import transform
from shapely.strtree import STRtree
from src.data.tomtom_osm import POLICY,match_segment


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    args=parser.parse_args();folder=args.input
    content=(folder/'sources.json').read_bytes();data=json.loads(content)
    project=Transformer.from_crs(4326,32648,always_xy=True).transform
    edges=[{**e,'line':transform(project,shape(e['geometry']))} for e in data['osm_edges']]
    nodes={int(n['node_id']):Point(*project(n['longitude'],n['latitude'])) for n in data['osm_nodes']}
    index=STRtree([e['line'] for e in edges])
    bbox=data['osm']['metadata'].get('bbox_wsen')
    if not bbox:raise SystemExit('OSM scope bbox missing; cannot distinguish outside coverage')
    west,south,east,north=bbox
    rows=[]
    for p in data['tomtom_points']:
        common={'query_point_id':p['query_point_id'],'segment_id':p['segment_id'],
                'tomtom_segment_key':p['segment_key'],'observation_id':p['observation_id'],
                'observation_collected_at':p['collected_at'],'name':p['name']}
        empty={'geometry_status':'not_matched','direction_status':'unverified','osm_forward_allowed':False,
               'osm_reverse_allowed':False,'score':None,'edges':[],'metrics':{},'alternatives':[]}
        if not p.get('geometry'):result={**empty,'status':'source_missing'}
        elif not(west<=p['longitude']<=east and south<=p['latitude']<=north):result={**empty,'status':'outside_osm_scope'}
        else:
            geometry=transform(project,shape(p['geometry']))
            nearby=[edges[int(i)] for i in index.query(geometry.buffer(POLICY['search_m']))]
            result=match_segment(geometry,nearby,nodes)
            if result['edges']:
                point=Point(*project(p['longitude'],p['latitude']))
                selected_keys={e['osm_edge_key'] for e in result['edges']}
                result['metrics']['query_distance_m']=min(e['line'].distance(point) for e in nearby if e['edge_key'] in selected_keys)
        rows.append({**common,**result})
    result={'schema_version':1,'built_at':datetime.now(timezone.utc).isoformat(),
            'source_exported_at':data['exported_at'],'source_sha256':hashlib.sha256(content).hexdigest(),
            'osm_snapshot_id':data['osm']['snapshot_id'],'policy':POLICY,'mappings':rows,
            'summary':{'points':len(rows),'statuses':dict(Counter(r['status'] for r in rows)),
                       'geometry_pass':sum(r['geometry_status']=='geometry_pass' for r in rows),
                       'multi_edge_points':sum(len(r['edges'])>1 for r in rows),
                       'automatically_direction_verified':0},
            'limitations':['OSM coverage is bounded to the stored snapshot.','Spatial scores are heuristic, not probabilities.',
                          'OSM one-way restrictions do not independently prove TomTom flow travel direction.',
                          'No HERE data, speed averaging, duplicated training labels or training changes.']}
    output=folder/'crosswalk.json';output.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n')
    import csv
    with (folder/'crosswalk.csv').open('w') as file:
        writer=csv.DictWriter(file,fieldnames=['query_point_id','tomtom_segment_key','status','geometry_status','edge_count','score','coverage','direction_status'])
        writer.writeheader()
        for r in rows:writer.writerow({k:r.get(k) for k in ('query_point_id','tomtom_segment_key','status','geometry_status','score','direction_status')}|{'edge_count':len(r['edges']),'coverage':r['metrics'].get('coverage')})
    print(json.dumps(result['summary'],indent=2),flush=True)


if __name__=='__main__':main()
