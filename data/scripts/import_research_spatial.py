"""Load verified research geometries and mappings into local PostGIS."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def import_snapshot(folder, schema):
    if not re.fullmatch(r'research_[0-9]{8}', schema):
        raise ValueError('Use a schema name in the form research_YYYYMMDD')
    source_hashes = json.loads((folder / 'sha256.json').read_text())
    audit = json.loads((folder / 'audit/manifest.json').read_text())
    if audit['source_sha256'] != source_hashes:
        raise ValueError('Audit and snapshot refer to different source hashes')

    def copy(table, name, expected_hash):
        data = (folder / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected_hash:
            raise ValueError(f'Checksum mismatch: {name}')
        if b'\\.' in data.splitlines():
            raise ValueError(f'Unexpected COPY terminator in {name}')
        if not data.endswith(b'\n'):
            raise ValueError(f'Expected newline-terminated CSV: {name}')
        return (f'COPY {table} FROM STDIN CSV HEADER;\n'.encode()
                + data.replace(b'\r\n', b'\n') + b'\\.\n')

    sql = [f'''
BEGIN;
CREATE SCHEMA {schema};
SET LOCAL search_path TO {schema}, public;
CREATE TEMP TABLE segment_csv (segment_key text, functional_road_class text, geojson text);
CREATE TEMP TABLE cell_csv (cell_id text, longitude float8, latitude float8,
                            cell_size_degrees float8, created_at timestamptz);
CREATE TABLE segments (
    segment_key text PRIMARY KEY,
    functional_road_class text,
    geometry geometry(LineString, 4326) NOT NULL CHECK (ST_IsValid(geometry))
);
CREATE TABLE weather_cells (
    cell_id text PRIMARY KEY,
    geometry geometry(Point, 4326) NOT NULL,
    cell_size_degrees float8 NOT NULL,
    created_at timestamptz NOT NULL
);
CREATE TABLE weather_mapping (
    config_version text NOT NULL,
    query_point_id text NOT NULL,
    cell_id text NOT NULL REFERENCES weather_cells,
    available_at timestamptz NOT NULL,
    PRIMARY KEY (config_version, query_point_id)
);
CREATE TABLE point_segment_mapping (
    query_point_id text NOT NULL,
    segment_key text NOT NULL REFERENCES segments,
    raw_rows integer NOT NULL CHECK (raw_rows > 0),
    PRIMARY KEY (query_point_id, segment_key)
);
CREATE TABLE snapshot (exported_at_utc timestamptz PRIMARY KEY);
'''.encode()]
    for table, name in (('snapshot', 'snapshot.csv'), ('segment_csv', 'segments.csv'),
                        ('cell_csv', 'weather_cells.csv')):
        sql.append(copy(table, name, source_hashes[name]))
    sql.append(b'''
INSERT INTO segments
SELECT segment_key, functional_road_class, ST_SetSRID(ST_GeomFromGeoJSON(geojson), 4326)
FROM segment_csv;
INSERT INTO weather_cells
SELECT cell_id, ST_SetSRID(ST_MakePoint(longitude, latitude), 4326), cell_size_degrees, created_at
FROM cell_csv;
''')
    sql.append(copy('weather_mapping', 'weather_mapping.csv', source_hashes['weather_mapping.csv']))
    name = 'point_segment_mapping.csv'
    sql.append(copy('point_segment_mapping', f'audit/{name}', audit['artifact_sha256'][name]))
    sql.append(b'''
CREATE INDEX ON segments USING gist (geometry);
CREATE INDEX ON weather_cells USING gist (geometry);
CREATE INDEX ON weather_mapping (query_point_id, available_at DESC);
CREATE VIEW segment_geometry_metrics AS
SELECT segment_key, functional_road_class, length_m, endpoint_distance_m,
       CASE WHEN endpoint_distance_m >= 1 THEN length_m / endpoint_distance_m END AS sinuosity
FROM (
    SELECT segment_key, functional_road_class, ST_Length(geometry::geography) AS length_m,
           ST_Distance(ST_StartPoint(geometry)::geography, ST_EndPoint(geometry)::geography)
               AS endpoint_distance_m
    FROM segments
) metrics;
SELECT exported_at_utc,
       (SELECT count(*) FROM segments) AS segments,
       (SELECT count(*) FROM weather_cells) AS weather_cells,
       (SELECT count(*) FROM point_segment_mapping) AS point_segment_pairs,
       (SELECT count(*) FROM weather_mapping) AS weather_assignments,
       (SELECT count(sinuosity) FROM segment_geometry_metrics) AS valid_sinuosity
FROM snapshot;
COMMIT;
''')
    subprocess.run(
        ['docker', 'compose', 'exec', '-T', 'db', 'sh', '-c',
         'exec psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'],
        input=b''.join(sql), check=True,
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('--schema', required=True)
    args = parser.parse_args()
    import_snapshot(args.snapshot, args.schema)
