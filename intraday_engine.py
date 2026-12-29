"""
SWIFT TRADE | Intraday Signal Engine
NSE | Multi-Timeframe (1H + 15M + 5M)
Version: 2.0.0
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ENGINE_NAME = "SWIFT TRADE INTRADAY"
ENGINE_VERSION = "2.0.0"

TIMEFRAMES = {
    "trend": "1h",
    "setup": "15m",
    "entry": "5m",
}

# Indicator parameters
EMA_FAST = 9
EMA_MID = 20
EMA_SLOW = 50
RSI_PERIOD = 14
ATR_PERIOD = 14
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9

# Validation & filters
MIN_BARS = 60
RESISTANCE_LOOKBACK = 20
MIN_VOLUME_RATIO = 1.30
RSI_MIN = 50.0
RSI_MAX = 70.0
MIN_RISK_REWARD = 2.0
MAX_ENTRY_EXTENSION_PCT = 1.5
MAX_ENTRY_RISK_PCT = 1.5
MAX_SIGNALS = 3

REQUIRED_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]

# Sector mapping (NSE symbols)
SECTORS = {
    "Bank": ["KOTAKBANK", "ICICIBANK", "SBIN", "HDFCBANK", "AXISBANK"],
    "IT": ["TCS", "HCLTECH", "INFY", "WIPRO", "TECHM"],
    "Auto": ["M&M", "MARUTI", "BAJAJ-AUTO", "EICHERMOT"],
    "Pharma": ["DRREDDY", "DIVISLAB", "SUNPHARMA", "CIPLA"],
    "Energy": ["RELIANCE", "ONGC", "COALINDIA", "NTPC"],
    "FMCG": ["ITC", "HINDUNILVR", "NESTLEIND", "BRITANNIA"],
    "Metal": ["TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL"],
    "PSU": ["BEL", "IRFC", "RVNL", "BHEL"],
    "Defence": ["HAL", "BEL", "BHEL", "MAZDOCK"],
    "Others": ["ASIANPAINT", "TITAN", "TRENT", "ADANIENT", "LT"],
}


# ---------------------------------------------------------------------------
# Data Validation
# ---------------------------------------------------------------------------

def validate_frame(frame: Optional[pd.DataFrame], min_bars: int = MIN_BARS) -> bool:
    """
    Validate OHLCV DataFrame for indicator calculation.
    Returns True only if the frame is clean and usable.
    """
    if not isinstance(frame, pd.DataFrame) or len(frame) < min_bars:
        return False

    if not all(col in frame.columns for col in REQUIRED_COLUMNS):
        return False

    if not isinstance(frame.index, pd.DatetimeIndex):
        return False

    if frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
        return False

    try:
        data = frame[REQUIRED_COLUMNS].apply(pd.to_numeric, errors="coerce")

        if data.isna().any().any():
            return False

        values = data.to_numpy(dtype=float)
        if not np.isfinite(values).all():
            return False

        if not (data["Volume"] >= 0).all():
            return False

        if not (data["Low"] > 0).all():
            return False

        if not (data["High"] >= data["Low"]).all():
            return False

        if not (data["High"] >= data["Open"]).all():
            return False

        if not (data["High"] >= data["Close"]).all():
            return False

        if not (data["Low"] <= data["Open"]).all():
            return False

        if not (data["Low"] <= data["Close"]).all():
            return False

        return True

    except Exception:
        return False


# ---------------------------------------------------------------------------
# Indicator Calculation
# ---------------------------------------------------------------------------

def calculate_indicators(frame: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate all technical indicators required by the engine.
    Returns an empty DataFrame if validation fails.
    """
    if not validate_frame(frame):
        return pd.DataFrame()

    df = frame.copy()
    df[REQUIRED_COLUMNS] = df[REQUIRED_COLUMNS].apply(pd.to_numeric, errors="coerce")

    close = df["Close"]
    high = df["High"]
    low = df["Low"]

    # EMAs
    df["EMA9"] = close.ewm(span=EMA_FAST, adjust=False).mean()
    df["EMA20"] = close.ewm(span=EMA_MID, adjust=False).mean()
    df["EMA50"] = close.ewm(span=EMA_SLOW, adjust=False).mean()

    # RSI (Wilder-style)
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / RSI_PERIOD, adjust=False, min_periods=RSI_PERIOD).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / RSI_PERIOD, adjust=False, min_periods=RSI_PERIOD).mean()

    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    rsi = rsi.where(loss.ne(0), 100.0)
    rsi = rsi.where(gain.ne(0), 0.0)
    rsi = rsi.mask(gain.eq(0) & loss.eq(0), 50.0)
    df["RSI"] = rsi

    # MACD
    ema_fast = close.ewm(span=MACD_FAST, adjust=False).mean()
    ema_slow = close.ewm(span=MACD_SLOW, adjust=False).mean()
    df["MACD"] = ema_fast - ema_slow
    df["MACD_SIGNAL"] = df["MACD"].ewm(span=MACD_SIGNAL, adjust=False).mean()

    # ATR
    prev_close = close.shift(1)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    df["ATR"] = tr.ewm(alpha=1 / ATR_PERIOD, adjust=False, min_periods=ATR_PERIOD).mean()

    # Volume ratio
    df["VOLUME_AVG"] = df["Volume"].shift(1).rolling(20, min_periods=10).mean()
    df["VOLUME_RATIO"] = df["Volume"] / df["VOLUME_AVG"].replace(0, np.nan)

    return df


# ---------------------------------------------------------------------------
# Timeframe Analysis
# ---------------------------------------------------------------------------

def analyze_trend(hourly: pd.DataFrame) -> Dict[str, Any]:
    """
    1H trend filter.
    Requires price above EMA20 > EMA50 and rising EMA20.
    """
    df = calculate_indicators(hourly)

    if df.empty or pd.isna(df.iloc[-1]["EMA50"]):
        return {
            "valid": False,
            "bullish": False,
            "reason": "Insufficient 1H history",
        }

    current = df.iloc[-1]
    previous = df.iloc[-2]

    is_bullish = bool(
        current.Close > current.EMA20 > current.EMA50
        and current.EMA20 >= previous.EMA20
    )

    return {
        "valid": True,
        "bullish": is_bullish,
        "reason": "1H uptrend" if is_bullish else "1H trend not confirmed",
    }


def analyze_setup(fifteen_min: pd.DataFrame) -> Dict[str, Any]:
    """
    15M setup detection.
    Looks for breakout above recent resistance with supporting conditions.
    """
    df = calculate_indicators(fifteen_min)

    if df.empty or pd.isna(df.iloc[-1]["VOLUME_RATIO"]):
        return {
            "valid": False,
            "bullish": False,
            "score": 0,
            "reason": "Insufficient 15M history",
        }

    current = df.iloc[-1]
    previous = df.iloc[-2]
    prior = df.iloc[-(RESISTANCE_LOOKBACK + 1) : -1]

    if len(prior) < RESISTANCE_LOOKBACK:
        return {
            "valid": False,
            "bullish": False,
            "score": 0,
            "reason": "No resistance history",
        }

    resistance = float(prior["High"].max())

    conditions = {
        "ema_trend": bool(current.Close > current.EMA20 > current.EMA50),
        "momentum": bool(current.Close > previous.Close),
        "macd": bool(current.MACD > current.MACD_SIGNAL and current.MACD > previous.MACD),
        "rsi": bool(RSI_MIN <= current.RSI <= RSI_MAX),
        "volume": bool(current.VOLUME_RATIO >= MIN_VOLUME_RATIO),
    }

    score = sum(conditions.values())
    breakout = bool(current.Close > resistance)
    macd_cross = bool(
        current.MACD > current.MACD_SIGNAL and previous.MACD <= previous.MACD_SIGNAL
    )

    is_good = bool(breakout and score >= 4)

    return {
        "valid": True,
        "bullish": is_good,
        "score": int(score),
        "conditions": conditions,
        "breakout": breakout,
        "resistance": resistance,
        "macd_cross": macd_cross,
        "price": float(current.Close),
        "rsi": float(current.RSI),
        "volume_ratio": float(current.VOLUME_RATIO),
        "data_time": current.name.isoformat(),
        "reason": "15M breakout confirmed" if is_good else "15M breakout/setup not confirmed",
    }


def analyze_entry(five_min: pd.DataFrame, resistance: float) -> Dict[str, Any]:
    """
    5M entry confirmation.
    Requires price holding above breakout level with short-term strength.
    """
    df = calculate_indicators(five_min)

    if df.empty or pd.isna(df.iloc[-1]["ATR"]):
        return {
            "valid": False,
            "confirmed": False,
            "reason": "Insufficient 5M history",
        }

    current = df.iloc[-1]
    previous = df.iloc[-2]

    checks = {
        "above_ema9": bool(current.Close > current.EMA9),
        "higher_close": bool(current.Close > previous.Close),
        "holds_breakout": bool(current.Close >= resistance * 0.999),
    }

    return {
        "valid": True,
        "confirmed": bool(
    checks["holds_breakout"]
    and (
        checks["above_ema9"]
        or checks["higher_close"]
    )
),
        "conditions": checks,
        "price": float(current.Close),
        "atr": float(current.ATR),
        "data_time": current.name.isoformat(),
    }


# ---------------------------------------------------------------------------
# Signal Builder
# ---------------------------------------------------------------------------

def _safe_round(value: Any, digits: int = 2) -> Optional[float]:
    """Round finite numeric values; return None otherwise."""
    try:
        num = float(value)
        return round(num, digits) if np.isfinite(num) else None
    except (TypeError, ValueError):
        return None


def build_signal(
    symbol: str,
    sector: str,
    hourly: pd.DataFrame,
    fifteen_min: pd.DataFrame,
    five_min: pd.DataFrame,
) -> Dict[str, Any]:
    """
    Combine 1H trend + 15M setup + 5M entry into a final signal.
    """
    trend = analyze_trend(hourly)
    setup = analyze_setup(fifteen_min)

    if setup["valid"]:
        entry = analyze_entry(five_min, setup["resistance"])
    else:
        entry = {"valid": False, "confirmed": False}

    status = "WAIT"
    note = "Waiting for a valid setup"

    price = np.nan
    if isinstance(five_min, pd.DataFrame) and not five_min.empty:
        price = float(five_min["Close"].iloc[-1])

    entry_price = stop_loss = target = risk_pct = risk_reward = np.nan

    # Decision tree
    if not trend["valid"] or not setup["valid"] or not entry["valid"]:
        note = "Required timeframe data/indicators unavailable"

    elif not trend["bullish"]:
        status = "AVOID"
        note = trend["reason"]

    elif not setup["bullish"]:
        status = "WAIT"
        note = setup["reason"]

    elif not entry["confirmed"]:
        status = "TRIGGER"
        note = "15M breakout found; waiting for 5M confirmation"

    else:
        entry_price = entry["price"]
        atr = entry["atr"]

        stop_loss = min(
            entry_price - 1.5 * atr,
            setup["resistance"] - 0.1 * atr,
        )

        risk = entry_price - stop_loss
        risk_pct = (risk / entry_price * 100) if entry_price > 0 else np.nan
        extension = (entry_price - setup["resistance"]) / setup["resistance"] * 100

        if risk <= 0 or risk_pct > MAX_ENTRY_RISK_PCT:
            status = "LATE"
            note = "Risk exceeds the configured entry limit"
        elif extension > MAX_ENTRY_EXTENSION_PCT:
            status = "LATE"
            note = "Price is extended above breakout"
        else:
            target = entry_price + MIN_RISK_REWARD * risk
            risk_reward = (target - entry_price) / risk
            status = "BUY"
            note = "1H trend + 15M breakout + 5M confirmation"

    return {
        "Stock": symbol,
        "Sector": sector,
        "Status": status,
        "Score": int(setup.get("score", 0)),
        "LTP": _safe_round(price),
        "Entry": _safe_round(entry_price),
        "Stop Loss": _safe_round(stop_loss),
        "Target": _safe_round(target),
        "Risk %": _safe_round(risk_pct),
        "Risk:Reward": _safe_round(risk_reward),
        "Volume x": _safe_round(setup.get("volume_ratio", np.nan)),
        "RSI 15M": _safe_round(setup.get("rsi", np.nan), digits=1),
        "Breakout Time": setup.get("data_time"),
        "Note": note,
        "_score": int(setup.get("score", 0)),
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def engine_status() -> Dict[str, str]:
    """Return engine metadata."""
    return {
        "name": ENGINE_NAME,
        "version": ENGINE_VERSION,
        "trend_timeframe": "1h",
        "setup_timeframe": "15m",
        "entry_timeframe": "5m",
        "status": "CORE READY",
    }


def run_scan(active_sectors, force: bool = False):
    """
    Backward-compatible entry point.
    Data connector is loaded lazily to keep this module pure.
    """
    from intraday_data import run_scan as _run_scan
    return _run_scan(active_sectors, force=force)
