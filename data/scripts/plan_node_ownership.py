"""Propose two research workloads; preserve segment aliases and collector configuration.

This offline inventory is NOT a train/test split, heterogeneity measurement or
change to API credentials. The current 90-point inventory has 82 segment keys.
"""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

# Mix old/new cohorts across both people rather than confounding owner with age.
A_POINT_TARGETS={'ben_thanh':7,'traffic':7,'traffic_flow':8,'extra_1':8,'extra_2':8,'extra_3':7}


def propose(points, weather, seed=42):
    if len(points)!=90 or len({p['query_point_id'] for p in points})!=90:
        raise ValueError('This proposal requires the frozen 90-point inventory')
    clusters=defaultdict(list)
    for point in points:clusters[point['segment_key']].append(point)
    if len(clusters)!=82:raise ValueError('Segment inventory changed; revisit the 41/41 target')
    groups=defaultdict(list)
    for key,items in sorted(clusters.items()):
        cohorts={p['collection_group'] for p in items}
        if len(cohorts)!=1:raise ValueError('Cross-cohort aliases need a joint allocation policy')
        groups[next(iter(cohorts))].append((key,items))
    if set(groups)!=set(A_POINT_TARGETS):raise ValueError('Unexpected collection groups')
    owner={}
    for group,atoms in sorted(groups.items()):
        total=[p for _,items in atoms for p in items]
        if len(total)!=15:raise ValueError('Expected 15 points per collector group')
        target=A_POINT_TARGETS[group]
        # Bến Thành aliases reduce eight point IDs to shared segment candidates.
        client_target=3 if group=='ben_thanh' else target
        def tags(items):
            return Counter(t for p in items for t in
                [('frc',p.get('functional_road_class') or 'unknown'),('weather',weather[p['query_point_id']])])
        all_tags=tags(total);best=None
        for mask in range(1<<len(atoms)):
            if mask.bit_count()!=client_target:continue
            chosen=[atom for i,atom in enumerate(atoms) if mask&(1<<i)]
            selected=[p for _,items in chosen for p in items]
            if len(selected)!=target:continue
            counts=tags(selected)
            score=sum((counts[k]-v*target/15)**2/max(1,v) for k,v in all_tags.items())
            keys=[key for key,_ in chosen]
            tie=hashlib.sha256((str(seed)+'|'+'|'.join(keys)).encode()).hexdigest()
            candidate=(score,tie,keys)
            if best is None or candidate[:2]<best[:2]:best=candidate
        if best is None:raise ValueError('No allocation respects point and client targets')
        for key,_ in atoms:owner[key]='A' if key in best[2] else 'B'
    rows=[{**{k:v for k,v in p.items() if k!='geometry'},'owner':owner[p['segment_key']],
           'client_candidate_id':p['segment_key'],'weather_cell_id':weather[p['query_point_id']]}
          for p in sorted(points,key=lambda p:(owner[p['segment_key']],p['collection_group'],p['query_point_id']))]
    assert Counter(r['owner'] for r in rows)=={'A':45,'B':45}
    assert Counter(owner.values())=={'A':41,'B':41}
    assert all(len({r['owner'] for r in rows if r['segment_key']==key})==1 for key in clusters)
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources',type=Path,required=True)
    parser.add_argument('--weather-grid',type=Path,default=Path('data/weather_grid.json'))
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--seed',type=int,default=42)
    args=parser.parse_args();raw=args.sources.read_bytes();source=json.loads(raw)
    grid=json.loads(args.weather_grid.read_text());weather={a['query_point_id']:a['cell_id'] for a in grid['assignments']}
    rows=propose(source['tomtom_points'],weather,args.seed)
    summary={person:{'points':sum(r['owner']==person for r in rows),
        'segment_candidates':len({r['segment_key'] for r in rows if r['owner']==person}),
        'groups':dict(Counter(r['collection_group'] for r in rows if r['owner']==person)),
        'road_classes':dict(Counter(r['functional_road_class'] for r in rows if r['owner']==person))}
        for person in ['A','B']}
    args.output.mkdir(parents=True,exist_ok=True)
    manifest={'created_at':datetime.now(timezone.utc).isoformat(),'source_exported_at':source['exported_at'],
        'source_sha256':hashlib.sha256(raw).hexdigest(),'weather_config_version':grid['version'],'seed':args.seed,
        'status':'proposed_research_ownership_only','summary':summary,
        'policy':'Whole segment-key clusters stay with one owner; 45 points/41 segment candidates each; mix collection cohorts, balance FRC/weather metadata. No measured heterogeneity or training eligibility claim.',
        'points':rows}
    (args.output/'ownership.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    with (args.output/'points.csv').open('w',newline='') as f:
        fields=['owner','query_point_id','name','collection_group','segment_key','functional_road_class','weather_cell_id','latitude','longitude']
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
    profile_fields=['owner','segment_key','point_ids','collection_groups','functional_road_class','weather_cell_ids',
        'profile_status','profile_train_start','profile_train_end','valid_slots','train_windows','coverage',
        'largest_gap_slots','speed_mean_kmh','speed_std_kmh','normalized_speed_mean','rush_hour_drop',
        'js_vs_equal_client_reference','acf_lag1','seasonality_day','drift_js_matched_hours',
        'freshness_minutes','mean_confidence','weather_coverage','osm_mapping_status']
    with (args.output/'node_profiles_template.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=profile_fields);writer.writeheader()
        for key in sorted({r['segment_key'] for r in rows}):
            items=[r for r in rows if r['segment_key']==key]
            writer.writerow({'owner':items[0]['owner'],'segment_key':key,
                'point_ids':'|'.join(r['query_point_id'] for r in items),
                'collection_groups':'|'.join(sorted({r['collection_group'] for r in items})),
                'functional_road_class':items[0]['functional_road_class'],
                'weather_cell_ids':'|'.join(sorted({r['weather_cell_id'] for r in items})),
                'profile_status':'pending_frozen_train_timeseries'})
    print(json.dumps({'output':str(args.output),'summary':summary,'alias_owner_overlap':0,'training_changed':False},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
