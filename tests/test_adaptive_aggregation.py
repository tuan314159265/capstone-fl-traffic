"""Unit tests for Adaptive Aggregation strategy (docs/23_SERVER_AGGREGATION_SPEC.md)."""

import unittest
import torch
import torch.nn as nn
from src.fl.strategies.adaptive_aggregation import (
    calculate_freshness,
    calculate_client_weight,
    adaptive_aggregate,
)


class LinearTrafficModel(nn.Module):
    def __init__(self):
        super().__init__()
        self.fc = nn.Linear(2, 1, bias=False)
        self.fc.weight.data.fill_(1.0)

    def forward(self, x):
        return self.fc(x)


class TestAdaptiveAggregation(unittest.TestCase):
    def test_freshness_decay(self):
        # Tại t = 0 -> F = 1.0
        self.assertAlmostEqual(calculate_freshness(0.0, tau=60.0), 1.0)
        # Tại t = 60 phút -> F = 1/e ~ 0.367879
        self.assertAlmostEqual(calculate_freshness(60.0, tau=60.0), 0.36787944117144233, places=5)
        # Tại t < 0 (không trễ) -> F = 1.0
        self.assertAlmostEqual(calculate_freshness(-10.0, tau=60.0), 1.0)

    def test_quality_filtering(self):
        # Client có quality < min_quality (0.2) -> weight = 0.0
        w = calculate_client_weight(
            num_samples=100,
            total_samples=200,
            quality_score=0.15,
            delay_minutes=0.0,
            min_quality=0.2,
        )
        self.assertEqual(w, 0.0)

    def test_client_weight_calculation(self):
        # 100/200 = 0.5; quality = 0.8; delay = 0 -> weight = 0.5 * 0.8 * 1.0 = 0.4
        w = calculate_client_weight(
            num_samples=100,
            total_samples=200,
            quality_score=0.8,
            delay_minutes=0.0,
            tau=60.0,
        )
        self.assertAlmostEqual(w, 0.4)

    def test_zero_sum_fallback(self):
        # Khi tất cả client đều bị loại chất lượng kém
        global_model = LinearTrafficModel()
        initial_weight = global_model.fc.weight.data.clone()

        client_weights = [
            {"fc.weight": torch.tensor([[10.0, 10.0]])},
            {"fc.weight": torch.tensor([[20.0, 20.0]])},
        ]
        client_meta = [
            {"num_samples": 50, "quality_score": 0.05, "delay_minutes": 100.0},
            {"num_samples": 50, "quality_score": 0.10, "delay_minutes": 200.0},
        ]

        model, diag = adaptive_aggregate(global_model, client_weights, client_meta, min_quality=0.2)
        self.assertEqual(diag["status"], "fallback")
        self.assertEqual(diag["eligible_clients"], 0)
        self.assertTrue(torch.all(model.fc.weight.data == initial_weight))

    def test_adaptive_aggregate_success(self):
        # Client 1: fresh (delay=0), good quality=1.0, samples=100 -> weight_raw = 0.5 * 1.0 * 1.0 = 0.5
        # Client 2: delayed=60min, quality=1.0, samples=100 -> weight_raw = 0.5 * 1.0 * (1/e) = 0.5 / e ~ 0.1839
        global_model = LinearTrafficModel()
        client_weights = [
            {"fc.weight": torch.tensor([[2.0, 2.0]])},
            {"fc.weight": torch.tensor([[4.0, 4.0]])},
        ]
        client_meta = [
            {"num_samples": 100, "quality_score": 1.0, "delay_minutes": 0.0},
            {"num_samples": 100, "quality_score": 1.0, "delay_minutes": 60.0},
        ]

        model, diag = adaptive_aggregate(global_model, client_weights, client_meta, tau=60.0)
        self.assertEqual(diag["status"], "success")
        self.assertEqual(diag["eligible_clients"], 2)

        # Do Client 1 tươi mới hơn rất nhiều nên mô hình toàn cục phải lệch mạnh về phía Client 1 (gần 2.0 hơn 4.0)
        final_val = model.fc.weight.data[0, 0].item()
        self.assertGreater(final_val, 2.0)
        self.assertLess(final_val, 3.0)  # Thấp hơn trung bình cộng 3.0 vì Client 1 chiếm đa số trọng số


if __name__ == "__main__":
    unittest.main()
