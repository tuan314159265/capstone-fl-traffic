"""Read live schema/top 10 rows on EC2 using the AWS CLI and existing SSM access."""
import argparse
import base64
import gzip
import json
from urllib.parse import urlencode

from deploy_flow_group_ssm import ssm, py

TABLES=('sample_intersections','sample_query_points','data_source_assignments','road_segments',
        'traffic_observations','provider_events','here_ingestion_runs','here_flow_segments',
        'here_flow_observations','osm_road_snapshots','osm_road_edges','traffic_integration_runs',
        'traffic_source_links','traffic_multisource_latest','osm_road_nodes',
        'tomtom_osm_match_runs','tomtom_osm_matches','tomtom_osm_match_edges','tomtom_osm_match_reviews','tomtom_osm_latest',
        'weather_cells','weather_point_assignments','weather_ingestion_runs','weather_observations','traffic_weather_latest')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    options=parser.add_mutually_exclusive_group()
    options.add_argument('--schema',action='store_true',help='Show live relations, columns and foreign keys')
    options.add_argument('--table',choices=TABLES,default='traffic_multisource_latest')
    args=parser.parse_args()
    path='/schema' if args.schema else '/table?'+urlencode({'name':args.table})
    code="import base64,gzip,urllib.request; data=urllib.request.urlopen("+repr('http://127.0.0.1:8081'+path)+",timeout=18).read(); print('DB_PREVIEW='+base64.b64encode(gzip.compress(data)).decode())"
    source="import subprocess; subprocess.run(['docker','exec','capstone-dashboard-sync','python','-c',"+repr(code)+"],check=True)"
    output=ssm([py(source)],'Read live database schema' if args.schema else 'Read top 10 '+args.table,timeout=60)
    encoded=output.split('DB_PREVIEW=',1)[1].splitlines()[0]
    data=json.loads(gzip.decompress(base64.b64decode(encoded)))
    print(json.dumps(data,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
