"""Unit tests for SCAFFOLD strategy logic and control variates math."""

import unittest
import torch
import torch.nn as nn
from src.fl.strategies.scaffold import (
    init_control_variates,
    scaffold_step,
    compute_new_control_variate,
    aggregate_scaffold,
)


class SimpleLinearModel(nn.Module):
    def __init__(self):
        super().__init__()
        self.fc = nn.Linear(4, 1, bias=False)
        self.fc.weight.data.fill_(1.0)

    def forward(self, x):
        return self.fc(x)


class TestScaffold(unittest.TestCase):
    def test_init_control_variates(self):
        model = SimpleLinearModel()
        cv = init_control_variates(model)
        self.assertEqual(len(cv), 1)
        self.assertEqual(cv[0].shape, model.fc.weight.shape)
        self.assertTrue(torch.all(cv[0] == 0.0))

    def test_scaffold_step(self):
        model = SimpleLinearModel()
        c_local = [torch.tensor([[0.5, 0.5, 0.5, 0.5]])]
        c_global = [torch.tensor([[0.2, 0.2, 0.2, 0.2]])]
        lr = 0.1

        # Tạo gradient giả lập
        x = torch.ones((1, 4))
        y = model(x)
        loss = y.sum()
        loss.backward()

        # p.grad ban đầu là x = [1, 1, 1, 1]
        # corrected_grad = g - c_k + c = 1.0 - 0.5 + 0.2 = 0.7
        # new_weight = 1.0 - 0.1 * 0.7 = 0.93
        scaffold_step(model, c_local, c_global, lr)
        expected_weight = torch.tensor([[0.93, 0.93, 0.93, 0.93]])
        self.assertTrue(torch.allclose(model.fc.weight.data, expected_weight, atol=1e-5))

    def test_compute_new_control_variate(self):
        w_init = [torch.tensor([[1.0, 1.0, 1.0, 1.0]])]
        w_final = [torch.tensor([[0.8, 0.8, 0.8, 0.8]])]
        c_local = [torch.tensor([[0.1, 0.1, 0.1, 0.1]])]
        c_global = [torch.tensor([[0.05, 0.05, 0.05, 0.05]])]
        num_steps = 2
        lr = 0.1
        # factor = 1.0 / (2 * 0.1) = 5.0
        # diff = 1.0 - 0.8 = 0.2
        # c_plus = c_i - c + 5.0 * 0.2 = 0.1 - 0.05 + 1.0 = 1.05
        # delta = 1.05 - 0.1 = 0.95
        c_new, delta_c = compute_new_control_variate(w_init, w_final, c_local, c_global, num_steps, lr)
        self.assertTrue(torch.allclose(c_new[0], torch.tensor([[1.05, 1.05, 1.05, 1.05]])))
        self.assertTrue(torch.allclose(delta_c[0], torch.tensor([[0.95, 0.95, 0.95, 0.95]])))

    def test_aggregate_scaffold(self):
        w_global = [torch.tensor([[1.0, 1.0]])]
        delta_w1 = [torch.tensor([[-0.2, -0.2]])]
        delta_w2 = [torch.tensor([[-0.4, -0.4]])]
        c_global = [torch.tensor([[0.0, 0.0]])]
        delta_c1 = [torch.tensor([[0.2, 0.2]])]
        delta_c2 = [torch.tensor([[0.4, 0.4]])]
        
        # avg_delta_w = (-0.2 + -0.4) / 2 = -0.3
        # w_new = 1.0 + 1.0 * (-0.3) = 0.7
        # c_new = 0.0 + (1/2) * (0.2 + 0.4) = 0.3
        new_w, new_c = aggregate_scaffold(
            w_global,
            [delta_w1, delta_w2],
            c_global,
            [delta_c1, delta_c2],
            num_total_clients=2,
            server_lr=1.0,
        )
        self.assertTrue(torch.allclose(new_w[0], torch.tensor([[0.7, 0.7]])))
        self.assertTrue(torch.allclose(new_c[0], torch.tensor([[0.3, 0.3]])))


if __name__ == "__main__":
    unittest.main()
