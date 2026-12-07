
# ======================================================================
# common_engine.py
# Swift Trade | Shared Technical Analysis Engine
# Version: 1.0
#
# Shared functions for:
#   1. Delivery Swing Scanner
#   2. Future Intraday Scanner
#   3. Future Commodity Scanner
#
# This file does NOT generate BUY / SELL signals.
# Scanner-specific strategies remain separate.
# ======================================================================

from __future__ import annotations

import math

import numpy as np
import pandas as pd


# ======================================================================
# SHARED DEFAULT SETTINGS
# ======================================================================

RSI_PERIOD = 14
ATR_PERIOD = 14
EMA_FAST = 9
EMA_MID = 20
EMA_SLOW = 50
VOLUME_LOOKBACK = 20
BREAKOUT_LOOKBACK = 20
TICK_SIZE = 0.05


# ======================================================================
# 1. OHLCV DATA VALIDATION
# ======================================================================

def validate_ohlcv(
    df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Validate OHLCV structure without imposing
    a fixed minimum candle count.
    """

    if not isinstance(df, pd.DataFrame):
        raise ValueError("Expected a pandas DataFrame.")

    if df.empty:
        raise ValueError("Market data is empty.")

    required = [
        "Open", "High", "Low", "Close", "Volume"
    ]

    missing = [
        col for col in required
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Missing OHLCV columns: {missing}"
        )

    data = df.copy()

    for col in required:
        data[col] = pd.to_numeric(
            data[col],
            errors="coerce",
        )

    data = data.dropna(
        subset=required
    )

    data = data.sort_index()

    data = data.loc[
        ~data.index.duplicated(keep="last")
    ]

    if data.empty:
        raise ValueError("No valid OHLCV candles.")

    prices = data[
        ["Open", "High", "Low", "Close"]
    ]

    if (prices <= 0).any().any():
        raise ValueError("Non-positive price detected.")

    if (data["Volume"] < 0).any():
        raise ValueError("Negative volume detected.")

    invalid = (
        (data["High"] < data["Low"])
        | (data["High"] < data["Open"])
        | (data["High"] < data["Close"])
        | (data["Low"] > data["Open"])
        | (data["Low"] > data["Close"])
    )

    if invalid.any():
        raise ValueError("Invalid OHLC candle structure.")

    return data


# ======================================================================
# 2. EMA CALCULATION
# ======================================================================

def ema(
    series: pd.Series,
    period: int,
) -> pd.Series:

    if period <= 0:
        raise ValueError("EMA period must be positive.")

    return series.ewm(
        span=period,
        adjust=False,
        min_periods=period,
    ).mean()


# ======================================================================
# 3. RSI CALCULATION
# ======================================================================

def rsi(
    series: pd.Series,
    period: int = RSI_PERIOD,
) -> pd.Series:

    if period <= 0:
        raise ValueError("RSI period must be positive.")

    delta = series.diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period,
    ).mean()

    avg_loss = loss.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period,
    ).mean()

    rs = avg_gain / avg_loss.replace(
        0, np.nan
    )

    output = 100 - (100 / (1 + rs))

    output = output.mask(
        (avg_loss == 0) & (avg_gain > 0),
        100,
    )

    output = output.mask(
        (avg_gain == 0) & (avg_loss > 0),
        0,
    )

    return output.mask(
        (avg_gain == 0) & (avg_loss == 0),
        50,
    )


# ======================================================================
# 4. ATR CALCULATION
# ======================================================================

def atr(
    frame: pd.DataFrame,
    period: int = ATR_PERIOD,
) -> pd.Series:

    if period <= 0:
        raise ValueError("ATR period must be positive.")

    required = ["High", "Low", "Close"]

    if not all(
        col in frame.columns
        for col in required
    ):
        raise ValueError("Missing ATR input columns.")

    previous_close = frame["Close"].shift(1)

    true_range = pd.concat(
        [
            frame["High"] - frame["Low"],
            (frame["High"] - previous_close).abs(),
            (frame["Low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)

    return true_range.ewm(
        alpha=1 / period,
        adjust=False,
        min_periods=period,
    ).mean()


# ======================================================================
# 5. COMPLETED WEEKLY CANDLES
# ======================================================================

def completed_weekly(
    daily: pd.DataFrame,
) -> pd.DataFrame:
    """
    Build Friday-ending weekly OHLCV candles.
    Exclude the still-forming weekly candle.
    """

    required = [
        "Open", "High", "Low", "Close", "Volume"
    ]

    if not all(
        col in daily.columns
        for col in required
    ):
        raise ValueError("Missing weekly OHLCV columns.")

    if daily.empty:
        return daily.copy()

    weekly = daily.resample("W-FRI").agg({
        "Open": "first",
        "High": "max",
        "Low": "min",
        "Close": "last",
        "Volume": "sum",
    }).dropna(
        subset=["Open", "High", "Low", "Close"]
    )

    if weekly.empty:
        return weekly

    last_daily_date = pd.Timestamp(
        daily.index[-1]
    ).normalize()

    last_week_end = pd.Timestamp(
        weekly.index[-1]
    ).normalize()

    if last_week_end > last_daily_date:
        weekly = weekly.iloc[:-1]

    return weekly


# ======================================================================
# 6. VOLUME RATIO
# ======================================================================

def volume_ratio(
    volume: pd.Series,
    period: int = VOLUME_LOOKBACK,
    baseline: str = "median",
) -> pd.Series:
    """
    Compare current candle volume against
    previous completed candles.

    Current candle is excluded from baseline.
    """

    if period <= 0:
        raise ValueError(
            "Volume period must be positive."
        )

    previous = volume.shift(1)

    rolling = previous.rolling(
        window=period,
        min_periods=period,
    )

    if baseline == "median":
        average = rolling.median()

    elif baseline == "mean":
        average = rolling.mean()

    else:
        raise ValueError(
            "Baseline must be median or mean."
        )

    return volume / average.where(
        average > 0
    )


# ======================================================================
# 7. BREAKOUT LEVELS
# ======================================================================

def breakout_levels(
    frame: pd.DataFrame,
    lookback: int = BREAKOUT_LOOKBACK,
) -> pd.DataFrame:
    """
    Calculate resistance and support using
    previous candles only.
    """

    if lookback <= 0:
        raise ValueError(
            "Breakout lookback must be positive."
        )

    data = frame.copy()

    data["Resistance"] = (
        data["High"]
        .shift(1)
        .rolling(
            window=lookback,
            min_periods=lookback,
        )
        .max()
    )

    data["Support"] = (
        data["Low"]
        .shift(1)
        .rolling(
            window=lookback,
            min_periods=lookback,
        )
        .min()
    )

    return data


# ======================================================================
# 8. PRICE TICK ROUNDING
# ======================================================================

def round_tick(
    value: float,
    tick_size: float = TICK_SIZE,
) -> float:

    if tick_size <= 0:
        raise ValueError(
            "Tick size must be positive."
        )

    if not math.isfinite(float(value)):
        return float("nan")

    return round(
        round(value / tick_size) * tick_size,
        2,
    )


# ======================================================================
# END OF SHARED ENGINE
# ======================================================================
