"""Local Ditto updates anchored to the global model received for the round."""

from flwr.app import ArrayRecord

from src.data.loaders import client_loaders
from src.models.forecast import make_model, train_local


PERSONAL_MODEL = 'ditto_model'


def update_personal_model(config, state, global_state, client_id, round_id):
    options = config['fl']['ditto']
    model = make_model(config)
    previous = state.get(PERSONAL_MODEL)
    model.load_state_dict(global_state if previous is None else previous.to_torch_state_dict())
    anchor = [global_state[name] for name, _ in model.named_parameters()]
    train = client_loaders(config, client_id, round_id)['train']
    by_client = options.get('lambda_by_client_id') or {}
    strength = float(by_client.get(str(client_id), options['lambda']))
    train_local(model, train, options['local_epochs'], options['lr'],
                proximal_mu=strength, proximal_reference=anchor)
    state[PERSONAL_MODEL] = ArrayRecord(model.state_dict())
