
"""
SWIFT TRADE | PROFESSIONAL SIGNAL MANAGER
Version: 1.0.0

Features:
- Duplicate signal prevention
- BUY / SELL signal registration
- Active signal tracking
- Stop Loss and Target monitoring
- Signal lifecycle management
- Signal history
- Expired signal management

Storage: In-memory (database persistence will be added separately).
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from threading import RLock

import pandas as pd


# ============================================================
# 01. CONFIGURATION
# ============================================================

ENGINE_NAME = "SWIFT TRADE SIGNAL MANAGER"
ENGINE_VERSION = "1.0.0"

IST = "Asia/Kolkata"

VALID_DIRECTIONS = {"BUY", "SELL"}
VALID_STATUSES = {
    "ACTIVE",
    "TARGET_1",
    "TARGET_2",
    "STOP_LOSS",
    "EXPIRED",
    "CLOSED",
}

DEFAULT_EXPIRY_HOURS = 8
MAX_HISTORY = 5000


# ============================================================
# 02. TIME UTILITIES
# ============================================================

def current_time() -> pd.Timestamp:
    return pd.Timestamp.now(tz=IST)


def normalize_time(value: Any) -> pd.Timestamp:
    timestamp = pd.Timestamp(value)

    if timestamp.tzinfo is None:
        return timestamp.tz_localize(IST)

    return timestamp.tz_convert(IST)


# ============================================================
# 03. SIGNAL MODEL
# ============================================================

@dataclass
class ManagedSignal:

    signal_id: str
    symbol: str
    market: str
    direction: str
    timeframe: str

    entry: float
    stop_loss: float
    target_1: float
    target_2: float

    status: str
    created_at: str
    expires_at: str

    last_price: Optional[float] = None
    closed_at: Optional[str] = None
    close_reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ============================================================
# 04. SIGNAL MANAGER
# ============================================================

class SignalManager:

    def __init__(
        self,
        max_history: int = MAX_HISTORY,
        expiry_hours: int = DEFAULT_EXPIRY_HOURS,
    ):

        self.max_history = max_history
        self.expiry_hours = expiry_hours

        self.active_signals: Dict[
            str, ManagedSignal
        ] = {}

        self.history: List[
            ManagedSignal
        ] = []

        self.lock = RLock()

    # --------------------------------------------------------
    # SIGNAL VALIDATION
    # --------------------------------------------------------

    def validate_signal(
        self,
        signal: Dict[str, Any],
    ) -> tuple[bool, str]:

        required = [
            "symbol",
            "direction",
            "entry",
            "stop_loss",
            "target_1",
            "target_2",
        ]

        if not isinstance(signal, dict):
            return False, "Signal must be a dictionary"

        if not all(key in signal for key in required):
            return False, "Missing required signal fields"

        direction = str(
            signal["direction"]
        ).upper()

        if direction not in VALID_DIRECTIONS:
            return False, "Invalid signal direction"

        try:
            entry = float(signal["entry"])
            stop = float(signal["stop_loss"])
            target_1 = float(signal["target_1"])
            target_2 = float(signal["target_2"])
        except (TypeError, ValueError):
            return False, "Invalid price values"

        import math

        prices = [entry, stop, target_1, target_2]

        if not all(math.isfinite(x) for x in prices):
            return False, "Non-finite price detected"

        if min(prices) <= 0:
            return False, "Prices must be positive"

        if direction == "BUY":
            if not stop < entry < target_1 < target_2:
                return False, "Invalid BUY price structure"

        if direction == "SELL":
            if not target_2 < target_1 < entry < stop:
                return False, "Invalid SELL price structure"

        return True, "Signal valid"

    # --------------------------------------------------------
    # UNIQUE SIGNAL ID
    # --------------------------------------------------------

    def create_signal_id(
        self,
        symbol: str,
        market: str,
        direction: str,
        timeframe: str,
        setup_id: str,
    ) -> str:

        return "|".join([
            str(market).upper(),
            str(symbol).upper(),
            str(direction).upper(),
            str(timeframe).lower(),
            str(setup_id),
        ])

    # --------------------------------------------------------
    # REGISTER NEW SIGNAL
    # --------------------------------------------------------

    def register_signal(
        self,
        signal: Dict[str, Any],
    ) -> Dict[str, Any]:

        valid, message = self.validate_signal(signal)

        if not valid:
            return {
                "success": False,
                "message": message,
            }

        symbol = str(signal["symbol"]).upper()
        market = str(signal.get("market", "NSE")).upper()
        direction = str(signal["direction"]).upper()
        timeframe = str(signal.get("timeframe", "15m"))

        setup_id = str(
            signal.get(
                "setup_id",
                signal.get("timestamp", ""),
            )
        )

        if not setup_id:
            return {
                "success": False,
                "message": "Unique setup_id is required",
            }

        signal_id = self.create_signal_id(
            symbol,
            market,
            direction,
            timeframe,
            setup_id,
        )

        with self.lock:

            if signal_id in self.active_signals:
                return {
                    "success": False,
                    "duplicate": True,
                    "message": "Duplicate active signal blocked",
                }

            now = current_time()

            expires = now + timedelta(
                hours=self.expiry_hours
            )

            managed = ManagedSignal(
                signal_id=signal_id,
                symbol=symbol,
                market=market,
                direction=direction,
                timeframe=timeframe,
                entry=float(signal["entry"]),
                stop_loss=float(signal["stop_loss"]),
                target_1=float(signal["target_1"]),
                target_2=float(signal["target_2"]),
                status="ACTIVE",
                created_at=now.isoformat(),
                expires_at=expires.isoformat(),
            )

            self.active_signals[signal_id] = managed

            return {
                "success": True,
                "duplicate": False,
                "message": "Signal registered",
                "signal": managed.to_dict(),
            }

    # --------------------------------------------------------
    # UPDATE SIGNAL WITH MARKET PRICE
    # --------------------------------------------------------

    def update_signal(
        self,
        signal_id: str,
        market_price: float,
    ) -> Dict[str, Any]:

        import math

        if not math.isfinite(float(market_price)):
            return {
                "success": False,
                "message": "Invalid market price",
            }

        if market_price <= 0:
            return {
                "success": False,
                "message": "Market price must be positive",
            }

        with self.lock:

            signal = self.active_signals.get(signal_id)

            if signal is None:
                return {
                    "success": False,
                    "message": "Active signal not found",
                }

            now = current_time()

            if now >= normalize_time(signal.expires_at):
                return self._close_signal(
                    signal_id,
                    "EXPIRED",
                    "Signal validity expired",
                )

            price = float(market_price)

            signal.last_price = price

            if signal.direction == "BUY":

                if price <= signal.stop_loss:
                    return self._close_signal(
                        signal_id,
                        "STOP_LOSS",
                        "Stop Loss reached",
                    )

                if price >= signal.target_2:
                    return self._close_signal(
                        signal_id,
                        "TARGET_2",
                        "Target 2 reached",
                    )

                if price >= signal.target_1:
                    signal.status = "TARGET_1"

            else:

                if price >= signal.stop_loss:
                    return self._close_signal(
                        signal_id,
                        "STOP_LOSS",
                        "Stop Loss reached",
                    )

                if price <= signal.target_2:
                    return self._close_signal(
                        signal_id,
                        "TARGET_2",
                        "Target 2 reached",
                    )

                if price <= signal.target_1:
                    signal.status = "TARGET_1"

            return {
                "success": True,
                "message": "Signal updated",
                "signal": signal.to_dict(),
            }

    # --------------------------------------------------------
    # CLOSE SIGNAL
    # --------------------------------------------------------

    def _close_signal(
        self,
        signal_id: str,
        status: str,
        reason: str,
    ) -> Dict[str, Any]:

        signal = self.active_signals.pop(
            signal_id,
            None,
        )

        if signal is None:
            return {
                "success": False,
                "message": "Signal not found",
            }

        signal.status = status
        signal.closed_at = current_time().isoformat()
        signal.close_reason = reason

        self.history.append(signal)

        self._trim_history()

        return {
            "success": True,
            "message": reason,
            "signal": signal.to_dict(),
        }

    # --------------------------------------------------------
    # MANUAL CLOSE
    # --------------------------------------------------------

    def close_signal(
        self,
        signal_id: str,
        reason: str = "Manually closed",
    ) -> Dict[str, Any]:

        with self.lock:

            return self._close_signal(
                signal_id,
                "CLOSED",
                reason,
            )

    # --------------------------------------------------------
    # EXPIRY MANAGEMENT
    # --------------------------------------------------------

    def expire_old_signals(self) -> int:

        expired = 0
        now = current_time()

        with self.lock:

            for signal_id, signal in list(
                self.active_signals.items()
            ):

                if now >= normalize_time(signal.expires_at):

                    self._close_signal(
                        signal_id,
                        "EXPIRED",
                        "Signal validity expired",
                    )

                    expired += 1

        return expired

    # --------------------------------------------------------
    # HISTORY MANAGEMENT
    # --------------------------------------------------------

    def _trim_history(self):

        if len(self.history) > self.max_history:
            self.history = self.history[
                -self.max_history:
            ]

    def get_active_signals(self) -> List[Dict]:

        with self.lock:
            return [
                signal.to_dict()
                for signal in self.active_signals.values()
            ]

    def get_history(
        self,
        limit: int = 100,
    ) -> List[Dict]:

        with self.lock:
            return [
                signal.to_dict()
                for signal in self.history[-limit:]
            ]

    # --------------------------------------------------------
    # DASHBOARD STATISTICS
    # --------------------------------------------------------

    def statistics(self) -> Dict[str, Any]:

        with self.lock:

            active = len(self.active_signals)

            closed = len(self.history)

            target_hits = sum(
                signal.status in {"TARGET_1", "TARGET_2"}
                for signal in self.history
            )

            stop_hits = sum(
                signal.status == "STOP_LOSS"
                for signal in self.history
            )

            return {
                "engine": ENGINE_NAME,
                "version": ENGINE_VERSION,
                "active_signals": active,
                "historical_signals": closed,
                "target_hits": target_hits,
                "stop_losses": stop_hits,
                "status": "READY",
                "storage": "IN_MEMORY",
            }


# ============================================================
# 05. DEFAULT MANAGER
# ============================================================

signal_manager = SignalManager()


def register_signal(
    signal: Dict[str, Any],
) -> Dict[str, Any]:

    return signal_manager.register_signal(signal)


def update_signal(
    signal_id: str,
    market_price: float,
) -> Dict[str, Any]:

    return signal_manager.update_signal(
        signal_id,
        market_price,
    )


def get_active_signals() -> List[Dict]:

    return signal_manager.get_active_signals()


def get_signal_history(
    limit: int = 100,
) -> List[Dict]:

    return signal_manager.get_history(limit)


def get_signal_statistics() -> Dict[str, Any]:

    return signal_manager.statistics()
  
