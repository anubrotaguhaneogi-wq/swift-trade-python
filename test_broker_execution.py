
"""Swift Trade Broker Execution Engine Tests
Version: 2.0.0
"""

import unittest

from broker_execution import create_broker


class PaperBrokerTests(unittest.TestCase):

    def setUp(self):
        self.broker = create_broker(
            mode="PAPER",
            capital=100000,
            max_order_value=25000,
            max_open_positions=5,
        )

    def test_buy_order(self):
        result = self.broker.place_order(
            "RELIANCE", "BUY", 2, 1500,
            stop_loss=1450,
            target=1600,
        )

        self.assertTrue(result["success"])
        self.assertEqual(
            self.broker.get_positions()["RELIANCE"]["quantity"],
            2,
        )

    def test_sell_order_and_profit(self):
        self.broker.place_order("RELIANCE", "BUY", 2, 1500)

        result = self.broker.place_order(
            "RELIANCE", "SELL", 1, 1550
        )

        self.assertTrue(result["success"])
        self.assertEqual(
            self.broker.get_account_summary()["realized_pnl"],
            50.0,
        )

    def test_duplicate_request(self):
        self.broker.place_order(
            "TCS", "BUY", 1, 3000,
            request_id="TEST-001",
        )

        result = self.broker.place_order(
            "TCS", "BUY", 1, 3000,
            request_id="TEST-001",
        )

        self.assertEqual(result["status"], "DUPLICATE")
        self.assertEqual(
            self.broker.get_positions()["TCS"]["quantity"],
            1,
        )

    def test_limit_order_rejected(self):
        with self.assertRaises(ValueError):
            self.broker.place_order(
                "TCS", "BUY", 1, 3000,
                order_type="LIMIT",
            )

    def test_overselling_rejected(self):
        self.broker.place_order("TCS", "BUY", 1, 3000)

        with self.assertRaises(ValueError):
            self.broker.place_order(
                "TCS", "SELL", 2, 3100
            )

    def test_invalid_stop_loss_rejected(self):
        with self.assertRaises(ValueError):
            self.broker.place_order(
                "TCS", "BUY", 1, 3000,
                stop_loss=3100,
            )

    def test_live_trading_disabled(self):
        with self.assertRaises(RuntimeError):
            create_broker(mode="LIVE")


if __name__ == "__main__":
    unittest.main(verbosity=2)
    
