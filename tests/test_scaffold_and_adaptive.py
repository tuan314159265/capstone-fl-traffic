"""Unit tests for SCAFFOLD control variates and quality-weighted FedAvg aggregation."""

from pathlib import Path
import tempfile
import unittest

import torch
from flwr.app import ArrayRecord, Message, Metadata, MetricRecord, RecordDict
from torch.utils.data import DataLoader, TensorDataset

from src.fl.server import run_fedavg
from src.fl.strategies.ditto import PERSONAL_MODEL, update_personal_model
from src.fl.strategies.fedavg import CheckedFedAvg
from src.fl.strategies.scaffold import (
    CheckedScaffold,
    DELTA_CONTROL,
    client_scaffold_step,
    zero_control,
)
from src.models.forecast import make_model


def _synthetic_config(strategy='fedavg', aggregation='fedavg', qualities=None, num_rounds=2):
    fl = {
        'strategy': strategy,
        'aggregation': aggregation,
        'num_clients': 3,
        'num_rounds': num_rounds,
        'local_epochs': 1,
    }
    if qualities is not None:
        fl['quality_weights_by_client_id'] = qualities
    return {
        'experiment': f'test_{strategy}_{aggregation}',
        'seed': 42,
        'dataset': {'name': 'synthetic-traffic-smoke', 'num_steps': 120, 'sample_minutes': 15, 'hist_len': 8, 'horizons': [1]},
        'fl': fl,
        'model': {'backbone': 'gru', 'hidden_dim': 8},
        'train': {'device': 'cpu', 'batch_size': 8, 'lr': 0.003},
    }


class ScaffoldAndAdaptiveAggregationTests(unittest.TestCase):
    def test_quality_weighted_constant_q_matches_fedavg_exactly(self):
        with tempfile.TemporaryDirectory() as tmp:
            base_dir = Path(tmp) / 'fedavg'
            const_dir = Path(tmp) / 'fedavg_const_q'
            rep_base = run_fedavg(_synthetic_config('fedavg', 'fedavg'), base_dir)
            rep_const = run_fedavg(
                _synthetic_config('fedavg', 'quality_weighted', {'0': 0.75, '1': 0.75, '2': 0.75}),
                const_dir,
            )
            w_base = torch.load(base_dir / 'model.pt', weights_only=True)['state_dict']
            w_const = torch.load(const_dir / 'model.pt', weights_only=True)['state_dict']
            for name in w_base:
                torch.testing.assert_close(w_base[name], w_const[name], rtol=1e-6, atol=1e-7)
            self.assertIn('aggregation_logs', rep_const)
            self.assertEqual(len(rep_const['aggregation_logs']), 2)
            self.assertFalse(rep_const['aggregation_logs'][0]['fallback_used'])
            self.assertAlmostEqual(
                rep_base['validation_history'][2][0]['mae_kmh'],
                rep_const['validation_history'][2][0]['mae_kmh'],
                places=6,
            )

    def test_quality_weighted_zero_q_falls_back_to_fedavg_and_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            base_dir = Path(tmp) / 'fedavg'
            zero_dir = Path(tmp) / 'fedavg_zero_q'
            run_fedavg(_synthetic_config('fedavg', 'fedavg'), base_dir)
            rep_zero = run_fedavg(
                _synthetic_config('fedavg', 'quality_weighted', {'0': 0.0, '1': 0.0, '2': 0.0}),
                zero_dir,
            )
            w_base = torch.load(base_dir / 'model.pt', weights_only=True)['state_dict']
            w_zero = torch.load(zero_dir / 'model.pt', weights_only=True)['state_dict']
            for name in w_base:
                torch.testing.assert_close(w_base[name], w_zero[name], rtol=1e-6, atol=1e-7)
            self.assertTrue(all(entry['fallback_used'] for entry in rep_zero['aggregation_logs']))

    def test_quality_weighted_nonuniform_q_shifts_weights(self):
        strategy = CheckedFedAvg(2, quality_weighted=True)
        meta = Metadata(
            run_id=1, message_id='m', src_node_id=1, dst_node_id=0,
            reply_to_message_id='r', group_id='1', created_at=0.0, ttl=10.0,
            message_type='train', src_task_id=1, dst_task_id=0,
        )
        r1 = Message(content=RecordDict({
            'arrays': ArrayRecord({'w': torch.tensor([0.0])}),
            'metrics': MetricRecord({'num-examples': 10, 'quality-q': 0.25, 'partition-id': 0, 'created-round': 1, 'train_loss': 1.0}),
        }), metadata=meta)
        r2 = Message(content=RecordDict({
            'arrays': ArrayRecord({'w': torch.tensor([4.0])}),
            'metrics': MetricRecord({'num-examples': 10, 'quality-q': 0.75, 'partition-id': 1, 'created-round': 1, 'train_loss': 2.0}),
        }), metadata=meta)
        arrays, _ = strategy.aggregate_train(1, [r1, r2])
        # Weights: 0.25 vs 0.75 -> 0.25 * 0 + 0.75 * 4 = 3.0
        self.assertAlmostEqual(arrays.to_torch_state_dict()['w'].item(), 3.0, places=6)
        self.assertEqual(strategy.aggregation_logs[0]['clients'][0]['effective_weight'], 0.25)
        self.assertEqual(strategy.aggregation_logs[0]['clients'][1]['effective_weight'], 0.75)

    def test_scaffold_option1_and_option2_reduce_to_zero_correction_on_equal_controls(self):
        torch.manual_seed(7)
        x = torch.randn(8, 3)
        y = torch.randn(8, 1)
        loader = DataLoader(TensorDataset(x, y), batch_size=4)
        m1 = torch.nn.Linear(3, 1)
        m2 = torch.nn.Linear(3, 1)
        m2.load_state_dict(m1.state_dict())
        c = zero_control(m1.state_dict())
        _, new_c1, delta_c1 = client_scaffold_step(m1, loader, 1, 0.01, c, c, option='option1')
        _, new_c2, delta_c2 = client_scaffold_step(m2, loader, 1, 0.01, c, c, option='option2')
        for name in c:
            torch.testing.assert_close(new_c1[name], delta_c1[name])
            torch.testing.assert_close(new_c2[name], delta_c2[name])
            self.assertTrue(torch.isfinite(new_c1[name]).all())
            self.assertTrue(torch.isfinite(new_c2[name]).all())

    def test_scaffold_end_to_end_flower_run_and_byte_accounting(self):
        with tempfile.TemporaryDirectory() as tmp:
            fedavg_dir = Path(tmp) / 'fedavg'
            scaf_dir = Path(tmp) / 'scaffold'
            rep_fedavg = run_fedavg(_synthetic_config('fedavg', 'fedavg', num_rounds=3), fedavg_dir)
            rep_scaf = run_fedavg(_synthetic_config('scaffold', 'fedavg', num_rounds=3), scaf_dir)
            self.assertEqual(rep_scaf['status'], 'passed')
            self.assertEqual(rep_scaf['aggregation_rounds_verified'], [1, 2, 3])
            # SCAFFOLD transmits global+control on train down and model+delta_control on train up
            # (5x model payload per round/client vs 3x for FedAvg across train_down, train_up, eval_down)
            self.assertGreater(rep_scaf['logical_model_bytes'], rep_fedavg['logical_model_bytes'])
            self.assertEqual(rep_scaf['logical_model_bytes'] * 3, rep_fedavg['logical_model_bytes'] * 5)

    def test_ditto_per_client_lambda_override(self):
        config = {'fl': {'ditto': {'local_epochs': 1, 'lr': 0.01, 'lambda': 0.1, 'lambda_by_client_id': {'1': 1.0}}}}
        model = torch.nn.Linear(1, 1, bias=False)
        with torch.no_grad():
            model.weight.zero_()
        zeros = torch.zeros(1, 1)
        loader = [(zeros, zeros)]
        seen = []
        from unittest.mock import patch

        def capture(m, ld, epochs, lr, *, proximal_mu, proximal_reference):
            seen.append(proximal_mu)

        with (patch('src.fl.strategies.ditto.make_model', return_value=model),
              patch('src.fl.strategies.ditto.client_loaders', return_value={'train': loader}),
              patch('src.fl.strategies.ditto.train_local', side_effect=capture)):
            update_personal_model(config, RecordDict(), {'weight': torch.ones(1, 1)}, 0, 1)
            update_personal_model(config, RecordDict(), {'weight': torch.ones(1, 1)}, 1, 1)
        self.assertEqual(seen, [0.1, 1.0])


if __name__ == '__main__':
    unittest.main()
