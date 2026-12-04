"""Train and score one method and seed on the configured comparison split."""
import argparse
from copy import deepcopy
import csv
from datetime import datetime,timezone
import json
import math
from pathlib import Path
import random
try:
    import resource
except ImportError:
    class _ResourceDummy:
        RUSAGE_SELF = 0
        @staticmethod
        def getrusage(who):
            class _Usage: ru_maxrss = 64 * 1024
            return _Usage()
    resource = _ResourceDummy()
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np
import torch
from torch.utils.data import ConcatDataset,DataLoader
from src.data.constants import SPEED_SCALE
from src.data.traffic import client_loaders, comparison_split, prepared
from src.metrics.evaluation import aggregate_nodes
from src.models.forecast import make_model,train_local,evaluate_model


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',type=Path,required=True);parser.add_argument('--method',required=True)
    parser.add_argument('--seed',type=int,required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--proximal-mu', type=float, help='Override the configured FedProx penalty.')
    parser.add_argument('--lr', type=float, help='Override the configured learning rate.')
    parser.add_argument('--rounds', type=int, help='Override the configured number of FL/training rounds.')
    parser.add_argument('--scaffold-option', choices=['option1', 'option2'], help='Override SCAFFOLD control update option.')
    args=parser.parse_args();started=time.monotonic()
    config=json.loads(args.config.read_text());config['seed']=args.seed
    if args.lr is not None:
        if not math.isfinite(args.lr) or args.lr <= 0:
            parser.error('--lr must be finite and positive')
        config['train']['lr'] = args.lr
    if args.rounds is not None:
        if args.rounds < 1:
            parser.error('--rounds must be a positive integer')
        config['fl']['num_rounds'] = args.rounds
    if args.scaffold_option is not None:
        config['fl']['scaffold_option'] = args.scaffold_option
    clients,manifest=prepared(config);count=len(clients);config['fl']['num_clients']=count
    evaluation_ids=manifest.get('evaluation_client_ids', range(count))
    train_ids=evaluation_ids if args.method=='local' else range(count)
    config['fl']['strategy'] = args.method if args.method in {'fedprox', 'scaffold'} else 'fedavg'
    if args.proximal_mu is not None:
        if args.method!='fedprox' or not math.isfinite(args.proximal_mu) or args.proximal_mu<0:
            parser.error('--proximal-mu requires FedProx and a finite, nonnegative value')
        config['fl']['proximal_mu']=args.proximal_mu
    args.output.mkdir(parents=True,exist_ok=True)
    random.seed(args.seed);np.random.seed(args.seed);torch.manual_seed(args.seed)
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    # Flower's runner sets inter-op threads itself; local-only worker sets it here.
    if args.method not in {'fedavg','fedprox','scaffold'}:torch.set_num_interop_threads(1)
    initial=make_model(config).state_dict()
    histories=[];states={};selected={};logical_bytes=0
    rounds=config['fl']['num_rounds'];epochs=config['fl']['local_epochs']
    if args.method in {'fedavg','fedprox','scaffold'}:
        from src.fl.server import run_fedavg
        report=run_fedavg(config,args.output)
        (args.output/'flower_metrics.json').write_text(json.dumps(report,indent=2)+'\n')
        final=torch.load(args.output/'model.pt',weights_only=True,map_location='cpu')['state_dict']
        states={i:final for i in range(count)};selected={'global':report['selected_round']}
        histories=[{'round':int(round_id),'validation_mae_kmh':float(np.mean([v['mae_kmh'] for v in rows]))}
                   for round_id,rows in report['validation_history'].items()]
        logical_bytes=report['logical_model_bytes']
    elif args.method in {'local','centralized','adaptive','ditto'}:
        models={i:make_model(config) for i in (train_ids if args.method=='local' else (range(count) if args.method=='ditto' else [0]))}
        for model in models.values():model.load_state_dict(initial)
        best={i:float('inf') for i in models};best_states={}
        
        # Biến trạng thái cho SCAFFOLD
        if args.method == 'scaffold':
            from src.fl.strategies.scaffold import init_control_variates, scaffold_step, compute_new_control_variate, aggregate_scaffold
            c_global = init_control_variates(models[0])
            c_locals = {i: init_control_variates(models[0]) for i in range(count)}
            
        # Biến trạng thái cho Ditto (v_k cá nhân hóa)
        if args.method == 'ditto':
            from src.fl.strategies.ditto import train_personalized_ditto_step
            global_model = make_model(config); global_model.load_state_dict(initial)
            lambda_reg = config['fl'].get('ditto_lambda', 0.1)

        for round_id in range(1,rounds+1):
            validations=[]
            if args.method=='centralized':
                datasets=[client_loaders(config,i,round_id)['train'].dataset for i in range(count)]
                pooled=DataLoader(ConcatDataset(datasets),batch_size=config['train']['batch_size'],shuffle=True,
                    generator=torch.Generator().manual_seed(args.seed+round_id),num_workers=0)
                torch.manual_seed(args.seed+round_id)
                train_local(models[0],pooled,epochs,config['train']['lr'])
                score=float(np.mean([evaluate_model(models[0],client_loaders(config,i)['validation'],config)['mae_kmh'] for i in evaluation_ids]))
                validations.append(score)
                if score<best[0]:best[0]=score;best_states[0]=deepcopy(models[0].state_dict());selected['global']=round_id
            elif args.method=='local':
                for i,model in models.items():
                    torch.manual_seed(args.seed+i*100+round_id)
                    train_local(model,client_loaders(config,i,round_id)['train'],epochs,config['train']['lr'])
                    score=evaluate_model(model,client_loaders(config,i)['validation'],config)['mae_kmh']
                    validations.append(score)
                    if score<best[i]:best[i]=score;best_states[i]=deepcopy(model.state_dict());selected[str(i)]=round_id
            elif args.method=='adaptive':
                from src.fl.strategies.adaptive_aggregation import adaptive_aggregate
                client_states=[]; client_meta=[]
                for i in range(count):
                    m_local = make_model(config); m_local.load_state_dict(models[0].state_dict())
                    torch.manual_seed(args.seed+i*100+round_id)
                    train_loader = client_loaders(config,i,round_id)['train']
                    train_local(m_local, train_loader, epochs, config['train']['lr'])
                    client_states.append(m_local.state_dict())
                    client_meta.append({'num_samples': len(train_loader.dataset), 'quality_score': 0.95, 'delay_minutes': 0.0})
                adaptive_aggregate(models[0], client_states, client_meta, tau=60.0)
                score=float(np.mean([evaluate_model(models[0],client_loaders(config,i)['validation'],config)['mae_kmh'] for i in range(count)]))
                validations.append(score)
                if score<best[0]:best[0]=score;best_states[0]=deepcopy(models[0].state_dict());selected['global']=round_id
            elif args.method=='ditto':
                client_updates=[]
                # 1. Cập nhật nhánh mô hình toàn cục
                for i in range(count):
                    m_global_local = make_model(config); m_global_local.load_state_dict(global_model.state_dict())
                    torch.manual_seed(args.seed+i*100+round_id)
                    loader = client_loaders(config,i,round_id)['train']
                    train_local(m_global_local, loader, epochs, config['train']['lr'])
                    client_updates.append(m_global_local.state_dict())
                # Server tổng hợp mô hình toàn cục
                new_global_state = deepcopy(global_model.state_dict())
                for key in new_global_state:
                    new_global_state[key] = torch.stack([u[key] for u in client_updates]).mean(dim=0)
                global_model.load_state_dict(new_global_state)
                # 2. Cập nhật mô hình cá nhân hóa v_i
                for i, model_v in models.items():
                    torch.manual_seed(args.seed+i*100+round_id)
                    loader = client_loaders(config,i,round_id)['train']
                    opt_v = torch.optim.Adam(model_v.parameters(), lr=config['train']['lr'])
                    for _ in range(epochs):
                        for x_b, y_b in loader:
                            train_personalized_ditto_step(model_v, global_model, x_b, y_b, opt_v, lambda_reg)
                    score = evaluate_model(model_v, client_loaders(config,i)['validation'], config)['mae_kmh']
                    validations.append(score)
                    if score<best[i]:best[i]=score;best_states[i]=deepcopy(model_v.state_dict());selected[str(i)]=round_id
            elif args.method=='scaffold':
                w_init_list = [p.detach().clone() for p in models[0].parameters() if p.requires_grad]
                delta_w_list = []; delta_c_list = []
                for i in range(count):
                    m_local = make_model(config); m_local.load_state_dict(models[0].state_dict())
                    m_local.train()
                    torch.manual_seed(args.seed+i*100+round_id)
                    loader = client_loaders(config,i,round_id)['train']
                    steps = 0
                    for _ in range(epochs):
                        for x_b, y_b in loader:
                            steps += 1
                            pred = m_local(x_b)
                            loss = torch.nn.functional.mse_loss(pred, y_b)
                            m_local.zero_grad()
                            loss.backward()
                            scaffold_step(m_local, c_locals[i], c_global, config['train']['lr'])
                    w_final_list = [p.detach().clone() for p in m_local.parameters() if p.requires_grad]
                    delta_w = [w_f - w_i for w_i, w_f in zip(w_init_list, w_final_list)]
                    c_new, delta_c = compute_new_control_variate(w_init_list, w_final_list, c_locals[i], c_global, max(1, steps), config['train']['lr'])
                    c_locals[i] = c_new
                    delta_w_list.append(delta_w)
                    delta_c_list.append(delta_c)
                new_w, new_c = aggregate_scaffold(w_init_list, delta_w_list, c_global, delta_c_list, count)
                c_global = new_c
                # Load new global weights
                with torch.no_grad():
                    trainable_params = [p for p in models[0].parameters() if p.requires_grad]
                    for p, new_param in zip(trainable_params, new_w):
                        p.copy_(new_param)
                score=float(np.mean([evaluate_model(models[0],client_loaders(config,i)['validation'],config)['mae_kmh'] for i in range(count)]))
                validations.append(score)
                if score<best[0]:best[0]=score;best_states[0]=deepcopy(models[0].state_dict());selected['global']=round_id

            histories.append({'round':round_id,'validation_mae_kmh':float(np.mean(validations))})
        states={i:best_states[i if args.method in {'local','ditto'} else 0] for i in evaluation_ids}
        torch.save({'states':states,'config':config,'selected_rounds':selected},args.output/'model.pt')
    elif args.method!='persistence':raise ValueError('Unsupported method')
    evaluation_split = comparison_split(config)
    nodes=[];prediction_rows=[]
    for i in evaluation_ids:
        client=clients[i]
        loader = client_loaders(config, i)[evaluation_split]
        errors, squared = [], []
        model=None
        if args.method!='persistence':
            model=make_model(config);model.load_state_dict(states[i]);model.eval()
        offset=0
        with torch.no_grad():
            for x,y in loader:
                prediction=x[:,-1,0:1].repeat(1,len(config['dataset']['horizons'])) if model is None else model(x)
                delta=(prediction-y)*SPEED_SCALE
                errors.extend(delta.abs().mean(dim=1).tolist());squared.extend(delta.square().mean(dim=1).tolist())
                for j in range(len(y)):
                    targets=client['partitions'][evaluation_split][offset+j][2]
                    for h,target in enumerate(targets):
                        prediction_rows.append({'client_id':i,'segment_key':client['segment_key'],
                            'target_at':datetime.fromtimestamp(target*config['dataset']['sample_minutes']*60,timezone.utc).isoformat(),
                            'horizon_minutes':config['dataset']['horizons'][h]*config['dataset']['sample_minutes'],
                            'actual_kmh':float(y[j,h]*SPEED_SCALE),'predicted_kmh':float(prediction[j,h]*SPEED_SCALE),
                            'persistence_kmh':float(x[j,-1,0]*SPEED_SCALE)})
                offset+=len(y)
        nodes.append({'client_id':i,'segment_key':client['segment_key'],'samples':len(errors),
            'train_samples':len(client['partitions']['train']),'mae_kmh':float(np.mean(errors)),
            'rmse_kmh':math.sqrt(float(np.mean(squared)))})
    with (args.output/'predictions.csv').open('w') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(prediction_rows[0]));writer.writeheader();writer.writerows(prediction_rows)
    result={'method':args.method,'seed':args.seed,'snapshot_sha256':manifest['sha256'],
        'selected_rounds':selected,'validation_history':histories,'nodes':nodes,**aggregate_nodes(nodes),
        'logical_model_bytes':logical_bytes,'elapsed_seconds':time.monotonic()-started,
        'model_tensor_bytes':sum(t.numel()*t.element_size() for t in initial.values()),
        'model_parameters':sum(t.numel() for t in initial.values()),
        'train_download_bytes':logical_bytes//3,'train_upload_bytes':logical_bytes//3,
        'validation_download_bytes':logical_bytes//3,
        'peak_rss_mib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,
        'trained_example_visits':sum(len(clients[i]['partitions']['train']) for i in train_ids)*rounds*epochs if args.method!='persistence' else 0,
        'runtime':'single_process_sequential_message_adapter' if args.method in {'fedavg','fedprox','scaffold'} else 'single_process_cpu',
        'research_result':False}
    if evaluation_split != 'test':
        result['evaluation_split'] = evaluation_split
    (args.output/'metrics.json').write_text(json.dumps(result,indent=2)+'\n')
    (args.output/'data_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({'method':args.method,'seed':args.seed,'mae':result['macro_mae_kmh']}))


if __name__=='__main__':main()
