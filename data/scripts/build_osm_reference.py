"""Download a bounded OSM drive graph and preserve one physical edge per geometry."""

import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import osmnx as ox
import requests

ROOT=Path(__file__).resolve().parents[2]


def clean(value):
    if isinstance(value,list):return [clean(v) for v in value]
    if hasattr(value,'item'):return clean(value.item())
    if isinstance(value,(str,int,float,bool)) or value is None:return value
    return str(value)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--overpass-get',action='store_true',help='Use a bounded XML GET if the usual OSMnx POST times out')
    parser.add_argument('--osm-json',type=Path,help='Replay a real archived Overpass JSON response offline')
    parser.add_argument('--bbox',nargs=4,type=float,metavar=('WEST','SOUTH','EAST','NORTH'))
    args=parser.parse_args();folder=args.output;folder.mkdir(parents=True,exist_ok=True)
    bbox=tuple(args.bbox or (106.685,10.760,106.712,10.785))
    ox.settings.requests_timeout=45
    ox.settings.cache_folder=str(ROOT/'data/raw/osmnx_cache')
    ox.settings.http_user_agent='DACN-multisource-reference/1.0'
    ox.settings.log_console=False
    base_at=None;source_fetched_at=None
    if args.osm_json:
        if not args.bbox:parser.error('--bbox is required to retain archived query scope')
        payload=json.loads(args.osm_json.read_text())
        base_at=payload.get('osm3s',{}).get('timestamp_osm_base')
        survey=args.osm_json.parent/'survey.json'
        if survey.exists():source_fetched_at=json.loads(survey.read_text())['sources']['osm']['fetched_at']
        tree=ET.Element('osm',version='0.6',generator='DACN archived Overpass replay')
        positions={};ways=[]
        allowed={'motorway','trunk','primary','secondary','tertiary','unclassified','residential','living_street'}
        for item in payload['elements']:
            tags=item.get('tags',{})
            if item['type']!='way' or tags.get('highway','').removesuffix('_link') not in allowed:continue
            if tags.get('area')=='yes' or tags.get('access')=='private' or tags.get('motor_vehicle')=='no':continue
            if len(item['nodes'])!=len(item['geometry']):raise ValueError('OSM node/geometry count mismatch')
            for node,point in zip(item['nodes'],item['geometry']):positions[node]=point
            ways.append(item)
        for node,point in positions.items():
            ET.SubElement(tree,'node',id=str(node),lat=str(point['lat']),lon=str(point['lon']))
        for item in ways:
            way=ET.SubElement(tree,'way',id=str(item['id']))
            for node in item['nodes']:ET.SubElement(way,'nd',ref=str(node))
            for key,value in item.get('tags',{}).items():ET.SubElement(way,'tag',k=key,v=str(value))
        raw=folder/'reference.osm';ET.ElementTree(tree).write(raw,encoding='utf-8',xml_declaration=True)
        graph=ox.graph_from_xml(raw,simplify=True,retain_all=True)
    elif args.overpass_get:
        west,south,east,north=bbox
        query=('[out:xml][timeout:25];(way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street)(_link)?$"]'
               '["area"!="yes"]["access"!="private"]["motor_vehicle"!="no"]'
               f'({south},{west},{north},{east});>;);out body;')
        response=requests.get('https://overpass-api.de/api/interpreter',params={'data':query},
                              headers={'User-Agent':ox.settings.http_user_agent},timeout=(5,40))
        response.raise_for_status()
        if len(response.content)>15*1024*1024:raise ValueError('OSM sample too large')
        tree=ET.fromstring(response.content)
        if tree.find('remark') is not None:raise ValueError('Overpass incomplete result')
        meta=tree.find('meta');base_at=meta.get('osm_base') if meta is not None else None
        raw=folder/'reference.osm';raw.write_bytes(response.content)
        graph=ox.graph_from_xml(raw,simplify=True,retain_all=True)
    else:
        graph=ox.graph_from_bbox(bbox,network_type='drive',retain_all=True,truncate_by_edge=True)
    ox.save_graphml(graph,filepath=folder/'reference.graphml')
    edges=ox.graph_to_gdfs(graph,nodes=False)
    records={}
    for (u,v,k),row in edges.iterrows():
        coords=[[round(x,7),round(y,7)] for x,y in row.geometry.coords]
        # Dedup the reversed copies of a bidirectional centerline, preserving metadata.
        if tuple(map(tuple,coords))>tuple(map(tuple,reversed(coords))):coords.reverse()
        ids=row['osmid'] if isinstance(row['osmid'],list) else [row['osmid']]
        grade={tag:clean(row[tag]) for tag in ('layer','bridge','tunnel') if tag in row and str(row[tag])!='nan'}
        key=hashlib.sha256(json.dumps([sorted(map(str,ids)),grade,coords],sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if key not in records:
            tags={name:clean(row[name]) for name in ('osmid','name','highway','lanes','oneway','maxspeed','bridge','tunnel','layer')
                  if name in row and str(row[name])!='nan'}
            records[key]={'edge_key':key,'geometry':{'type':'LineString','coordinates':coords},
                          'tags':tags,'directed_edges':[]}
        records[key]['directed_edges'].append([int(u),int(v),int(k)])
    content=(folder/'reference.graphml').read_bytes()
    data={'snapshot_id':hashlib.sha256(content).hexdigest(),
          'fetched_at':source_fetched_at or datetime.now(timezone.utc).isoformat(),'bbox_wsen':bbox,
          'built_at':datetime.now(timezone.utc).isoformat(),
          'osm_base_at':base_at,'download_method':'archived_json_replay' if args.osm_json else 'bounded_xml_get' if args.overpass_get else 'osmnx_drive_query',
          'osmnx_version':ox.__version__,'physical_edges':list(records.values()),
          'graph_nodes':len(graph.nodes),'graph_directed_edges':len(graph.edges),
          'license':'ODbL 1.0','attribution':'© OpenStreetMap contributors',
          'direction_policy':'Physical centerlines; source traffic direction not assumed from coordinate ordering'}
    (folder/'osm_reference.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n')
    print(json.dumps({'output':str(folder),'nodes':len(graph.nodes),'directed_edges':len(graph.edges),
                      'physical_edges':len(records),'snapshot_id':data['snapshot_id']}),flush=True)


if __name__=='__main__':main()
