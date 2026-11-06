"""Import the OSM crosswalk and enable bounded Open-Meteo collection on the existing EC2."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import hashlib
import io
import json
from pathlib import Path
import tarfile

from deploy_flow_group_ssm import ssm,py

ROOT=Path(__file__).resolve().parents[2]


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--input',type=Path,required=True)
    args=parser.parse_args();folder=args.input
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ');work='/var/lib/capstone-traffic/context-'+stamp
    files=['database/init/005_tomtom_osm_crosswalk.sql','database/init/006_open_meteo.sql',
        'data/scripts/import_tomtom_osm_crosswalk.py','data/scripts/review_tomtom_osm.py',
        'data/scripts/collect_open_meteo.py','data/weather_grid.json','tests/test_open_meteo.py',
        'infra/aws/Dockerfile.weather','infra/aws/weather_watcher.json','infra/aws/compose.weather.yml',
        'infra/aws/capstone-weather.service','infra/aws/capstone-weather.timer','infra/aws/capstone-expiry.service']
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w:gz') as archive:
        for name in files:archive.add(ROOT/name,arcname=name)
        archive.add(folder/'crosswalk.json',arcname='crosswalk.json')
    content=stream.getvalue();encoded=base64.b64encode(content).decode()
    ssm([f'install -d -m 755 {work}'],'Prepare TomTom OSM and weather data deployment')
    chunks=[encoded[i:i+3500] for i in range(0,len(encoded),3500)]
    batches=[list(enumerate(chunks))[i:i+4] for i in range(0,len(chunks),4)]
    def upload(batch):return ssm([py(f"from pathlib import Path;Path('{work}/part_{i:04d}').write_text('{chunk}')") for i,chunk in batch],
        'Upload OSM weather context '+str(batch[0][0]//4+1))
    with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(upload,batches))
    source=r'''
import base64,datetime,hashlib,json,pathlib,shutil,subprocess,tarfile
root=pathlib.Path('/opt/capstone-traffic');state=pathlib.Path('/var/lib/capstone-traffic');work=pathlib.Path(__WORK__)
assert (state/'here/disabled.json').exists()
raw=base64.b64decode(''.join(p.read_text() for p in sorted(work.glob('part_*'))))
assert hashlib.sha256(raw).hexdigest()==__SHA__
(work/'source.tar.gz').write_bytes(raw)
with tarfile.open(work/'source.tar.gz') as archive:archive.extractall(work/'source',filter='data')
for name in __FILES__:
    target=root/name;target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        backup=work/'backup'/name;backup.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,backup)
    shutil.copy2(work/'source'/name,target);target.chmod(0o644)
query=lambda sql:subprocess.check_output(['docker','exec','capstone-traffic-db','psql','-X','-q','-t','-A','-v','ON_ERROR_STOP=1','-U','capstone','-d','capstone_traffic','-c',sql],text=True).strip()
for name in ('005_tomtom_osm_crosswalk.sql','006_open_meteo.sql'):
    with (root/'database/init'/name).open('rb') as sql:
        subprocess.run(['docker','exec','-i','capstone-traffic-db','psql','-X','-q','-v','ON_ERROR_STOP=1','-U','capstone','-d','capstone_traffic'],stdin=sql,check=True)
query('GRANT SELECT ON tomtom_osm_match_runs,tomtom_osm_matches,tomtom_osm_match_edges,tomtom_osm_match_reviews,tomtom_osm_latest,weather_cells,weather_point_assignments,weather_ingestion_runs,weather_observations,traffic_weather_latest TO traffic_dashboard')
compose=['docker','compose','-f','docker-compose.yml','-f','infra/aws/compose.cloud.yml','--profile','collect']
command=compose+['run','--rm','--no-deps','--volume',str(work/'source')+':/context:ro','--entrypoint','python','collector','/context/data/scripts/import_tomtom_osm_crosswalk.py','--data','/context/crosswalk.json']
subprocess.run(command,cwd=root,check=True,timeout=120)
before=query("SELECT count(*) FROM tomtom_osm_matches")
subprocess.run(command,cwd=root,check=True,timeout=120)
assert before==query('SELECT count(*) FROM tomtom_osm_matches')
subprocess.run(['install','-d','-m','700','-o','10001','-g','10001',str(state/'weather')],check=True)
weather=['docker','compose','-f','docker-compose.yml','-f','infra/aws/compose.weather.yml','--profile','weather']
with (work/'weather-build.log').open('w') as log:
    subprocess.run(weather+['build','weather_collector'],cwd=root,stdout=log,stderr=log,check=True,timeout=360)
test="import sys,unittest;sys.path.insert(0,'/validation');r=unittest.TextTestRunner().run(unittest.defaultTestLoader.discover('/validation/tests','test_open_meteo.py'));raise SystemExit(not r.wasSuccessful())"
tested=subprocess.run(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--tmpfs','/tmp:size=16m',
    '--volume',str(work/'source')+':/validation:ro','--entrypoint','python','capstone-weather-collector:latest','-c',test],capture_output=True,text=True,timeout=60)
if tested.returncode:
    print(tested.stderr[-1600:]);raise RuntimeError('Weather image tests failed')
for name in ('capstone-weather.service','capstone-weather.timer','capstone-expiry.service'):
    subprocess.run(['install','-m','644',str(root/'infra/aws'/name),'/etc/systemd/system/'+name],check=True)
subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','start','capstone-weather.service'],check=True,timeout=310)
subprocess.run(['systemctl','enable','--now','capstone-weather.timer'],check=True)
checks=json.loads(query("""SELECT json_build_object(
 'mapped_points',(SELECT count(*) FROM tomtom_osm_latest),
 'statuses',(SELECT json_object_agg(status,n) FROM (SELECT status,count(*) n FROM tomtom_osm_latest GROUP BY status) x),
 'mapping_edge_rows',(SELECT count(*) FROM tomtom_osm_match_edges),
 'mapping_review_rows',(SELECT count(*) FROM tomtom_osm_match_reviews),
 'mapping_training_eligible',(SELECT count(*) FROM tomtom_osm_latest WHERE eligible_for_training),
 'weather_cells',(SELECT count(*) FROM weather_cells),
 'weather_assignments',(SELECT count(*) FROM weather_point_assignments),
 'weather_observations',(SELECT count(*) FROM weather_observations),
 'weather_statuses',(SELECT json_object_agg(status,n) FROM (SELECT status,count(*) n FROM weather_ingestion_runs GROUP BY status) y),
 'weather_future_joins',(SELECT count(*) FROM traffic_weather_latest WHERE weather_collected_at>tomtom_collected_at OR weather_observed_at>tomtom_collected_at),
 'weather_feature_eligible',(SELECT count(*) FROM traffic_weather_latest WHERE weather_feature_eligible))"""))
assert checks['mapped_points']==90 and checks['mapping_review_rows']==0 and checks['mapping_training_eligible']==0
assert checks['weather_cells']==16 and checks['weather_assignments']==90 and checks['weather_observations']>=16
assert checks['weather_future_joins']==0
checks['weather_budget']=json.loads((state/'weather/request-budget.json').read_text())
checks['here_timer']=subprocess.run(['systemctl','is-active','capstone-here.timer'],capture_output=True,text=True).stdout.strip()
checks['tomtom_timer']=subprocess.check_output(['systemctl','is-active','capstone-collector.timer'],text=True).strip()
checks['weather_timer']=subprocess.check_output(['systemctl','is-active','capstone-weather.timer'],text=True).strip()
assert checks['here_timer']=='inactive'
checks['as_of_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
(work/'verification.json').write_text(json.dumps(checks,indent=2)+'\n')
print('RESULT_JSON='+json.dumps(checks))
'''
    source=source.replace('__WORK__',repr(work)).replace('__SHA__',repr(hashlib.sha256(content).hexdigest())).replace('__FILES__',repr(files))
    compile(source,'deploy-context-data','exec')
    output=ssm([py(source)],'Import OSM crosswalk and start bounded Open Meteo watcher',timeout=900)
    print(output)
    result=json.loads(output.split('RESULT_JSON=',1)[1].splitlines()[0])
    (folder/'deployment_receipt.json').write_text(json.dumps({'remote_work':work,**result},indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='weather_budget'},indent=2),flush=True)


if __name__=='__main__':main()
