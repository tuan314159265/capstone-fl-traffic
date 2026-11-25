"""Protect the round-to-round Ditto state and the server-provided anchor."""
import unittest
from unittest.mock import patch

import torch
from flwr.app import RecordDict

from src.fl.strategies.ditto import PERSONAL_MODEL, update_personal_model
from src.models.forecast import train_local


class DittoTests(unittest.TestCase):
    def test_personal_weights_carry_over_with_a_new_round_anchor(self):
        config = {'fl': {'ditto': {'local_epochs': 1, 'lr': .003, 'lambda': .1}}}
        state = RecordDict()
        other_client = RecordDict()
        started_from = []
        anchors = []

        def record_step(model, loader, epochs, lr, *, proximal_mu, proximal_reference):
            started_from.append(model.weight.item())
            anchors.append(proximal_reference[0].item())
            with torch.no_grad():
                model.weight.add_(1)

        with (patch('src.fl.strategies.ditto.make_model',
                    side_effect=lambda config: torch.nn.Linear(1, 1, bias=False)),
              patch('src.fl.strategies.ditto.client_loaders', return_value={'train': object()}),
              patch('src.fl.strategies.ditto.train_local', side_effect=record_step)):
            update_personal_model(config, state, {'weight': torch.tensor([[2.]])}, 0, 1)
            update_personal_model(config, state, {'weight': torch.tensor([[7.]])}, 0, 2)
            update_personal_model(config, other_client, {'weight': torch.tensor([[7.]])}, 1, 2)

        self.assertEqual(started_from, [2., 3., 7.])
        self.assertEqual(anchors, [2., 7., 7.])
        self.assertEqual(state[PERSONAL_MODEL].to_torch_state_dict()['weight'].item(), 4.)
        self.assertEqual(other_client[PERSONAL_MODEL].to_torch_state_dict()['weight'].item(), 8.)

    def test_explicit_anchor_affects_gradient_even_with_zero_forecast_error(self):
        model = torch.nn.Linear(1, 1, bias=False)
        with torch.no_grad():
            model.weight.zero_()
        zeros = torch.zeros(1, 1)
        train_local(model, [(zeros, zeros)], 1, .1, proximal_mu=1.,
                    proximal_reference=[torch.ones_like(model.weight)])
        self.assertGreater(model.weight.item(), 0.)


if __name__ == '__main__':
    unittest.main()
