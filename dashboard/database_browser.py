"""Bounded, read-only database explorer on the private Compose network."""
from datetime import date, datetime, timezone
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import threading
from urllib.parse import parse_qs, urlparse

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

# Public data relations only. No arbitrary SQL, relation, schema or LIMIT input.
RELATIONS = {
    'sample_intersections': ('Điểm giao thông', 'TomTom', ['created_at', 'intersection_id']),
    'sample_query_points': ('Tọa độ lấy mẫu', 'TomTom', ['created_at', 'query_point_id']),
    'data_source_assignments': ('Phân công nguồn dữ liệu', 'TomTom', ['updated_at', 'intersection_id']),
    'road_segments': ('Đoạn đường TomTom', 'TomTom', ['last_seen_at', 'segment_id']),
    'traffic_observations': ('Quan sát tốc độ TomTom', 'TomTom', ['collected_at', 'observation_id']),
    'provider_events': ('Sự kiện giao thông · bảng dự phòng', 'TomTom', ['collected_at', 'event_id']),
    'here_ingestion_runs': ('Lần thu thập HERE', 'HERE', ['collected_at', 'run_id']),
    'here_flow_segments': ('Đoạn đường HERE', 'HERE', ['last_seen_at', 'segment_key']),
    'here_flow_observations': ('Quan sát tốc độ HERE', 'HERE', ['collected_at', 'observation_id']),
    'osm_road_snapshots': ('Phiên bản bản đồ OSM', 'OSM', ['fetched_at', 'snapshot_id']),
    'osm_road_edges': ('Hình học và thuộc tính đường', 'OSM', ['snapshot_id', 'edge_key']),
    'osm_road_nodes': ('Nút topology OSM · không phải client FL', 'OSM', ['snapshot_id', 'node_id']),
    'traffic_integration_runs': ('Phiên bản ghép dữ liệu', 'Ghép nguồn', ['built_at', 'integration_id']),
    'traffic_source_links': ('Ánh xạ điểm → đoạn đường', 'Ghép nguồn', ['integration_id', 'query_point_id']),
    'traffic_multisource_latest': ('Dữ liệu đa nguồn mới nhất', 'Ghép nguồn', ['tomtom_collected_at', 'query_point_id']),
    'tomtom_osm_match_runs': ('Phiên bản kiểm tra TomTom–OSM', 'Ghép nguồn', ['imported_at','run_id']),
    'tomtom_osm_matches': ('Kết quả hình học và trạng thái hướng', 'Ghép nguồn', ['run_id','query_point_id']),
    'tomtom_osm_match_edges': ('Chuỗi cạnh OSM cho mỗi đoạn TomTom', 'Ghép nguồn', ['run_id','query_point_id','sequence']),
    'tomtom_osm_match_reviews': ('Nhật ký rà soát có bằng chứng', 'Ghép nguồn', ['reviewed_at','review_id']),
    'tomtom_osm_latest': ('Ánh xạ hiện tại và cờ đủ điều kiện', 'Ghép nguồn', ['tomtom_collected_at','query_point_id']),
    'weather_cells': ('Ô gom tọa độ thời tiết', 'Thời tiết', ['created_at','cell_id']),
    'weather_point_assignments': ('Điểm TomTom → ô thời tiết có phiên bản', 'Thời tiết', ['available_at','query_point_id']),
    'weather_ingestion_runs': ('Lần thu và JSON gốc Open-Meteo', 'Thời tiết', ['collected_at','run_id']),
    'weather_observations': ('Ước tính thời tiết hiện tại từ mô hình', 'Thời tiết', ['collected_at','observation_id']),
    'traffic_weather_latest': ('Thời tiết có sẵn trước mốc TomTom', 'Thời tiết', ['tomtom_collected_at','query_point_id']),
}
LOGICAL_LINKS = [
    {'source': 'traffic_source_links', 'target': 'traffic_multisource_latest', 'kind': 'lineage', 'label': 'View đọc ánh xạ'},
    {'source': 'traffic_observations', 'target': 'traffic_multisource_latest', 'kind': 'lineage', 'label': 'Mốc TomTom làm thời điểm neo'},
    {'source': 'here_flow_observations', 'target': 'traffic_multisource_latest', 'kind': 'lineage', 'label': 'HERE có sẵn trước mốc TomTom'},
    {'source': 'osm_road_edges', 'target': 'traffic_multisource_latest', 'kind': 'lineage', 'label': 'Thuộc tính đường OSM'},
    {'source':'tomtom_osm_matches','target':'tomtom_osm_latest','kind':'lineage','label':'Kết quả kiểm tra có phiên bản'},
    {'source':'tomtom_osm_match_edges','target':'tomtom_osm_latest','kind':'lineage','label':'Chuỗi cạnh tham chiếu'},
    {'source':'tomtom_osm_match_reviews','target':'tomtom_osm_latest','kind':'lineage','label':'Bằng chứng xác nhận hướng'},
    {'source':'traffic_observations','target':'tomtom_osm_latest','kind':'lineage','label':'Chặn khi geometry TomTom thay đổi'},
    {'source':'weather_observations','target':'traffic_weather_latest','kind':'lineage','label':'Ghép theo thời điểm đã có dữ liệu'},
    {'source':'weather_point_assignments','target':'traffic_weather_latest','kind':'lineage','label':'Phiên bản gán ô thời tiết'},
    {'source':'traffic_observations','target':'traffic_weather_latest','kind':'lineage','label':'TomTom làm mốc thời gian'},
]


def encode(value):
    if isinstance(value, (date, datetime)): return value.isoformat()
    if isinstance(value, Decimal): return float(value)
    return str(value)


def columns(connection, name):
    return connection.execute("""SELECT a.attname AS name,
        format_type(a.atttypid,a.atttypmod) AS type,
        NOT a.attnotnull AS nullable,
        EXISTS(SELECT 1 FROM pg_constraint p WHERE p.conrelid=c.oid
          AND p.contype='p' AND a.attnum=ANY(p.conkey)) AS primary_key
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        JOIN pg_attribute a ON a.attrelid=c.oid
        WHERE n.nspname='public' AND c.relname=%s AND a.attnum>0 AND NOT a.attisdropped
        ORDER BY a.attnum""", (name,)).fetchall()


def schema(connection):
    kinds = {r['relname']: r['relkind'] for r in connection.execute(
        "SELECT relname,relkind FROM pg_class JOIN pg_namespace n ON n.oid=relnamespace WHERE n.nspname='public' AND relname=ANY(%s)",
        (list(RELATIONS),)).fetchall()}
    relations = [{'name': name, 'title': title, 'group': group,
                  'kind': 'view' if kinds.get(name) == 'v' else 'table',
                  'columns': columns(connection, name)}
                 for name, (title, group, _) in RELATIONS.items() if name in kinds]
    links = connection.execute("""SELECT c.conname AS name, s.relname AS source,
        t.relname AS target, array_agg(sa.attname ORDER BY i) AS source_columns,
        array_agg(ta.attname ORDER BY i) AS target_columns
        FROM pg_constraint c JOIN pg_class s ON s.oid=c.conrelid
        JOIN pg_namespace sn ON sn.oid=s.relnamespace
        JOIN pg_class t ON t.oid=c.confrelid
        JOIN pg_namespace tn ON tn.oid=t.relnamespace
        CROSS JOIN LATERAL generate_subscripts(c.conkey,1) i
        JOIN pg_attribute sa ON sa.attrelid=s.oid AND sa.attnum=c.conkey[i]
        JOIN pg_attribute ta ON ta.attrelid=t.oid AND ta.attnum=c.confkey[i]
        WHERE c.contype='f' AND sn.nspname='public' AND tn.nspname='public'
        AND s.relname=ANY(%s) AND t.relname=ANY(%s)
        GROUP BY c.oid,c.conname,s.relname,t.relname ORDER BY s.relname,c.conname""",
        (list(RELATIONS), list(RELATIONS))).fetchall()
    for link in links: link['kind'] = 'foreign_key'
    return {'relations': relations, 'links': links + LOGICAL_LINKS,
            'engine': 'PostgreSQL + PostGIS', 'mode': 'read_only', 'limit': 10}


def expression(column):
    name, kind = column['name'], column['type']
    identifier = sql.Identifier(name)
    if name == 'provider_config':
        return sql.SQL("'Cấu hình nguồn được ẩn'::text AS {}").format(identifier)
    if kind.startswith('geometry'):
        # Geometry remains on the server; the UI receives a compact spatial summary.
        return sql.SQL("""CASE WHEN {c} IS NULL THEN NULL ELSE jsonb_build_object(
            'type',ST_GeometryType({c}),'srid',ST_SRID({c}),'points',ST_NPoints({c}),
            'bounds',ST_AsGeoJSON(ST_Envelope({c}))::jsonb,'summary',true) END AS {c}""").format(c=identifier)
    if kind in ('json', 'jsonb', 'text', 'character varying'):
        return sql.SQL("""CASE WHEN octet_length({c}::text)>1200 THEN jsonb_build_object(
            'preview',left({c}::text,1000),'truncated',true,'bytes',octet_length({c}::text))
            ELSE to_jsonb({c}) END AS {c}""").format(c=identifier)
    return identifier


def preview(connection, name):
    if name not in RELATIONS: raise ValueError('unknown_table')
    cols = columns(connection, name)
    names = {c['name'] for c in cols}
    order = [n for n in RELATIONS[name][2] if n in names]
    if not order: order = [c['name'] for c in cols if c['primary_key']]
    if not order: raise ValueError('missing_order')
    ordering = sql.SQL(', ').join(sql.SQL('{} DESC NULLS LAST').format(sql.Identifier(n)) for n in order)
    relation = sql.Identifier('public', name)
    rows = connection.execute(sql.SQL('SELECT {} FROM {} ORDER BY {} LIMIT 10').format(
        sql.SQL(', ').join(expression(c) for c in cols), relation, ordering)).fetchall()
    count = connection.execute(sql.SQL('SELECT count(*) AS n FROM {}').format(relation)).fetchone()['n']
    return {'name': name, 'columns': cols, 'rows': rows, 'total_rows': count,
            'limit': 10, 'order_by': [n + ' DESC NULLS LAST' for n in order],
            'preview_note': 'JSON/text dài có nhãn truncated; geometry hiển thị tóm tắt PostGIS. Cấu hình nguồn được ẩn.'}


def osm_reference(connection):
    snapshot=connection.execute('SELECT snapshot_id,fetched_at,osm_base_at,metadata FROM osm_road_snapshots ORDER BY fetched_at DESC,snapshot_id DESC LIMIT 1').fetchone()
    if snapshot is None:return {'snapshot':None,'features':[],'nodes':[],'matches':{},'crosswalk':{},'truncated':False}
    rows=connection.execute('SELECT edge_key,tags,directed_edges,ST_AsGeoJSON(geometry)::jsonb AS geometry FROM osm_road_edges WHERE snapshot_id=%s ORDER BY edge_key LIMIT 5001',(snapshot['snapshot_id'],)).fetchall()
    matches=connection.execute("""SELECT q.query_point_id,c.edge_key,c.tags,c.distance_m,
        c.runner_up_m FROM sample_query_points q JOIN LATERAL (
          SELECT edge_key,tags,distance_m,lead(distance_m) OVER(ORDER BY distance_m,edge_key) runner_up_m
          FROM (SELECT e.edge_key,e.tags,ST_Distance(e.geometry::geography,q.location::geography) distance_m
                FROM osm_road_edges e WHERE e.snapshot_id=%s
                AND e.geometry && ST_Expand(q.location,0.0005)) nearby
          WHERE distance_m<=30 ORDER BY distance_m,edge_key LIMIT 1
        ) c ON TRUE""",(snapshot['snapshot_id'],)).fetchall()
    nodes=connection.execute('SELECT node_id AS id,ST_Y(location) latitude,ST_X(location) longitude,street_count FROM osm_road_nodes WHERE snapshot_id=%s ORDER BY node_id LIMIT 5001',(snapshot['snapshot_id'],)).fetchall()
    crosswalk=connection.execute('''SELECT query_point_id,run_id,osm_snapshot_id,status,automatic_status,geometry_status,
        direction_status,score,metrics,edge_count,edges,eligible_for_training,mapping_available_at,
        review_id,reviewed_at FROM tomtom_osm_latest ORDER BY query_point_id LIMIT 5000''').fetchall()
    run=connection.execute('SELECT run_id,built_at,imported_at,source_exported_at,policy,summary FROM tomtom_osm_match_runs ORDER BY built_at DESC,run_id DESC LIMIT 1').fetchone()
    return {'snapshot':snapshot,'type':'FeatureCollection','truncated':len(rows)>5000 or len(nodes)>5000,'nodes':nodes[:5000],
            'features':[{'type':'Feature','geometry':r['geometry'],'properties':{'edge_key':r['edge_key'],'directed_edges':r['directed_edges'],**r['tags']}} for r in rows[:5000]],
            'matches':{r['query_point_id']:{'edge_key':r['edge_key'],'tags':r['tags'],
                'distance_m':r['distance_m'],'ambiguous':r['runner_up_m'] is not None and r['runner_up_m']-r['distance_m']<5,
                'status':'nearest_reference_only'} for r in matches},
            'crosswalk':{r['query_point_id']:r for r in crosswalk},'crosswalk_run':run,
            'note':'OSM map reference; proximity is not verified directional matching or a training feature. © OpenStreetMap contributors · ODbL.'}


def weather_reference(connection):
    cells=connection.execute('''SELECT c.cell_id,ST_Y(c.location) latitude,ST_X(c.location) longitude,c.cell_size_degrees,
        w.observation_id,w.observed_at,w.collected_at,w.interval_seconds,w.temperature_c,w.relative_humidity_pct,
        w.precipitation_mm,w.rain_mm,w.wind_speed_kmh,w.weather_code,w.model_latitude,w.model_longitude
        FROM weather_cells c LEFT JOIN LATERAL (SELECT * FROM weather_observations WHERE cell_id=c.cell_id
        ORDER BY collected_at DESC,observation_id DESC LIMIT 1) w ON TRUE ORDER BY c.cell_id LIMIT 1000''').fetchall()
    assignments=connection.execute('''SELECT a.query_point_id,a.cell_id,a.config_version,
        COALESCE(v.weather_feature_eligible AND v.cell_id=a.cell_id,FALSE) weather_feature_eligible,
        v.tomtom_collected_at,v.weather_observed_at,v.weather_collected_at,v.weather_observation_id
        FROM (SELECT DISTINCT ON(query_point_id) * FROM weather_point_assignments
            ORDER BY query_point_id,available_at DESC,config_version DESC) a
        LEFT JOIN traffic_weather_latest v ON v.query_point_id=a.query_point_id ORDER BY a.query_point_id LIMIT 5000''').fetchall()
    return {'cells':{c['cell_id']:c for c in cells},'points':{a['query_point_id']:a for a in assignments},
        'attribution':'Weather data by Open-Meteo.com','attribution_url':'https://open-meteo.com/',
        'licence':'CC BY 4.0','licence_url':'https://creativecommons.org/licenses/by/4.0/',
        'note':'Current model weather, not an on-site weather station. Precipitation is mm over interval_seconds. Training pipeline unchanged.'}


class BrowserServer(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, address, database_url):
        self.database_url = database_url
        self.slots = threading.BoundedSemaphore(3)
        super().__init__(address, BrowserHandler)


class BrowserHandler(BaseHTTPRequestHandler):
    def log_message(self, *args): pass

    def respond(self, status, value):
        body = json.dumps(value, default=encode, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        request = urlparse(self.path)
        if request.path not in ('/schema', '/table', '/osm', '/weather'):
            self.respond(404, {'error': 'not_found'}); return
        try: params = parse_qs(request.query, strict_parsing=True, max_num_fields=1)
        except ValueError:
            self.respond(400, {'error': 'invalid_query'}); return
        name = params.get('name', [None])[0]
        if (request.path == '/table' and (set(params) != {'name'} or name not in RELATIONS)) or (request.path in ('/schema','/osm','/weather') and params):
            self.respond(400, {'error': 'unknown_table'}); return
        if not self.server.slots.acquire(blocking=False):
            self.respond(503, {'error': 'database_busy'}); return
        try:
            with psycopg.connect(self.server.database_url, row_factory=dict_row, connect_timeout=5,
                options='-c default_transaction_read_only=on -c statement_timeout=5000 -c lock_timeout=1000') as connection:
                value = schema(connection) if request.path == '/schema' else osm_reference(connection) if request.path=='/osm' else weather_reference(connection) if request.path=='/weather' else preview(connection, name)
            value['fetched_at'] = datetime.now(timezone.utc).isoformat()
            self.respond(200, value)
        except Exception:
            # Never return connection strings, credentials or SQL errors.
            self.respond(503, {'error': 'database_unavailable'})
        finally: self.server.slots.release()


def start_browser():
    address = os.environ.get('DB_BROWSER_BIND')
    if address:
        host, port = address.rsplit(':', 1)
        server = BrowserServer((host, int(port)), os.environ['DATABASE_URL'])
        threading.Thread(target=server.serve_forever, daemon=True).start()
