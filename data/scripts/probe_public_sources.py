"""Fetch bounded public weather/road samples; keep provenance, never train or write DB."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]
MAX_BYTES = 4 * 1024 * 1024


def fetch(url, params):
    request = Request(url + '?' + urlencode(params), headers={
        'User-Agent': 'DACN-traffic-research-source-survey/1.0',
        'Accept': 'application/json',
    })
    with urlopen(request, timeout=45) as response:
        content = response.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise ValueError('Response exceeds bounded sample size')
        return content, response.status


def summarize_weather(payload):
    hourly = payload['hourly']
    count = len(hourly['time'])
    for key, values in hourly.items():
        if len(values) != count:
            raise ValueError('Weather field length mismatch: ' + key)
    return {
        'current': payload.get('current'),
        'current_units': payload.get('current_units'),
        'hourly_fields': list(hourly),
        'hourly_units': payload['hourly_units'],
        'hourly_records': count,
        'hourly_time_range': [hourly['time'][0], hourly['time'][-1]],
        'null_counts': {key: sum(value is None for value in values)
                        for key, values in hourly.items()},
        'returned_grid': {key: payload.get(key) for key in
                          ('latitude', 'longitude', 'elevation', 'timezone')},
        'meaning': 'Numerical weather model output, not a junction weather sensor',
        'model_selection': 'best_match; exact model run not specified by response',
        'training_status': 'not_joined; historical availability must be established before backtesting',
    }


def summarize_osm(payload):
    if payload.get('remark'):
        raise ValueError('Overpass reported a possibly incomplete result')
    ways = [item for item in payload['elements'] if item['type'] == 'way']
    fields = ('name', 'highway', 'lanes', 'oneway', 'maxspeed', 'surface', 'bridge', 'tunnel')
    return {
        'ways': len(ways),
        'road_classes': dict(Counter(item.get('tags', {}).get('highway') for item in ways)),
        'tag_coverage': {key: {'present': sum(key in item.get('tags', {}) for item in ways),
                               'total': len(ways)} for key in fields},
        'geometry_present': sum(len(item.get('geometry', [])) >= 2 for item in ways),
        'source_snapshot_at': payload.get('osm3s', {}).get('timestamp_osm_base'),
        'attribution': '© OpenStreetMap contributors, ODbL 1.0',
        'license_url': 'https://www.openstreetmap.org/copyright',
        'meaning': 'OSM ways may need splitting at shared nodes; geometry is not traffic speed',
        'training_status': 'not_matched; requires direction-aware segment matching',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--source', choices=('all', 'weather', 'osm'), default='all')
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder = args.output or ROOT / 'data/raw/source_survey' / stamp
    folder.mkdir(parents=True, exist_ok=True)
    # Small Bến Thành area; OSM fetch is one bounded query, not one per node.
    bbox = [10.768, 106.692, 10.778, 106.704]
    tasks = {
        'weather': ('https://api.open-meteo.com/v1/forecast', {
            'latitude': 10.7722, 'longitude': 106.698,
            'current': 'temperature_2m,relative_humidity_2m,precipitation,rain,weather_code,wind_speed_10m',
            'hourly': 'temperature_2m,relative_humidity_2m,precipitation,rain,weather_code,wind_speed_10m,visibility',
            'timezone': 'UTC', 'past_days': 1, 'forecast_days': 2,
            'wind_speed_unit': 'kmh', 'precipitation_unit': 'mm',
        }, summarize_weather),
        'osm': ('https://overpass-api.de/api/interpreter', {
            'data': '[out:json][timeout:25];way[highway~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|service)(_link)?$"]('
                    + ','.join(map(str, bbox)) + ');out body geom;',
        }, summarize_osm),
    }
    report = {'schema_version': 1, 'created_at': datetime.now(timezone.utc).isoformat(),
              'purpose': 'Live source feasibility survey only; no DB writes or training', 'sources': {}}
    for name, (url, params, summarize) in tasks.items():
        if args.source not in ('all', name):
            continue
        item = {'endpoint': url, 'request': params, 'attempted_at': datetime.now(timezone.utc).isoformat()}
        try:
            content, status = fetch(url, params)
            raw_path = folder / (name + '.json')
            raw_path.write_bytes(content)
            item.update({'http_status': status, 'fetched_at': datetime.now(timezone.utc).isoformat(),
                         'sha256': hashlib.sha256(content).hexdigest(), 'raw_file': raw_path.name})
            item.update(summarize(json.loads(content)))
            item['status'] = 'sample_fetched'
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError, OSError) as exc:
            item.update({'status': 'failed', 'error_type': type(exc).__name__})
            if isinstance(exc, HTTPError):
                item['http_status'] = exc.code
        report['sources'][name] = item
        # Persist each result so a later source failure cannot erase earlier samples.
        temporary = folder / 'survey.json.tmp'
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        temporary.replace(folder / 'survey.json')
        print(json.dumps({'source': name, 'status': item['status'],
                          'http_status': item.get('http_status')}, ensure_ascii=False), flush=True)
    print('Saved: ' + str(folder / 'survey.json'))
    return int(any(item['status'] != 'sample_fetched' for item in report['sources'].values()))


if __name__ == '__main__':
    raise SystemExit(main())
