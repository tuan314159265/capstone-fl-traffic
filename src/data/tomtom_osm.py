"""Auditable full-segment OSM chains; no traffic direction is inferred from shape order."""
from collections import defaultdict
import math
from statistics import median

from shapely.geometry import LineString,Point
from shapely.ops import linemerge,unary_union
from src.data.spatial_fusion import parts,tangent

POLICY={'version':'tomtom_osm_chain_v1','crs':'EPSG:32648','search_m':30,
        'coverage_buffer_m':20,'minimum_coverage':.9,'maximum_mean_distance_m':15,
        'maximum_distance_m':30,'maximum_uncovered_gap_m':10,'maximum_axis_p90_degrees':25,
        'ambiguity_margin':.08,'minimum_edge_overlap_m':8,'topology_endpoint_tolerance_m':2}


def angle(a,b):return abs((a-b+math.pi/2)%math.pi-math.pi/2)*180/math.pi


def metrics(source,reference):
    fragments=parts(reference)
    if not fragments:return {'score':0,'coverage':0,'accepted':False}
    buffer=reference.buffer(POLICY['coverage_buffer_m'],cap_style=2)
    coverage=min(1,source.intersection(buffer).length/source.length)
    samples=[source.interpolate(i/max(1,min(1500,math.ceil(source.length/8))),normalized=True)
             for i in range(max(1,min(1500,math.ceil(source.length/8)))+1)]
    distances=[reference.distance(p) for p in samples]
    angles=sorted(angle(tangent(source,p),tangent(min(fragments,key=lambda f:f.distance(p)),p)) for p in samples)
    p90=angles[int(.9*(len(angles)-1))];mean=sum(distances)/len(distances)
    gap=max((p.length for p in parts(source.difference(buffer))),default=0)
    accepted=(coverage>=POLICY['minimum_coverage'] and mean<=POLICY['maximum_mean_distance_m']
              and max(distances)<=POLICY['maximum_distance_m'] and gap<=POLICY['maximum_uncovered_gap_m']
              and p90<=POLICY['maximum_axis_p90_degrees'])
    return {'coverage':coverage,'mean_distance_m':mean,'maximum_distance_m':max(distances),
            'longest_uncovered_gap_m':gap,'axis_p90_degrees':p90,
            'score':.55*coverage+.3*math.exp(-mean/15)+.15*max(0,1-p90/90),'accepted':accepted}


def edge_candidate(source,edge,nodes):
    geometry=edge['line']
    clipped=parts(geometry.intersection(source.buffer(POLICY['search_m'],cap_style=2)))
    if sum(p.length for p in clipped)<POLICY['minimum_edge_overlap_m']:return None
    positions=[p.interpolate(f,normalized=True) for p in clipped for f in (.2,.5,.8)]
    angles=[angle(tangent(source,p),tangent(geometry,p)) for p in positions]
    if median(angles)>25 or max(angles)>40:return None
    refs=edge.get('directed_edges',[])
    if not refs:return {**edge,'topology_ok':False,'u':None,'v':None}
    u,v=map(int,refs[0][:2]);a,b=nodes.get(u),nodes.get(v)
    if a is None or b is None or u==v:return {**edge,'topology_ok':False,'u':u,'v':v}
    start,end=Point(geometry.coords[0]),Point(geometry.coords[-1])
    forward=max(start.distance(a),end.distance(b))<=POLICY['topology_endpoint_tolerance_m']
    reverse=max(start.distance(b),end.distance(a))<=POLICY['topology_endpoint_tolerance_m']
    return {**edge,'topology_ok':forward or reverse,'u':u,'v':v,'geometry_forward':forward}


def match_segment(source,edges,nodes):
    base={'status':'osm_unmatched','geometry_status':'not_matched','direction_status':'unverified',
          'direction_basis':'TomTom travel direction is not proved by coordinate order',
          'osm_forward_allowed':False,'osm_reverse_allowed':False,'score':None,
          'metrics':{},'edges':[],'alternatives':[]}
    if source.geom_type!='LineString' or not source.is_valid or source.length<10 or not source.is_simple:
        return {**base,'status':'source_geometry_unsupported'}
    candidates=[candidate for e in edges if (candidate:=edge_candidate(source,e,nodes)) is not None]
    if not candidates:return base
    by_key={e['edge_key']:e for e in candidates};adj=defaultdict(list)
    for e in candidates:
        if e['topology_ok']:
            adj[e['u']].append(e['edge_key']);adj[e['v']].append(e['edge_key'])
    remaining=set(by_key);components=[]
    while remaining:
        stack=[min(remaining)];component=[]
        while stack:
            key=stack.pop()
            if key not in remaining:continue
            remaining.remove(key);edge=by_key[key];component.append(edge)
            if edge['topology_ok']:
                stack.extend(k for n in (edge['u'],edge['v']) for k in adj[n] if k in remaining)
        components.append(component)
    results=[]
    for component in components:
        incidence=defaultdict(list)
        for e in component:
            if e['topology_ok']:
                incidence[e['u']].append(e);incidence[e['v']].append(e)
        endpoints=[n for n,es in incidence.items() if len(es)==1]
        simple=(all(e['topology_ok'] for e in component) and len(endpoints)==2 and all(len(es)<=2 for es in incidence.values()))
        ordered=[];forward=reverse=False
        if simple:
            current=min(endpoints,key=lambda n:nodes[n].distance(Point(source.coords[0])))
            visited=set();forward=reverse=True
            while len(visited)<len(component):
                edge=next(e for e in incidence[current] if e['edge_key'] not in visited)
                other=edge['v'] if current==edge['u'] else edge['u']
                permitted={(int(u),int(v)) for u,v,*_ in edge['directed_edges']}
                allowed_forward=(current,other) in permitted;allowed_reverse=(other,current) in permitted
                forward=forward and allowed_forward;reverse=reverse and allowed_reverse
                shape_forward=(current==edge['u'])==edge['geometry_forward']
                ordered.append({**edge,'forward':shape_forward,'u':current,'v':other,
                                'forward_allowed':allowed_forward,'reverse_allowed':allowed_reverse})
                visited.add(edge['edge_key']);current=other
        else:ordered=[{**e,'forward':None,'forward_allowed':False,'reverse_allowed':False} for e in component]
        union=unary_union([e['line'] for e in component])
        reference=linemerge(union) if union.geom_type!='LineString' else union
        fit=metrics(source,reference)
        fit.update({'topology_simple':simple,'edge_count':len(component),
                    'oneway_tags':[e['tags'].get('oneway') for e in ordered]})
        if any(e['tags'].get('oneway') is True and e['forward_allowed'] and e['reverse_allowed'] for e in ordered):
            forward=reverse=False;fit['direction_metadata_conflict']=True
        results.append({'metrics':fit,'score':fit['score'],'simple':simple,'forward':forward,'reverse':reverse,'edges':ordered})
    results.sort(key=lambda r:(r['metrics']['accepted'] and r['simple'],r['score']),reverse=True)
    best=results[0]
    alternatives=[r for r in results[1:] if r['metrics']['coverage']>=.8 and best['score']-r['score']<POLICY['ambiguity_margin']]
    fit=best['metrics'];geometry_pass=fit['accepted'] and best['simple']
    if not fit['accepted']:status='partial_coverage' if fit['coverage']>=.15 else 'geometry_mismatch'
    elif not best['simple']:status='review_topology'
    elif alternatives:status='ambiguous'
    elif not best['forward'] and not best['reverse']:status='review_osm_direction'
    else:status='review_direction'
    lengths=[source.intersection(e['line'].buffer(20,cap_style=2)).length for e in best['edges']]
    total=sum(lengths)
    selected=[{'osm_edge_key':e['edge_key'],'sequence':i,'from_node_id':e['u'],'to_node_id':e['v'],
               'geometry_forward':e['forward'],'forward_allowed':e['forward_allowed'],'reverse_allowed':e['reverse_allowed'],
               'covered_tomtom_m':length,'reference_weight':length/total if total else 0,'tags':e['tags']}
              for i,(e,length) in enumerate(zip(best['edges'],lengths))]
    return {**base,'status':status,'geometry_status':'geometry_pass' if geometry_pass else 'geometry_incomplete',
            'score':best['score'],'osm_forward_allowed':best['forward'],'osm_reverse_allowed':best['reverse'],
            'metrics':fit,'edges':selected,'alternatives':[{'score':r['score'],'metrics':r['metrics'],
                'edge_keys':[e['edge_key'] for e in r['edges']]} for r in results[1:4]]}
