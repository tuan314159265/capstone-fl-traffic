"""Flower Message API handlers for isolated client partitions."""

import torch
from flwr.app import ArrayRecord, Message, MetricRecord, RecordDict
from flwr.clientapp import ClientApp

from src.data.loaders import client_loaders
from src.fl.strategies.ditto import update_personal_model
from src.fl.strategies.scaffold import (
    CLIENT_CONTROL,
    DELTA_CONTROL,
    SERVER_CONTROL,
    client_scaffold_step,
    zero_control,
)
from src.models.forecast import evaluate_model, make_model, train_local


def make_client_app(config):
    app = ClientApp()

    @app.train()
    def train(message, context):
        client_id = int(context.node_config["partition-id"])
        round_id = int(message.content["config"]["server-round"])
        torch.manual_seed(config["seed"] + client_id * 100 + round_id)
        model = make_model(config)
        global_state = message.content["arrays"].to_torch_state_dict()
        model.load_state_dict(global_state)
        loader = client_loaders(config, client_id, round_id)["train"]
        strategy = config['fl']['strategy']
        lr = float(message.content["config"]["lr"])
        extra_records = {}

        if strategy == 'scaffold':
            server_control = message.content[SERVER_CONTROL].to_torch_state_dict()
            previous_control = context.state.get(CLIENT_CONTROL)
            client_control = (zero_control(global_state) if previous_control is None
                              else previous_control.to_torch_state_dict())
            option = config['fl'].get('scaffold_option', 'option1')
            loss, new_control, delta_control = client_scaffold_step(
                model, loader, config["fl"]["local_epochs"], lr,
                server_control, client_control, option=option,
            )
            context.state[CLIENT_CONTROL] = ArrayRecord(new_control)
            extra_records[DELTA_CONTROL] = ArrayRecord(delta_control)
        else:
            mu = config['fl'].get('proximal_mu', 0.0) if strategy == 'fedprox' else 0.0
            loss = train_local(model, loader, config["fl"]["local_epochs"], lr, proximal_mu=mu)

        if 'ditto' in config['fl']:
            update_personal_model(config, context.state, global_state, client_id, round_id)

        metrics = {"train_loss": loss, "num-examples": len(loader.dataset)}
        if config['fl'].get('aggregation') == 'quality_weighted':
            qualities = config['fl'].get('quality_weights_by_client_id') or {}
            metrics["quality-q"] = float(qualities.get(str(client_id), 1.0))
            metrics["partition-id"] = client_id
            metrics["created-round"] = round_id

        content = {
            "arrays": ArrayRecord(model.state_dict()),
            "metrics": MetricRecord(metrics),
            **extra_records,
        }
        return Message(content=RecordDict(content), reply_to=message)

    @app.evaluate()
    def evaluate(message, context):
        client_id = int(context.node_config["partition-id"])
        model = make_model(config)
        model.load_state_dict(message.content["arrays"].to_torch_state_dict())
        loader = client_loaders(config, client_id)["validation"]
        metrics = evaluate_model(model, loader, config)
        metrics["num-examples"] = len(loader.dataset)
        return Message(content=RecordDict({"metrics": MetricRecord(metrics)}), reply_to=message)

    return app
