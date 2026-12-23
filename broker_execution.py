
"""
Swift Trade - Broker Execution Engine
Version: 1.0
Mode: Paper Trading + Broker Adapter Interface

IMPORTANT:
Live trading is disabled until a real broker adapter
is implemented and explicitly configured.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional, Dict, Any
from uuid import uuid4
from threading import RLock


# =========================================================
# CONFIGURATION
# =========================================================

DEFAULT_CAPITAL = 100000.0
DEFAULT_MAX_ORDER_VALUE = 25000.0
DEFAULT_MAX_OPEN_POSITIONS = 5

ALLOWED_SIDES = {"BUY", "SELL"}
ALLOWED_ORDER_TYPES = {"MARKET", "LIMIT"}

IST_LABEL = "Asia/Kolkata"


# =========================================================
# DATA MODELS
# =========================================================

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
    side: str
    stop_loss: Optional[float] = None
    target: Optional[float] = None

    @property
    def market_value(self) -> float:
        return abs(self.quantity * self.average_price)


# =========================================================
# VALIDATION
# =========================================================

def validate_order(
    symbol: str,
    side: str,
    quantity: int,
    price: float,
    order_type: str,
) -> None:

    if not symbol or not isinstance(symbol, str):
        raise ValueError("Invalid stock symbol")

    if side not in ALLOWED_SIDES:
        raise ValueError("Side must be BUY or SELL")

    if not isinstance(quantity, int) or quantity <= 0:
        raise ValueError("Quantity must be a positive integer")

    if order_type not in ALLOWED_ORDER_TYPES:
        raise ValueError("Invalid order type")

    if not isinstance(price, (int, float)) or price <= 0:
        raise ValueError("Price must be greater than zero")


# =========================================================
# BROKER INTERFACE
# =========================================================

class BrokerAdapter:

    def place_order(self, **kwargs):
        raise NotImplementedError

    def get_order_status(self, order_id: str):
        raise NotImplementedError

    def get_positions(self):
        raise NotImplementedError

    def cancel_order(self, order_id: str):
        raise NotImplementedError


# =========================================================
# PAPER TRADING ENGINE
# =========================================================

class PaperBroker(BrokerAdapter):

    def __init__(
        self,
        capital: float = DEFAULT_CAPITAL,
        max_order_value: float = DEFAULT_MAX_ORDER_VALUE,
        max_open_positions: int = DEFAULT_MAX_OPEN_POSITIONS,
    ):

        if capital <= 0:
            raise ValueError("Capital must be positive")

        self.initial_capital = float(capital)
        self.cash = float(capital)

        self.max_order_value = float(max_order_value)
        self.max_open_positions = int(max_open_positions)

        self.orders: Dict[str, Order] = {}
        self.positions: Dict[str, Position] = {}

        self.processed_requests = set()
        self.lock = RLock()

    # -----------------------------------------------------
    # PLACE ORDER
    # -----------------------------------------------------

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

        symbol = symbol.strip().upper()
        side = side.upper()
        order_type = order_type.upper()

        validate_order(
            symbol,
            side,
            quantity,
            price,
            order_type,
        )

        if stop_loss is not None and stop_loss <= 0:
            raise ValueError("Invalid stop loss")

        if target is not None and target <= 0:
            raise ValueError("Invalid target")

        if stop_loss is not None and target is not None:
            if side == "BUY" and not (
                stop_loss < price < target
            ):
                raise ValueError(
                    "BUY requires Stop Loss < Price < Target"
                )

            if side == "SELL" and not (
                target < price < stop_loss
            ):
                raise ValueError(
                    "SELL requires Target < Price < Stop Loss"
                )

        with self.lock:

            # Prevent duplicate order submissions
            if request_id and request_id in self.processed_requests:
                return {
                    "success": False,
                    "status": "DUPLICATE",
                    "message": "Request already processed",
                }

            order_value = quantity * float(price)

            if order_value > self.max_order_value:
                raise ValueError("Order exceeds maximum order value")

            existing = self.positions.get(symbol)

            if side == "BUY":

                if existing and existing.side == "SELL":
                    raise ValueError(
                        "Close existing SELL position first"
                    )

                if not existing and (
                    len(self.positions) >= self.max_open_positions
                ):
                    raise ValueError("Maximum open positions reached")

                if order_value > self.cash:
                    raise ValueError("Insufficient paper trading cash")

            elif side == "SELL":

                if not existing or existing.side != "BUY":
                    raise ValueError(
                        "No matching BUY position available to sell"
                    )

                if quantity > existing.quantity:
                    raise ValueError(
                        "SELL quantity exceeds available position"
                    )

            order_id = str(uuid4())

            order = Order(
                order_id=order_id,
                symbol=symbol,
                side=side,
                quantity=quantity,
                order_type=order_type,
                price=float(price),
                status="FILLED",
                created_at=datetime.now().isoformat(),
                message="Paper order executed",
            )

            # Execute paper transaction
            if side == "BUY":

                if existing:
                    total_qty = existing.quantity + quantity

                    average_price = (
                        existing.quantity * existing.average_price
                        + quantity * price
                    ) / total_qty

                    existing.quantity = total_qty
                    existing.average_price = average_price

                    if stop_loss is not None:
                        existing.stop_loss = stop_loss

                    if target is not None:
                        existing.target = target

                else:
                    self.positions[symbol] = Position(
                        symbol=symbol,
                        quantity=quantity,
                        average_price=float(price),
                        side="BUY",
                        stop_loss=stop_loss,
                        target=target,
                    )

                self.cash -= order_value

            else:

                existing.quantity -= quantity
                self.cash += order_value

                if existing.quantity == 0:
                    del self.positions[symbol]

            self.orders[order_id] = order

            if request_id:
                self.processed_requests.add(request_id)

            return {
                "success": True,
                "status": order.status,
                "order": asdict(order),
                "cash_balance": round(self.cash, 2),
            }

    # -----------------------------------------------------
    # ORDER STATUS
    # -----------------------------------------------------

    def get_order_status(self, order_id: str):

        order = self.orders.get(order_id)

        if not order:
            return {
                "success": False,
                "message": "Order not found",
            }

        return {
            "success": True,
            "order": asdict(order),
        }

    # -----------------------------------------------------
    # OPEN POSITIONS
    # -----------------------------------------------------

    def get_positions(self):

        return {
            symbol: asdict(position)
            for symbol, position in self.positions.items()
        }

    # -----------------------------------------------------
    # CANCEL ORDER
    # -----------------------------------------------------

    def cancel_order(self, order_id: str):

        order = self.orders.get(order_id)

        if not order:
            return {
                "success": False,
                "message": "Order not found",
            }

        if order.status == "FILLED":
            return {
                "success": False,
                "message": "Filled order cannot be cancelled",
            }

        order.status = "CANCELLED"

        return {
            "success": True,
            "message": "Order cancelled",
        }

    # -----------------------------------------------------
    # ACCOUNT SUMMARY
    # -----------------------------------------------------

    def get_account_summary(self):

        invested = sum(
            position.market_value
            for position in self.positions.values()
        )

        return {
            "initial_capital": round(self.initial_capital, 2),
            "cash_balance": round(self.cash, 2),
            "invested_value": round(invested, 2),
            "open_positions": len(self.positions),
            "total_orders": len(self.orders),
            "mode": "PAPER",
        }


# =========================================================
# LIVE BROKER PLACEHOLDER
# =========================================================

class LiveBroker(BrokerAdapter):

    def __init__(self):
        raise NotImplementedError(
            "Live trading is disabled. "
            "Configure a supported broker adapter first."
        )


# =========================================================
# EXECUTION FACTORY
# =========================================================

def create_broker(
    mode: str = "PAPER",
    capital: float = DEFAULT_CAPITAL,
):

    mode = mode.strip().upper()

    if mode == "PAPER":
        return PaperBroker(capital=capital)

    if mode == "LIVE":
        raise RuntimeError(
            "LIVE mode is unavailable until broker integration "
            "and safety checks are completed."
        )

    raise ValueError("Mode must be PAPER or LIVE")


# =========================================================
# QUICK SELF TEST
# =========================================================

if __name__ == "__main__":

    broker = create_broker(
        mode="PAPER",
        capital=100000,
    )

    result = broker.place_order(
        symbol="RELIANCE",
        side="BUY",
        quantity=2,
        price=1500,
        stop_loss=1450,
        target=1600,
        request_id="TEST-ORDER-001",
    )

    print("\nORDER RESULT")
    print(result)

    print("\nOPEN POSITIONS")
    print(broker.get_positions())

    print("\nACCOUNT SUMMARY")
    print(broker.get_account_summary())

  
