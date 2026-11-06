"""One HERE Traffic v7 curl request; key enters curl via stdin, never logs/argv."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import urlencode


ROOT = Path(__file__).resolve().parents[2]
ENDPOINT = 'https://data.traffic.hereapi.com/v7/flow'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    credentials = {}
    for raw in (ROOT / '.env').read_text().splitlines():
        line = raw.strip()
        if line and not line.startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            name = key.removeprefix('export ').strip()
            if name in ('HERE_API', 'HERE_API_KEY'):
                credentials[name] = value.strip().strip("\"'")
    key = (os.environ.get('HERE_API') or os.environ.get('HERE_API_KEY')
           or credentials.get('HERE_API') or credentials.get('HERE_API_KEY'))
    if not key:
        raise SystemExit('Missing HERE_API in .env')
    now = datetime.now(timezone.utc)
    folder = args.output or ROOT / 'data/raw/here_probe' / now.strftime('%Y%m%dT%H%M%SZ')
    folder.mkdir(parents=True, exist_ok=True)
    params = {'in': 'circle:10.7722,106.698;r=1000', 'locationReferencing': 'shape'}
    report = {'provider': 'here', 'endpoint': ENDPOINT, 'request': params,
              'attempted_at': now.isoformat(), 'stored_in_database': False}
    url = ENDPOINT + '?' + urlencode({**params, 'apiKey': key})
    # curl config arrives only over stdin. No key in process argv or report.
    temporary = folder / 'response.tmp'
    result = subprocess.run(['curl', '--silent', '--show-error', '--max-time', '35',
        '--max-filesize', '4194304', '--proto', '=https', '--config', '-',
        '--output', str(temporary), '--write-out', '%{http_code}'],
        input='url = ' + json.dumps(url) + '\n', capture_output=True, text=True)
    report['http_status'] = int(result.stdout) if result.stdout.strip().isdigit() else None
    report['fetched_at'] = datetime.now(timezone.utc).isoformat()
    exit_code = 1
    if result.returncode:
        report.update(status='transport_failed', curl_exit_code=result.returncode)
    elif report['http_status'] != 200:
        # Error bodies/URLs can echo credentials; do not print or retain them.
        report['status'] = 'http_error'
    else:
        try:
            content = temporary.read_bytes()
            redacted = key.encode() in content
            content = content.replace(key.encode(), b'[REDACTED]')
            (folder / 'here.json').write_bytes(content)
            payload = json.loads(content)
            rows = payload['results']
            if not isinstance(rows, list):
                raise ValueError('Unexpected result type')
            bands = Counter()
            normalized = []
            for row in rows:
                flow = row['currentFlow']
                confidence = flow.get('confidence')
                band = ('unknown' if confidence is None else 'real_time' if confidence > .7
                        else 'historical' if confidence > .5 else 'speed_limit' if confidence > 0
                        else 'unknown')
                bands[band] += 1
                location = row['location']
                normalized.append({
                    'description': location.get('description'), 'length_m': location.get('length'),
                    'speed_kmh': flow['speed'] * 3.6 if flow.get('speed') is not None else None,
                    'free_flow_speed_kmh': flow['freeFlow'] * 3.6 if flow.get('freeFlow') is not None else None,
                    'jam_factor': flow.get('jamFactor'), 'confidence': confidence,
                    'data_basis': band, 'traversability': flow.get('traversability'),
                    'shape': location.get('shape'),
                })
            (folder / 'normalized.json').write_text(json.dumps(normalized, ensure_ascii=False, indent=2)+'\n')
            report.update(status='sample_fetched', source_updated_at=payload.get('sourceUpdated'),
                flow_items=len(rows), confidence_bands=dict(bands),
                traversability=dict(Counter(r['currentFlow'].get('traversability', 'unspecified') for r in rows)),
                raw_sha256=hashlib.sha256(content).hexdigest(), raw_redacted=redacted,
                shape_items=sum(bool(r.get('shape')) for r in normalized),
                example_items=normalized[:3],
                meaning='Flow items are not yet matched to TomTom segments or FL clients')
            exit_code = 0
        except (ValueError, KeyError, TypeError) as exc:
            report.update(status='schema_error', error_type=type(exc).__name__)
    temporary.unlink(missing_ok=True)
    (folder / 'summary.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'example_items'}, ensure_ascii=False, indent=2))
    print('Saved: ' + str(folder / 'summary.json'))
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())
