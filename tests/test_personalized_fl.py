"""Unit tests for Personalized FL strategies: Ditto and FedRep."""

import unittest
import torch
import torch.nn as nn
from src.fl.strategies.ditto import (
    ditto_proximal_loss,
    train_personalized_ditto_step,
)
from src.fl.strategies.fedrep import (
    freeze_module,
    unfreeze_module,
)


class DummyModel(nn.Module):
    def __init__(self):
        super().__init__()
        self.fc = nn.Linear(4, 1, bias=False)
        self.fc.weight.data.fill_(1.0)

    def forward(self, x):
        return self.fc(x)


class TestPersonalizedFL(unittest.TestCase):
    def test_ditto_proximal_loss(self):
        model_v = DummyModel()
        model_w = DummyModel()
        model_v.fc.weight.data.fill_(2.0)
        model_w.fc.weight.data.fill_(1.0)

        # diff = 2.0 - 1.0 = 1.0 -> sum(diff^2) = 4 * 1.0 = 4.0
        # loss = 0.5 * lambda * 4.0 = 2.0 * lambda
        loss = ditto_proximal_loss(model_v, model_w, lambda_reg=0.5)
        self.assertAlmostEqual(loss.item(), 1.0)

    def test_train_personalized_ditto_step(self):
        model_v = DummyModel()
        model_w = DummyModel()
        optimizer = torch.optim.SGD(model_v.parameters(), lr=0.1)
        x = torch.ones((2, 4))
        y = torch.zeros((2, 1))

        loss_val = train_personalized_ditto_step(
            model_v, model_w, x, y, optimizer, lambda_reg=0.1
        )
        self.assertGreater(loss_val, 0.0)

    def test_fedrep_freeze_unfreeze(self):
        model = DummyModel()
        freeze_module(model)
        for p in model.parameters():
            self.assertFalse(p.requires_grad)

        unfreeze_module(model)
        for p in model.parameters():
            self.assertTrue(p.requires_grad)


if __name__ == "__main__":
    unittest.main()
