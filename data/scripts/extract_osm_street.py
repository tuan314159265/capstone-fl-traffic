"""Extract a named street's OSMnx endpoints and directed edges in a bounded area."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import unicodedata


ROOT = Path(__file__).resolve().parents[2]


def normalized(value):
    return unicodedata.normalize('NFC', str(value)).casefold()


def main():
    import osmnx as ox

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', default='Võ Văn Ngân')
    parser.add_argument('--bbox', nargs=4, type=float, default=[106.748, 10.838, 106.785, 10.862],
                        metavar=('WEST', 'SOUTH', 'EAST', 'NORTH'))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    west, south, east, north = args.bbox
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        parser.error('Invalid bounding box')
    if (east-west) * (north-south) > .01:
        parser.error('This sampling script only accepts small areas')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder = args.output or ROOT / 'data/raw/osm_streets' / stamp
    folder.mkdir(parents=True, exist_ok=True)
    ox.settings.use_cache = True
    ox.settings.cache_folder = str(ROOT / 'data/raw/osmnx_cache')
    ox.settings.requests_timeout = 45
    ox.settings.log_console = False
    ox.settings.http_user_agent = 'DACN-traffic-research-street-survey/1.0'
    started = datetime.now(timezone.utc).isoformat()
    graph = ox.graph_from_bbox(tuple(args.bbox), network_type='drive', simplify=True,
                               retain_all=True, truncate_by_edge=True)
    nodes, edges = ox.graph_to_gdfs(graph)
    def matches(value):
        names = value if isinstance(value, list) else [value]
        return any(normalized(args.name) in normalized(name) for name in names)
    if 'name' not in edges:
        raise SystemExit('No edge name attributes in this area')
    selected = edges.loc[edges['name'].map(matches)].copy()
    if selected.empty:
        raise SystemExit('No matching street in bounded area')
    ids = sorted(set(selected.index.get_level_values('u')) | set(selected.index.get_level_values('v')))
    selected_nodes = nodes.loc[ids].copy()
    (folder / 'nodes.geojson').write_text(selected_nodes.to_json(), encoding='utf-8')
    (folder / 'edges.geojson').write_text(selected.to_json(), encoding='utf-8')
    selected_nodes.drop(columns='geometry').to_csv(folder / 'nodes.csv')
    ox.save_graphml(graph, filepath=folder / 'area.graphml')
    report = {
        'street_filter': args.name, 'requested_bbox_wsen': args.bbox,
        'started_at': started, 'completed_at': datetime.now(timezone.utc).isoformat(),
        'osmnx_version': ox.__version__, 'network_type': 'drive', 'simplify': True,
        'retain_all': True, 'truncate_by_edge': True,
        'area_nodes': len(nodes), 'area_directed_edges': len(edges),
        'selected_directed_edges': len(selected), 'selected_endpoint_nodes': len(ids),
        'endpoint_node_ids': list(map(int, ids)),
        'edge_fields': list(selected.columns),
        'not_fl_clients': 'Endpoint graph nodes are not yet matched to HERE/TomTom observations',
        'source': 'OpenStreetMap via Overpass; graph may include cached responses',
        'attribution': '© OpenStreetMap contributors, ODbL 1.0',
        'license_url': 'https://www.openstreetmap.org/copyright',
        'stored_in_database': False,
    }
    (folder / 'summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'endpoint_node_ids'}, ensure_ascii=False, indent=2))
    print('Saved: '+str(folder))


if __name__ == '__main__':
    main()
