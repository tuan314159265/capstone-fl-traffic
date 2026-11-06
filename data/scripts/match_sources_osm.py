"""Build auditable point-to-OSM-to-HERE candidates from real frozen geometry."""

import argparse
from collections import Counter
from datetime import datetime,timezone
import csv
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from pyproj import Transformer
from shapely.geometry import Point,mapping,shape
from shapely.ops import transform
from shapely.strtree import STRtree
from src.data.spatial_fusion import alignment,oneway_resolved,parts,patch


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    args=parser.parse_args();folder=args.input
    sources=json.loads((folder/'sources.json').read_text());osm=json.loads((folder/'osm_reference.json').read_text())
    project=Transformer.from_crs(4326,32648,always_xy=True).transform
    unproject=Transformer.from_crs(32648,4326,always_xy=True).transform
    reference=[transform(project,shape(row['geometry'])) for row in osm['physical_edges']]
    index=STRtree(reference)
    here_lines=[];here_keys=[]
    live_path=folder/'active_here_keys.json'
    live=json.loads(live_path.read_text()) if live_path.exists() else None
    for row in sources['here_segments']:
        if live and row['key'] not in live['active_keys']:continue
        for line in parts(transform(project,shape(row['geometry']))):
            here_lines.append(line);here_keys.append(row['key'])
    here_index=STRtree(here_lines)
    center=transform(project,Point(106.698,10.7722))
    results=[];features=[]
    for point in sources['tomtom_points']:
        q=transform(project,Point(point['longitude'],point['latitude']))
        result={'query_point_id':point['query_point_id'],'tomtom_segment_key':point['segment_key'],
                'status':'outside_here_scope','osm_edge_key':None,'here_segment_key':None,
                'score':None,'query_distance_m':None,'tomtom_alignment':None,'here_alignment':None,
                'direction_resolved':False,'candidates':[]}
        if q.distance(center)>1000:
            results.append(result);continue
        west,south,east,north=osm['bbox_wsen']
        if not(west<=point['longitude']<=east and south<=point['latitude']<=north):
            result['status']='outside_osm_scope';results.append(result);continue
        tt=parts(transform(project,shape(point['geometry'])))
        candidates=[]
        for j in index.query(q.buffer(25)):
            j=int(j);line=reference[j]
            if line.distance(q)>25 or line.length<20:continue
            local=patch(line,q)
            if local.geom_type!='LineString' or local.length<15:continue
            t_fit=max((alignment(local,p) for p in tt),key=lambda v:v['score'],default=None)
            fits={}
            for k in here_index.query(local.buffer(30)):
                k=int(k);fit=alignment(local,here_lines[k])
                if fit is None or not fit['accepted']:continue
                key=here_keys[k]
                if key not in fits or fit['score']>fits[key]['score']:fits[key]=fit
            best=sorted(fits.items(),key=lambda kv:kv[1]['score'],reverse=True)
            for key,h_fit in best[:2]:
                score=.45*h_fit['score']+.4*(t_fit['score'] if t_fit else 0)+.15*max(0,1-line.distance(q)/25)
                candidates.append({'osm_edge_key':osm['physical_edges'][j]['edge_key'],'here_segment_key':key,
                    'score':score,'query_distance_m':line.distance(q),'tomtom_alignment':t_fit,
                    'here_alignment':h_fit,'direction_resolved':oneway_resolved(osm['physical_edges'][j]),
                    'reference_index':j})
        candidates.sort(key=lambda c:(bool(c['tomtom_alignment'] and c['tomtom_alignment']['accepted']),c['score']),reverse=True)
        if not candidates:
            nearby=[int(j) for j in index.query(q.buffer(25)) if reference[int(j)].distance(q)<=25]
            result['status']='here_unmatched' if nearby else 'osm_unmatched'
            if nearby:
                j=min(nearby,key=lambda n:reference[n].distance(q))
                result['osm_edge_key']=osm['physical_edges'][j]['edge_key']
                result['query_distance_m']=reference[j].distance(q)
        else:
            best=candidates[0]
            result.update({k:v for k,v in best.items() if k!='reference_index'})
            result['candidates']=[{k:v for k,v in c.items() if k!='reference_index'} for c in candidates[:3]]
            alternatives=[c for c in candidates[1:] if c['tomtom_alignment'] and c['tomtom_alignment']['accepted']
                          and (c['osm_edge_key'],c['here_segment_key'])!=(best['osm_edge_key'],best['here_segment_key'])]
            if not best['tomtom_alignment'] or not best['tomtom_alignment']['accepted']:
                result['status']='tomtom_geometry_mismatch'
            elif alternatives and best['score']-alternatives[0]['score']<.08:
                result['status']='ambiguous'
            else:
                result['status']='matched_oneway' if best['direction_resolved'] else 'review_direction'
            features.append({'type':'Feature','geometry':mapping(transform(unproject,patch(reference[best['reference_index']],q))),
                'properties':{'query_point_id':point['query_point_id'],'status':result['status'],'score':best['score']}})
        results.append(result)
    runs=sources['here_runs'];now=datetime.fromisoformat(sources['exported_at'])
    first=min(datetime.fromisoformat(r['collected_at']).timestamp() for r in runs)
    offset=sources.get('watcher_config',{}).get('fetch_offset_after_slot_seconds',0)
    start=(int(first)//900+1)*900;end=int((now.timestamp()-offset-180)//900)*900
    expected=set(range(start,end+1,900))
    successful={int(datetime.fromisoformat(r['slot_start']).timestamp()) for r in runs if r['status']=='succeeded'}
    missing=sorted(expected-successful)
    age=[(datetime.fromisoformat(r['collected_at'])-datetime.fromisoformat(r['source_updated_at'])).total_seconds()
         for r in runs if r.get('source_updated_at')]
    audit={'exported_at':sources['exported_at'],'run_statuses':dict(Counter(r['status'] for r in runs)),
           'expected_regular_slots':len(expected),'missing_regular_slots':[datetime.fromtimestamp(s,timezone.utc).isoformat() for s in missing],
           'pending_raw':sources['pending_raw'],'latest_source_age_seconds':age[-1] if age else None,
           'max_source_age_seconds':max(age) if age else None,'here_totals':sources['here_totals'],
           'watcher_budget':sources['watcher_budget'],'units':sources['units']}
    result={'schema_version':1,'generated_at':datetime.now(timezone.utc).isoformat(),
            'method':'point_local_overlap_axis_v1','scope':'HERE Ben Thanh circle 1000m',
            'osm':osm,'source_geometry_sha256':hashlib.sha256((folder/'sources.json').read_bytes()).hexdigest(),
            'active_here_geometry_as_of':live['as_of'] if live else None,
            'watcher_audit':audit,'mappings':results,'status_counts':dict(Counter(r['status'] for r in results)),
            'score_note':'Heuristic spatial score, not calibrated probability. No automatic speed averaging.',
            'time_policy':'HERE feature must have been collected before TomTom anchor; no nearest-future join.'}
    (folder/'integration.json').write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n')
    (folder/'mapping.geojson').write_text(json.dumps({'type':'FeatureCollection','features':features},ensure_ascii=False)+'\n')
    with (folder/'mapping.csv').open('w') as f:
        names=['query_point_id','status','osm_edge_key','here_segment_key','score','query_distance_m','direction_resolved']
        writer=csv.DictWriter(f,fieldnames=names,extrasaction='ignore');writer.writeheader();writer.writerows(results)
    (folder/'watcher_audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(json.dumps({'statuses':result['status_counts'],'watcher_audit':audit},ensure_ascii=False,indent=2),flush=True)


if __name__=='__main__':main()
