"""Honor user-requested HERE stop; leave data, budgets and TomTom intact."""
import json
from pathlib import Path
import time

from deploy_flow_group_ssm import INSTANCE,aws,ssm,py

ROOT=Path(__file__).resolve().parents[2]


def main():
    # A cancelled client-side deployment may leave its SSM invocation running.
    # Cancel only this task's pending guard deployments before disabling HERE.
    commands=aws('ssm','list-commands','--max-results','50')['Commands']
    pending=[]
    for command in commands:
        label=command.get('Comment','')
        if command.get('Status') in ('Pending','InProgress','Delayed','Cancelling') and (
            label=='Prepare HERE daily and monthly guard' or label.startswith('Upload HERE guard ') or
            label=='Install HERE guard and seed usage without additional requests'):
            pending.append(command['CommandId'])
            aws('ssm','cancel-command','--command-id',command['CommandId'],'--instance-ids',INSTANCE)
    for command_id in pending:
        for _ in range(15):
            invocation=aws('ssm','get-command-invocation','--command-id',command_id,'--instance-id',INSTANCE)
            if invocation['Status'] not in ('Pending','InProgress','Delayed','Cancelling'):break
            time.sleep(2)
    source=r'''
import datetime,hashlib,json,pathlib,subprocess
root=pathlib.Path('/opt/capstone-traffic');state=pathlib.Path('/var/lib/capstone-traffic/here')
now=datetime.datetime.now(datetime.timezone.utc).isoformat()
budget=state/'request-budget.json';before=hashlib.sha256(budget.read_bytes()).hexdigest()
marker=state/'disabled.json'
temporary=marker.with_suffix('.tmp');temporary.write_text(json.dumps({'at_utc':now,'reason':'user_requested_stop','note':'HERE billing/ML rights unresolved; no automatic restart'})+'\n');temporary.chmod(0o600);temporary.replace(marker)
# A systemd condition also blocks accidental starts after a future deploy.
override=pathlib.Path('/etc/systemd/system/capstone-here.service.d')
override.mkdir(parents=True,exist_ok=True)
(override/'user-disabled.conf').write_text('[Unit]\nConditionPathExists=!/var/lib/capstone-traffic/here/disabled.json\n')
subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','disable','--now','capstone-here.timer'],check=True,capture_output=True)
subprocess.run(['systemctl','stop','capstone-here.service'],check=True)
containers=subprocess.check_output(['docker','ps','-q','--filter','label=com.docker.compose.service=here_collector'],text=True).split()
if containers:subprocess.run(['docker','stop','--time','10',*containers],check=True,capture_output=True)
# Add the same guard to the deployed standalone script. No other rollout occurs.
script=root/'infra/aws/run_here_snapshot.py';text=script.read_text()
if "state/'disabled.json'" not in text:
    anchor='    state.mkdir(parents=True,exist_ok=True)\n'
    if anchor not in text:raise RuntimeError('Cannot locate watcher disable hook')
    text=text.replace(anchor,anchor+"    if (state/'disabled.json').exists():\n        print('here_watcher=disabled_by_user');return 0\n",1)
    compile(text,str(script),'exec');script.write_text(text)
previous=json.loads((state/'status.json').read_text()) if (state/'status.json').exists() else None
if previous and previous.get('status')=='disabled_by_user':previous=previous.get('last_run')
status={'updated_at':now,'status':'disabled_by_user','reason':'billing_and_ml_rights_review','last_run':previous}
temporary=state/'status.tmp';temporary.write_text(json.dumps(status)+'\n');temporary.chmod(0o600);temporary.replace(state/'status.json')
def systemctl(*args):return subprocess.run(['systemctl',*args],capture_output=True,text=True).stdout.strip()
after=hashlib.sha256(budget.read_bytes()).hexdigest()
assert before==after,'Usage counter changed during shutdown; inspect preserved state'
assert systemctl('is-active','capstone-here.timer')=='inactive'
assert systemctl('is-enabled','capstone-here.timer')=='disabled'
assert systemctl('is-active','capstone-here.service')=='inactive'
assert not subprocess.check_output(['docker','ps','-q','--filter','label=com.docker.compose.service=here_collector'],text=True).strip()
check=subprocess.run(['python3',str(script)],capture_output=True,text=True,timeout=10)
assert check.returncode==0 and 'disabled_by_user' in check.stdout
assert hashlib.sha256(budget.read_bytes()).hexdigest()==after
query="SELECT json_build_object('here_runs',(SELECT count(*) FROM here_ingestion_runs),'here_observations',(SELECT count(*) FROM here_flow_observations),'last_collected_at',(SELECT max(collected_at) FROM here_ingestion_runs))"
data=json.loads(subprocess.check_output(['docker','exec','capstone-traffic-db','psql','-X','-q','-t','-A','-v','ON_ERROR_STOP=1','-U','traffic_dashboard','-d','capstone_traffic','-c',query],text=True))
receipt={'at_utc':now,'here_timer':'inactive','here_enabled':'disabled','here_service':'inactive',
    'running_here_containers':0,'standalone_script_guard':'passed','budget_preserved':True,
    'tomtom_timer':systemctl('is-active','capstone-collector.timer'),'data_preserved':data}
(state/'stop-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print('RESULT_JSON='+json.dumps(receipt))
'''
    output=ssm([py(source)],'Stop HERE at user request and verify TomTom unaffected',timeout=180)
    receipt=json.loads(output.split('RESULT_JSON=',1)[1].splitlines()[0])
    (ROOT/'infra/aws/.state/here-stop-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt,indent=2),flush=True)


if __name__=='__main__':main()
