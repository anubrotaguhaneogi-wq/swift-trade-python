
"""
Swift Trade - Safe Paper Broker Execution Engine
Version: 2.0.0
Mode: PAPER ONLY

This module simulates orders using the price supplied by the caller.
It does NOT connect to Groww or place real market orders.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from math import isfinite
from threading import RLock
from typing import Any, Dict, Optional
from uuid import uuid4


DEFAULT_CAPITAL = 100_000.0
DEFAULT_MAX_ORDER_VALUE = 25_000.0
DEFAULT_MAX_OPEN_POSITIONS = 5
ALLOWED_SIDES = {"BUY", "SELL"}
ALLOWED_ORDER_TYPES = {"MARKET"}


def _positive_decimal(value: Any, field_name: str) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a positive number")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"{field_name} must be a valid number") from None
    if not result.is_finite() or result <= 0:
        raise ValueError(f"{field_name} must be greater than zero")
    return result


def _money(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01")))


@dataclass
class Order:
    order_id: str
    symbol: str
    side: str
    quantity: int
    order_type: str
    price: float
    status: str
    created_at: str
    message: str = ""


@dataclass
class Position:
    symbol: str
    quantity: int
    average_price: float
    side: str = "BUY"
    stop_loss: Optional[float] = None
    target: Optional[float] = None


class BrokerAdapter:
    """Interface contract for a future broker adapter."""

    def place_order(self, **kwargs):
        raise NotImplementedError

    def get_order_status(self, order_id: str):
        raise NotImplementedError

    def get_positions(self):
        raise NotImplementedError

    def cancel_order(self, order_id: str):
        raise NotImplementedError


class PaperBroker(BrokerAdapter):
    """
    In-memory paper broker.

    `price` is treated as the simulated execution price.
    Fees, taxes, slippage and live quotes are not modelled.
    """

    def __init__(
        self,
        capital: float = DEFAULT_CAPITAL,
        max_order_value: float = DEFAULT_MAX_ORDER_VALUE,
        max_open_positions: int = DEFAULT_MAX_OPEN_POSITIONS,
    ):
        capital_d = _positive_decimal(capital, "capital")
        max_value_d = _positive_decimal(max_order_value, "max_order_value")

        if isinstance(max_open_positions, bool) or not isinstance(max_open_positions, int):
            raise ValueError("max_open_positions must be a positive integer")
        if max_open_positions <= 0:
            raise ValueError("max_open_positions must be a positive integer")

        self.initial_capital = float(capital_d)
        self.cash = float(capital_d)
        self.max_order_value = float(max_value_d)
        self.max_open_positions = max_open_positions

        self.orders: Dict[str, Order] = {}
        self.positions: Dict[str, Position] = {}
        self.processed_requests: Dict[str, str] = {}
        self.realized_pnl = 0.0
        self.lock = RLock()
        
    def place_order(
        self,
        symbol: str,
        side: str,
        quantity: int,
        price: float,
        order_type: str = "MARKET",
        stop_loss: Optional[float] = None,
        target: Optional[float] = None,
        request_id: Optional[str] = None,
    ) -> Dict[str, Any]:

        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("Invalid stock symbol")
        symbol = symbol.strip().upper()

        if not isinstance(side, str) or side.strip().upper() not in ALLOWED_SIDES:
            raise ValueError("Side must be BUY or SELL")
        side = side.strip().upper()

        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer")

        if not isinstance(order_type, str) or order_type.strip().upper() not in ALLOWED_ORDER_TYPES:
            raise ValueError("Only MARKET orders are supported")
        order_type = order_type.strip().upper()

        price_d = _positive_decimal(price, "price")
        sl_d = _positive_decimal(stop_loss, "stop_loss") if stop_loss is not None else None
        target_d = _positive_decimal(target, "target") if target is not None else None

        if sl_d is not None:
            if side == "BUY" and sl_d >= price_d:
                raise ValueError("BUY stop_loss must be below execution price")
            if side == "SELL" and sl_d <= price_d:
                raise ValueError("SELL stop_loss must be above execution price")

        if target_d is not None:
            if side == "BUY" and target_d <= price_d:
                raise ValueError("BUY target must be above execution price")
            if side == "SELL" and target_d >= price_d:
                raise ValueError("SELL target must be below execution price")

        order_value_d = price_d * quantity

        if order_value_d > Decimal(str(self.max_order_value)):
            raise ValueError("Order exceeds maximum order value")

        with self.lock:

            if request_id is not None:
                if not isinstance(request_id, str) or not request_id.strip():
                    raise ValueError("request_id must be a non-empty string")

                request_id = request_id.strip()
                previous_order_id = self.processed_requests.get(request_id)

                if previous_order_id:
                    return {
                        "success": False,
                        "status": "DUPLICATE",
                        "message": "Request already processed",
                        "order_id": previous_order_id,
                    }

            existing = self.positions.get(symbol)

            if side == "BUY":
                if existing is not None and existing.side != "BUY":
                    raise ValueError("Close existing short position first")

                if existing is None and len(self.positions) >= self.max_open_positions:
                    raise ValueError("Maximum open positions reached")

                if order_value_d > Decimal(str(self.cash)):
                    raise ValueError("Insufficient paper trading cash")

            else:
                if existing is None or existing.side != "BUY":
                    raise ValueError("No matching BUY position available to sell")

                if quantity > existing.quantity:
                    raise ValueError("SELL quantity exceeds available position")

            order_id = str(uuid4())

            order = Order(
                order_id=order_id,
                symbol=symbol,
                side=side,
                quantity=quantity,
                order_type=order_type,
                price=float(price_d),
                status="FILLED",
                created_at=datetime.now(timezone.utc).isoformat(),
                message="Paper order executed at supplied simulated price",
            )

            if side == "BUY":

                if existing is None:
                    self.positions[symbol] = Position(
                        symbol=symbol,
                        quantity=quantity,
                        average_price=float(price_d),
                        stop_loss=float(sl_d) if sl_d is not None else None,
                        target=float(target_d) if target_d is not None else None,
                    )
                else:
                    old_qty = existing.quantity
                    new_qty = old_qty + quantity

                    avg = (
                        Decimal(str(existing.average_price)) * old_qty
                        + price_d * quantity
                    ) / new_qty

                    existing.quantity = new_qty
                    existing.average_price = float(avg)

                    if sl_d is not None:
                        existing.stop_loss = float(sl_d)

                    if target_d is not None:
                        existing.target = float(target_d)

                self.cash = _money(Decimal(str(self.cash)) - order_value_d)

            else:
                pnl = (
                    price_d - Decimal(str(existing.average_price))
                ) * quantity

                self.realized_pnl = _money(
                    Decimal(str(self.realized_pnl)) + pnl
                )

                self.cash = _money(
                    Decimal(str(self.cash)) + order_value_d
                )

                existing.quantity -= quantity

                if existing.quantity == 0:
                    del self.positions[symbol]

            self.orders[order_id] = order

            if request_id:
                self.processed_requests[request_id] = order_id

            return {
                "success": True,
                "status": order.status,
                "order": asdict(order),
                "cash_balance": round(self.cash, 2),
                "realized_pnl": round(self.realized_pnl, 2),
            }

    def get_order_status(self, order_id: str) -> Dict[str, Any]:
        with self.lock:
            order = self.orders.get(order_id)

            if order is None:
                return {
                    "success": False,
                    "message": "Order not found",
                }

            return {
                "success": True,
                "order": asdict(order),
            }

    def get_positions(self) -> Dict[str, Dict[str, Any]]:
        with self.lock:
            return {
                symbol: asdict(position)
                for symbol, position in self.positions.items()
            }
            
    def cancel_order(self, order_id: str) -> Dict[str, Any]:
        with self.lock:
            order = self.orders.get(order_id)

            if order is None:
                return {
                    "success": False,
                    "message": "Order not found",
                }

            if order.status == "FILLED":
                return {
                    "success": False,
                    "message": "Filled paper order cannot be cancelled",
                }

            order.status = "CANCELLED"

            return {
                "success": True,
                "message": "Order cancelled",
            }

    def get_account_summary(self) -> Dict[str, Any]:
        with self.lock:
            invested = sum(
                position.quantity * position.average_price
                for position in self.positions.values()
            )

            return {
                "initial_capital": round(self.initial_capital, 2),
                "cash_balance": round(self.cash, 2),
                "invested_value": round(invested, 2),
                "open_positions": len(self.positions),
                "total_orders": len(self.orders),
                "realized_pnl": round(self.realized_pnl, 2),
                "mode": "PAPER",
                "persistence": "IN_MEMORY",
                "live_trading": False,
            }


class LiveBroker(BrokerAdapter):

    def __init__(self):
        raise RuntimeError(
            "LIVE trading is disabled. "
            "No broker API is connected or authorized."
        )


def create_broker(
    mode: str = "PAPER",
    capital: float = DEFAULT_CAPITAL,
    max_order_value: float = DEFAULT_MAX_ORDER_VALUE,
    max_open_positions: int = DEFAULT_MAX_OPEN_POSITIONS,
):

    if not isinstance(mode, str):
        raise ValueError("Mode must be PAPER or LIVE")

    mode = mode.strip().upper()

    if mode == "PAPER":
        return PaperBroker(
            capital=capital,
            max_order_value=max_order_value,
            max_open_positions=max_open_positions,
        )

    if mode == "LIVE":
        raise RuntimeError(
            "LIVE mode is unavailable until a broker adapter "
            "and safety checks are implemented."
        )

    raise ValueError("Mode must be PAPER or LIVE")


if __name__ == "__main__":

    broker = create_broker(
        mode="PAPER",
        capital=100000,
    )

    buy = broker.place_order(
        symbol="RELIANCE",
        side="BUY",
        quantity=2,
        price=1500,
        stop_loss=1450,
        target=1600,
        request_id="SELFTEST-BUY-001",
    )

    sell = broker.place_order(
        symbol="RELIANCE",
        side="SELL",
        quantity=1,
        price=1550,
        request_id="SELFTEST-SELL-001",
    )

    print("\nBUY RESULT")
    print(buy)

    print("\nSELL RESULT")
    print(sell)

    print("\nOPEN POSITIONS")
    print(broker.get_positions())

    print("\nACCOUNT SUMMARY")
    print(broker.get_account_summary())
    
