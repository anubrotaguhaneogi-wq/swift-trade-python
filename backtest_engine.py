
"""
SWIFT TRADE | PROFESSIONAL BACKTEST ENGINE
Version: 1.0.0

Features:
- Historical strategy testing
- Next-candle execution simulation
- BUY and SELL trades
- Stop Loss and Target monitoring
- Brokerage and slippage
- Win rate and profit/loss
- Maximum drawdown
- Trade history and performance report

Important:
Signals must be generated without future data.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Dict, Optional, Any

import numpy as np
import pandas as pd


# ============================================================
# 01. CONFIGURATION
# ============================================================

ENGINE_NAME = "SWIFT TRADE BACKTEST ENGINE"
ENGINE_VERSION = "1.0.0"

DEFAULT_CAPITAL = 100000.0
DEFAULT_RISK_PERCENT = 0.5

DEFAULT_BROKERAGE = 20.0
DEFAULT_SLIPPAGE_PERCENT = 0.05

DEFAULT_REWARD_RATIO = 2.0
MAX_OPEN_TRADES = 1

REQUIRED_COLUMNS = [
    "Open", "High", "Low", "Close", "Volume"
]


# ============================================================
# 02. RESULT MODEL
# ============================================================

@dataclass
class BacktestResult:

    success: bool
    message: str

    initial_capital: float = 0.0
    final_capital: float = 0.0

    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0

    win_rate: float = 0.0
    net_profit: float = 0.0
    return_percent: float = 0.0

    maximum_drawdown: float = 0.0
    profit_factor: float = 0.0

    trades: Optional[pd.DataFrame] = None

    def to_dict(self) -> Dict[str, Any]:

        data = asdict(self)

        if isinstance(self.trades, pd.DataFrame):
            data["trades"] = self.trades.to_dict(
                orient="records"
            )

        return data


# ============================================================
# 03. INPUT VALIDATION
# ============================================================

def validate_backtest_data(
    frame: Optional[pd.DataFrame],
) -> tuple[bool, str]:

    if frame is None:
        return False, "Market data missing"

    if not isinstance(frame, pd.DataFrame):
        return False, "Invalid data format"

    if len(frame) < 3:
        return False, "Insufficient historical candles"

    if not all(
        column in frame.columns
        for column in REQUIRED_COLUMNS
    ):
        return False, "Required OHLCV columns missing"

    if not frame.index.is_monotonic_increasing:
        return False, "Data must be chronological"

    if frame.index.has_duplicates:
        return False, "Duplicate timestamps detected"

    values = frame[REQUIRED_COLUMNS].to_numpy(
        dtype=float
    )

    if not np.isfinite(values).all():
        return False, "Invalid numeric market data"

    if (frame["Volume"] < 0).any():
        return False, "Negative volume detected"

    if (frame["High"] < frame["Low"]).any():
        return False, "Invalid candle range"

    if (frame["High"] < frame["Open"]).any():
        return False, "Invalid candle high"

    if (frame["High"] < frame["Close"]).any():
        return False, "Invalid candle high"

    if (frame["Low"] > frame["Open"]).any():
        return False, "Invalid candle low"

    if (frame["Low"] > frame["Close"]).any():
        return False, "Invalid candle low"

    return True, "Data validated"


# ============================================================
# 04. EXECUTION PRICE
# ============================================================

def apply_slippage(
    price: float,
    direction: str,
    action: str,
    slippage_percent: float,
) -> float:

    slip = slippage_percent / 100

    if direction == "BUY":

        return (
            price * (1 + slip)
            if action == "ENTRY"
            else price * (1 - slip)
        )

    return (
        price * (1 - slip)
        if action == "ENTRY"
        else price * (1 + slip)
    )


# ============================================================
# 05. TRADE SIMULATION
# ============================================================

def simulate_trade(
    frame: pd.DataFrame,
    signal_index: int,
    direction: str,
    stop_loss: float,
    target: float,
    quantity: int,
    slippage_percent: float,
    brokerage: float,
) -> Optional[Dict[str, Any]]:

    if signal_index + 1 >= len(frame):
        return None

    direction = direction.upper()

    if direction not in {"BUY", "SELL"}:
        return None

    # Signal is generated at candle close.
    # Entry happens at the next candle open.

    entry_raw = float(
        frame.iloc[signal_index + 1]["Open"]
    )

    entry = apply_slippage(
        entry_raw,
        direction,
        "ENTRY",
        slippage_percent,
    )

    if direction == "BUY":
        if not stop_loss < entry < target:
            return None
    else:
        if not target < entry < stop_loss:
            return None

    exit_price = None
    exit_time = None
    exit_reason = None

    for index in range(
        signal_index + 1,
        len(frame),
    ):

        candle = frame.iloc[index]

        high = float(candle["High"])
        low = float(candle["Low"])

        if direction == "BUY":

            stop_hit = low <= stop_loss
            target_hit = high >= target

        else:

            stop_hit = high >= stop_loss
            target_hit = low <= target

        # Conservative rule:
        # If SL and Target are both touched in one candle,
        # assume Stop Loss occurred first.

        if stop_hit:

            exit_price = stop_loss
            exit_time = frame.index[index]
            exit_reason = "STOP_LOSS"
            break

        if target_hit:

            exit_price = target
            exit_time = frame.index[index]
            exit_reason = "TARGET"
            break

    if exit_price is None:

        final_candle = frame.iloc[-1]

        exit_price = float(
            final_candle["Close"]
        )

        exit_time = frame.index[-1]
        exit_reason = "END_OF_DATA"

    exit_price = apply_slippage(
        exit_price,
        direction,
        "EXIT",
        slippage_percent,
    )

    if direction == "BUY":

        gross_pnl = (
            exit_price - entry
        ) * quantity

    else:

        gross_pnl = (
            entry - exit_price
        ) * quantity

    total_cost = brokerage * 2

    net_pnl = gross_pnl - total_cost

    return {
        "direction": direction,
        "entry_time": frame.index[
            signal_index + 1
        ],
        "exit_time": exit_time,
        "entry": round(entry, 4),
        "exit": round(exit_price, 4),
        "stop_loss": stop_loss,
        "target": target,
        "quantity": quantity,
        "gross_pnl": round(gross_pnl, 2),
        "cost": round(total_cost, 2),
        "net_pnl": round(net_pnl, 2),
        "exit_reason": exit_reason,
    }


# ============================================================
# 06. PERFORMANCE ANALYSIS
# ============================================================

def calculate_performance(
    trades: pd.DataFrame,
    initial_capital: float,
) -> Dict[str, float]:

    if trades.empty:

        return {
            "final_capital": initial_capital,
            "net_profit": 0.0,
            "win_rate": 0.0,
            "maximum_drawdown": 0.0,
            "profit_factor": 0.0,
        }

    pnl = trades["net_pnl"]

    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]

    final_capital = (
        initial_capital + pnl.sum()
    )

    equity = (
        initial_capital + pnl.cumsum()
    )

    peak = equity.cummax()

    drawdown = (
        (peak - equity) / peak
    ) * 100

    gross_profit = wins.sum()
    gross_loss = abs(losses.sum())

    profit_factor = (
        gross_profit / gross_loss
        if gross_loss > 0
        else float("inf") if gross_profit > 0
        else 0.0
    )

    return {
        "final_capital": round(
            float(final_capital), 2
        ),
        "net_profit": round(
            float(pnl.sum()), 2
        ),
        "win_rate": round(
            len(wins) / len(trades) * 100, 2
        ),
        "maximum_drawdown": round(
            float(drawdown.max()), 2
        ),
        "profit_factor": round(
            float(profit_factor), 2
        ),
    }


# ============================================================
# 07. MAIN BACKTEST ENGINE
# ============================================================

def run_backtest(
    frame: pd.DataFrame,
    initial_capital: float = DEFAULT_CAPITAL,
    risk_percent: float = DEFAULT_RISK_PERCENT,
    brokerage: float = DEFAULT_BROKERAGE,
    slippage_percent: float = DEFAULT_SLIPPAGE_PERCENT,
) -> BacktestResult:

    valid, message = validate_backtest_data(frame)

    if not valid:

        return BacktestResult(
            success=False,
            message=message,
        )

    if initial_capital <= 0 or not (
        0 < risk_percent <= 1
    ):
        return BacktestResult(
            success=False,
            message="Invalid capital or risk settings",
        )

    if brokerage < 0 or slippage_percent < 0:
        return BacktestResult(
            success=False,
            message="Invalid transaction cost settings",
        )

    if "Signal" not in frame.columns:
        return BacktestResult(
            success=False,
            message="Signal column required",
        )

    if not {"StopLoss", "Target"}.issubset(frame.columns):
        return BacktestResult(
            success=False,
            message="StopLoss and Target columns required",
        )

    trades = []

    capital = float(initial_capital)

    for index in range(len(frame) - 1):

        signal = frame.iloc[index]["Signal"]

        if pd.isna(signal):
            continue

        direction = str(signal).upper()

        if direction not in {"BUY", "SELL"}:
            continue

        stop_loss = float(
            frame.iloc[index]["StopLoss"]
        )

        target = float(
            frame.iloc[index]["Target"]
        )

        entry_reference = float(
            frame.iloc[index + 1]["Open"]
        )

        if not np.isfinite(
            [stop_loss, target, entry_reference]
        ).all():
            continue

        risk_per_share = abs(
            entry_reference - stop_loss
        )

        if risk_per_share <= 0:
            continue

        allowed_risk = (
            capital * risk_percent / 100
        )

        quantity = int(
            allowed_risk // risk_per_share
        )

        quantity_by_capital = int(
            capital // entry_reference
        )

        quantity = min(
            quantity,
            quantity_by_capital,
        )

        if quantity < 1:
            continue

        trade = simulate_trade(
            frame=frame,
            signal_index=index,
            direction=direction,
            stop_loss=stop_loss,
            target=target,
            quantity=quantity,
            slippage_percent=slippage_percent,
            brokerage=brokerage,
        )

        if trade is None:
            continue

        capital += trade["net_pnl"]

        trades.append(trade)

    trade_frame = pd.DataFrame(trades)

    stats = calculate_performance(
        trade_frame,
        initial_capital,
    )

    total = len(trade_frame)

    wins = (
        int((trade_frame["net_pnl"] > 0).sum())
        if total else 0
    )

    losses = (
        int((trade_frame["net_pnl"] < 0).sum())
        if total else 0
    )

    return BacktestResult(
        success=True,
        message="Backtest completed",
        initial_capital=initial_capital,
        final_capital=stats["final_capital"],
        total_trades=total,
        winning_trades=wins,
        losing_trades=losses,
        win_rate=stats["win_rate"],
        net_profit=stats["net_profit"],
        return_percent=round(
            stats["net_profit"]
            / initial_capital * 100,
            2,
        ),
        maximum_drawdown=stats["maximum_drawdown"],
        profit_factor=stats["profit_factor"],
        trades=trade_frame,
    )


# ============================================================
# 08. EXPORT TRADE HISTORY
# ============================================================

def export_backtest(
    result: BacktestResult,
    file_path: str,
) -> Dict[str, Any]:

    if not result.success or result.trades is None:
        return {
            "success": False,
            "message": "No valid backtest results",
        }

    result.trades.to_csv(
        file_path,
        index=False,
    )

    return {
        "success": True,
        "file": file_path,
        "trade_count": len(result.trades),
    }


# ============================================================
# 09. ENGINE STATUS
# ============================================================

def backtest_engine_status() -> Dict[str, Any]:

    return {
        "name": ENGINE_NAME,
        "version": ENGINE_VERSION,
        "execution": "NEXT CANDLE OPEN",
        "supports": ["BUY", "SELL"],
        "status": "READY",
      }
  
