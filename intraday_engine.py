
"""
SWIFT TRADE | PROFESSIONAL INTRADAY ENGINE
NSE EQUITY | MULTI-TIMEFRAME SIGNAL SYSTEM

1H  : Trend Direction
15M : Momentum and Setup
5M  : Entry Confirmation

Educational decision-support engine.
No broker orders are placed by this module.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Any

import pandas as pd
import numpy as np


# ============================================================
# 01. ENGINE CONFIGURATION
# ============================================================

ENGINE_NAME = "SWIFT TRADE INTRADAY"
ENGINE_VERSION = "1.0.0"

IST = "Asia/Kolkata"

TIMEFRAMES = {
    "trend": "1h",
    "setup": "15m",
    "entry": "5m",
}

EMA_FAST = 20
EMA_SLOW = 50
RSI_PERIOD = 14
ATR_PERIOD = 14
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9

MIN_BARS = 60
MAX_SIGNALS = 3

MIN_VOLUME_RATIO = 1.30
RSI_MIN = 50
RSI_MAX = 70

MIN_RISK_REWARD = 2.0
MAX_ENTRY_EXTENSION = 1.5

REQUIRED_COLUMNS = [
    "Open", "High", "Low", "Close", "Volume"
]

SECTORS = {
    "Bank": ["KOTAKBANK", "ICICIBANK", "SBIN", "HDFCBANK", "AXISBANK"],
    "IT": ["TCS", "HCLTECH", "INFY", "WIPRO", "TECHM"],
    "Auto": ["M&M", "MARUTI", "BAJAJ-AUTO", "EICHERMOT"],
    "Pharma": ["DRREDDY", "DIVISLAB", "SUNPHARMA", "CIPLA"],
    "Energy": ["RELIANCE", "ONGC", "COALINDIA", "NTPC"],
    "FMCG": ["ITC", "HINDUNILVR", "NESTLEIND", "BRITANNIA"],
    "Metal": ["TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL"],
    "PSU": ["BEL", "HAL", "IRFC", "RVNL"],
    "Defence": ["HAL", "BEL", "BHEL", "MAZDOCK"],
    "Others": ["ASIANPAINT", "TITAN", "TRENT", "ADANIENT", "LT"]
}


# ============================================================
# 02. RESULT MODEL
# ============================================================

@dataclass
class IntradaySignal:

    symbol: str
    status: str
    score: int
    strength: str

    entry: Optional[float] = None
    stop_loss: Optional[float] = None
    target_1: Optional[float] = None
    target_2: Optional[float] = None

    risk_reward: Optional[float] = None
    rsi: Optional[float] = None
    volume_ratio: Optional[float] = None

    data_time: Optional[str] = None
    reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ============================================================
# 03. DATA VALIDATION
# ============================================================

def validate_frame(
    frame: Optional[pd.DataFrame],
    min_bars: int = MIN_BARS,
) -> bool:

    if frame is None:
        return False

    if not isinstance(frame, pd.DataFrame):
        return False

    if frame.empty or len(frame) < min_bars:
        return False

    if not all(
        column in frame.columns
        for column in REQUIRED_COLUMNS
    ):
        return False

    if not frame.index.is_monotonic_increasing:
        return False

    if frame.index.has_duplicates:
        return False

    values = frame[REQUIRED_COLUMNS].to_numpy(
        dtype=float
    )

    if not np.isfinite(values).all():
        return False

    if (frame["Volume"] < 0).any():
        return False

    if (frame["High"] < frame["Low"]).any():
        return False

    return True


# ============================================================
# 04. INDICATOR ENGINE
# ============================================================

def calculate_indicators(
    frame: pd.DataFrame,
) -> pd.DataFrame:

    if not validate_frame(frame):
        return pd.DataFrame()

    df = frame.copy()

    close = df["Close"]
    high = df["High"]
    low = df["Low"]

    df["EMA20"] = close.ewm(
        span=EMA_FAST,
        adjust=False,
    ).mean()

    df["EMA50"] = close.ewm(
        span=EMA_SLOW,
        adjust=False,
    ).mean()

    delta = close.diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1 / RSI_PERIOD,
        adjust=False,
        min_periods=RSI_PERIOD,
    ).mean()

    avg_loss = loss.ewm(
        alpha=1 / RSI_PERIOD,
        adjust=False,
        min_periods=RSI_PERIOD,
    ).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)

    df["RSI"] = 100 - (100 / (1 + rs))

    ema_fast = close.ewm(
        span=MACD_FAST,
        adjust=False,
    ).mean()

    ema_slow = close.ewm(
        span=MACD_SLOW,
        adjust=False,
    ).mean()

    df["MACD"] = ema_fast - ema_slow

    df["MACD_SIGNAL"] = df["MACD"].ewm(
        span=MACD_SIGNAL,
        adjust=False,
    ).mean()

    previous_close = close.shift(1)

    true_range = pd.concat(
        [
            high - low,
            (high - previous_close).abs(),
            (low - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)

    df["ATR"] = true_range.ewm(
        alpha=1 / ATR_PERIOD,
        adjust=False,
        min_periods=ATR_PERIOD,
    ).mean()

    df["VOLUME_AVG"] = df["Volume"].shift(1).rolling(
        20,
        min_periods=10,
    ).mean()

    df["VOLUME_RATIO"] = (
        df["Volume"] / df["VOLUME_AVG"].replace(0, np.nan)
    )

    return df


# ============================================================
# 05. TREND ANALYSIS
# ============================================================

def analyze_trend(
    hourly: pd.DataFrame,
) -> Dict[str, Any]:

    df = calculate_indicators(hourly)

    if df.empty:
        return {
            "valid": False,
            "bullish": False,
            "reason": "Invalid hourly data",
        }

    candle = df.iloc[-1]
    previous = df.iloc[-2]

    bullish = bool(
        candle["Close"] > candle["EMA20"]
        and candle["EMA20"] > candle["EMA50"]
        and candle["EMA20"] >= previous["EMA20"]
    )

    return {
        "valid": True,
        "bullish": bullish,
        "price": float(candle["Close"]),
        "reason": (
            "Hourly bullish trend"
            if bullish
            else "Hourly trend not confirmed"
        ),
    }

# ============================================================
# 06. 15M SETUP ANALYSIS
# ============================================================

def analyze_setup(
    fifteen_min: pd.DataFrame,
) -> Dict[str, Any]:

    df = calculate_indicators(fifteen_min)

    if df.empty:
        return {
            "valid": False,
            "bullish": False,
            "score": 0,
            "reason": "Invalid 15M data",
        }

    candle = df.iloc[-1]
    previous = df.iloc[-2]

    conditions = {
        "trend": (
            candle["Close"] > candle["EMA20"]
            and candle["EMA20"] > candle["EMA50"]
        ),
        "momentum": candle["Close"] > previous["Close"],
        "macd": candle["MACD"] > candle["MACD_SIGNAL"],
        "rsi": RSI_MIN <= candle["RSI"] <= RSI_MAX,
        "volume": candle["VOLUME_RATIO"] >= MIN_VOLUME_RATIO,
    }

    score = sum(conditions.values())
    bullish = score >= 4

    return {
        "valid": True,
        "bullish": bullish,
        "score": int(score),
        "conditions": conditions,
        "price": float(candle["Close"]),
        "rsi": float(candle["RSI"]),
        "volume_ratio": float(candle["VOLUME_RATIO"]),
        "reason": (
            "15M bullish setup confirmed"
            if bullish
            else "15M setup not confirmed"
        ),
}
    

# ============================================================
# 06. ENGINE STATUS
# ============================================================

def engine_status() -> Dict[str, str]:

    return {
        "name": ENGINE_NAME,
        "version": ENGINE_VERSION,
        "trend_timeframe": TIMEFRAMES["trend"],
        "setup_timeframe": TIMEFRAMES["setup"],
        "entry_timeframe": TIMEFRAMES["entry"],
        "status": "CORE READY - DATA CONNECTOR PENDING",
}
      
