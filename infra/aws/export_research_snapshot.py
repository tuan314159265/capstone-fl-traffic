"""Export a transactionally consistent research snapshot over SSM."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
from deploy_flow_group_ssm import ssm, py

QUERIES = {
    'snapshot': 'SELECT transaction_timestamp() exported_at_utc',
    'tomtom': """SELECT o.observation_id,o.query_point_id,r.segment_key,o.collected_at,
        o.source_updated_at,o.current_speed_kmh,o.free_flow_speed_kmh,o.confidence,o.road_closed
        FROM traffic_observations o JOIN road_segments r USING(segment_id)
        WHERE o.provider='tomtom' ORDER BY o.collected_at,o.observation_id""",
    'segments': """SELECT r.segment_key,r.functional_road_class,ST_AsGeoJSON(r.geometry) geometry
        FROM road_segments r WHERE EXISTS (SELECT 1 FROM traffic_observations o
        WHERE o.segment_id=r.segment_id AND o.provider='tomtom') ORDER BY r.segment_key""",
    'weather': 'SELECT * FROM weather_observations ORDER BY observation_id',
    'weather_mapping': 'SELECT * FROM weather_point_assignments ORDER BY query_point_id,available_at,config_version',
    'weather_cells': 'SELECT cell_id,ST_X(location) longitude,ST_Y(location) latitude,cell_size_degrees,created_at FROM weather_cells ORDER BY cell_id',
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    sql = "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\nSET LOCAL TIME ZONE 'UTC';\n"
    for name, query in QUERIES.items():
        sql += f"\\echo __EXPORT__{name}\nCOPY ({query}) TO STDOUT CSV HEADER;\n"
    sql += 'COMMIT;\n'
    if args.output.exists():
        raise FileExistsError(args.output)
    source = """
import base64, gzip, hashlib, json, os, subprocess, tempfile
from pathlib import Path
data = subprocess.check_output(
    ['docker', 'exec', '-i', 'capstone-traffic-db', 'psql', '-Xq',
     '-v', 'ON_ERROR_STOP=1', '-U', 'traffic_dashboard', '-d', 'capstone_traffic'],
    input=SQL.encode())
fd, path = tempfile.mkstemp(prefix='research-export-', dir='/tmp')
with os.fdopen(fd, 'wb') as handle:
    encoded = base64.b64encode(gzip.compress(data, compresslevel=6))
    handle.write(encoded)
print(json.dumps([path, len(encoded), hashlib.sha256(data).hexdigest()]))
"""
    remote, length, digest = json.loads(ssm(
        [py('SQL = ' + repr(sql) + '\n' + source)], 'Freeze research snapshot', timeout=120))
    chunk_size = 22000

    def fetch(start):
        code = (f"with open({remote!r}, 'rb') as handle:\n"
                f"    handle.seek({start})\n"
                f"    print(handle.read({chunk_size}).decode())")
        return ssm([py(code)], f'Read research snapshot chunk {start // chunk_size}', timeout=60).strip()

    with ThreadPoolExecutor(max_workers=8) as pool:
        encoded = ''.join(pool.map(fetch, range(0, length, chunk_size)))
    if len(encoded) != length:
        raise ValueError('Incomplete remote snapshot transfer')
    payload = gzip.decompress(base64.b64decode(encoded, validate=True))
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError('Remote snapshot SHA-256 mismatch')
    ssm([py(f'from pathlib import Path; Path({remote!r}).unlink()')],
        'Remove temporary research export', timeout=30)
    chunks = payload.split(b'__EXPORT__')
    if chunks[0] or len(chunks) != 1 + len(QUERIES):
        raise ValueError('Incomplete snapshot')
    files = {}
    for expected, chunk in zip(QUERIES, chunks[1:]):
        name, _, content = chunk.partition(b'\n')
        if name.decode() != expected or not content:
            raise ValueError(f'Missing export: {expected}')
        files[f'{expected}.csv'] = content
    args.output.mkdir(parents=True)
    for name, content in files.items():
        (args.output / name).write_bytes(content)
    hashes = {name: hashlib.sha256(content).hexdigest() for name, content in files.items()}
    (args.output / 'sha256.json').write_text(json.dumps(hashes, indent=2) + '\n')


if __name__ == '__main__':
    main()
