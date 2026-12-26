
"""
Swift Trade - Delivery Engine
Version: 1.0

Purpose:
- NSE delivery stock analysis
- Fresh EMA 50 bullish crossover
- EMA 20 trend confirmation
- RSI and volume filters
- Breakout confirmation
- ATR-based stop loss and targets

Input:
Daily OHLCV DataFrame

IMPORTANT:
Pass completed daily candles only.
This engine does not fetch market data.
"""

from typing import Any

import pandas as pd
import numpy as np

import market_data as market_data_engine
from intraday_engine import SECTORS


# =====================================================
# CONFIGURATION
# =====================================================

EMA_FAST = 20
EMA_SLOW = 50

RSI_PERIOD = 14
ATR_PERIOD = 14

VOLUME_LOOKBACK = 20
BREAKOUT_LOOKBACK = 20

RSI_MIN = 50
RSI_MAX = 72

MIN_VOLUME_RATIO = 1.20

STOP_ATR_MULTIPLIER = 2.0
TARGET_ATR_MULTIPLIER = 3.0

MIN_REQUIRED_CANDLES = 80


# =====================================================
# DATA VALIDATION
# =====================================================

def validate_data(df: pd.DataFrame) -> pd.DataFrame:

    if not isinstance(df, pd.DataFrame):
        raise TypeError("Input must be a pandas DataFrame")

    if df.empty:
        raise ValueError("Market data is empty")

    data = df.copy()

    data.columns = [
        str(column).strip().lower()
        for column in data.columns
    ]

    required = ["open", "high", "low", "close", "volume"]

    missing = [
        column for column in required
        if column not in data.columns
    ]

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}"
        )

    for column in required:
        data[column] = pd.to_numeric(
            data[column],
            errors="coerce"
        )

    data = data.dropna(subset=required)

    data = data[
            (data["open"] > 0)
            & (data["high"] > 0)
            & (data["low"] > 0)
            & (data["close"] > 0)
            & (data["volume"] >= 0)
            & (data["high"] >= data["low"])
            & (data["high"] >= data["open"])
            & (data["high"] >= data["close"])
            & (data["low"] <= data["open"])
            & (data["low"] <= data["close"])
        ]
    if not isinstance(data.index, pd.DatetimeIndex):
        raise TypeError(
            "Market data index must be a DatetimeIndex."
        )

    data = data[~data.index.isna()]

    data = data[
        ~data.index.duplicated(keep="last")
    ]
    data = data.sort_index()

    if len(data) < MIN_REQUIRED_CANDLES:
        raise ValueError(
            f"Need at least {MIN_REQUIRED_CANDLES} candles"
        )

    return data


# =====================================================
# INDICATORS
# =====================================================

def calculate_indicators(
    df: pd.DataFrame
) -> pd.DataFrame:

    data = df.copy()

    data["ema20"] = data["close"].ewm(
        span=EMA_FAST,
        adjust=False
    ).mean()

    data["ema50"] = data["close"].ewm(
        span=EMA_SLOW,
        adjust=False
    ).mean()

    # RSI
    delta = data["close"].diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1 / RSI_PERIOD,
        adjust=False,
        min_periods=RSI_PERIOD
    ).mean()

    avg_loss = loss.ewm(
        alpha=1 / RSI_PERIOD,
        adjust=False,
        min_periods=RSI_PERIOD
    ).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)

    data["rsi"] = 100 - (100 / (1 + rs))

    data["rsi"] = data["rsi"].where(
        avg_loss != 0,
        100
    )
    data["rsi"] = data["rsi"].mask(
        (avg_gain == 0) & (avg_loss == 0), 50
    )
    # ATR
    previous_close = data["close"].shift(1)

    true_range = pd.concat(
        [
            data["high"] - data["low"],
            (data["high"] - previous_close).abs(),
            (data["low"] - previous_close).abs(),
        ],
        axis=1
    ).max(axis=1)

    data["atr"] = true_range.ewm(
        alpha=1 / ATR_PERIOD,
        adjust=False,
        min_periods=ATR_PERIOD
    ).mean()

    # Volume ratio
    data["average_volume"] = (
        data["volume"]
        .shift(1)
        .rolling(VOLUME_LOOKBACK)
        .mean()
    )

    data["volume_ratio"] = (
        data["volume"]
        / data["average_volume"].replace(0, np.nan)
    )

    # Previous resistance excludes current candle
    data["previous_resistance"] = (
        data["high"]
        .shift(1)
        .rolling(BREAKOUT_LOOKBACK)
        .max()
    )

    return data

# =====================================================
# WEEKLY TREND CONFIRMATION
# =====================================================


def calculate_weekly_confirmation(
    df: pd.DataFrame,
) -> bool:
    """Confirm weekly close above EMA20 using completed weekly candles."""

    if df is None or df.empty:
        return False

    weekly = df[
        ["open", "high", "low", "close", "volume"]
    ].resample("W-FRI").agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum",
    }).dropna(subset=["close"])

    if weekly.empty:
        return False

    latest_date = pd.Timestamp(df.index[-1])
    now = pd.Timestamp.now(tz=latest_date.tz) if latest_date.tz is not None else pd.Timestamp.now()

    latest_week_end = pd.Timestamp(weekly.index[-1]).normalize()
    latest_daily_date = latest_date.normalize()

    current_week_completed = (
        now.date() > latest_week_end.date()
        or (
            now.date() == latest_week_end.date()
            and now.time() >= pd.Timestamp("15:35").time()
        )
    )

    if latest_week_end > latest_daily_date and not current_week_completed:
        weekly = weekly.iloc[:-1]

    if len(weekly) < 20:
        return False

    weekly_ema20 = weekly["close"].ewm(
        span=20,
        adjust=False,
        min_periods=20,
    ).mean().iloc[-1]

    latest_close = float(weekly["close"].iloc[-1])

    return bool(
        pd.notna(weekly_ema20)
        and latest_close > float(weekly_ema20)
    )
    
        adjust=False,
        min_periods=20,
    ).mean().iloc[-1]

    latest_close = float(df["close"].iloc[-1])

    return bool(
        pd.notna(weekly_ema20)
        and latest_close > float(weekly_ema20)
    )
# =====================================================
# DELIVERY ANALYSIS
# =====================================================

def analyze_delivery(
    symbol: str,
    df: pd.DataFrame
) -> dict[str, Any]:

    symbol = str(symbol).strip().upper()

    if not symbol:
        raise ValueError("Symbol cannot be empty")

    data = validate_data(df)
    data = calculate_indicators(data)

    latest = data.iloc[-1]
    previous = data.iloc[-2]

    required_values = [
        latest["close"],
        latest["ema20"],
        latest["ema50"],
        latest["rsi"],
        latest["atr"],
        latest["volume_ratio"],
        latest["previous_resistance"],
        previous["ema50"],
    ]

    if any(pd.isna(value) for value in required_values):
        raise ValueError(
            "Insufficient valid indicator data"
        )

    close = float(latest["close"])
    ema20 = float(latest["ema20"])
    ema50 = float(latest["ema50"])

    rsi = float(latest["rsi"])
    atr = float(latest["atr"])

    volume_ratio = float(latest["volume_ratio"])
    resistance = float(latest["previous_resistance"])

    previous_close = float(previous["close"])
    previous_ema50 = float(previous["ema50"])

    # -------------------------------------------------
    # SIGNAL CONDITIONS
    # -------------------------------------------------

    fresh_ema50_cross = (
        previous_close <= previous_ema50
        and close > ema50
    )
    # Weekly trend confirmation
    weekly_trend_confirmed = calculate_weekly_confirmation(data)
    trend_confirmed = (
        close > ema20 > ema50
    )

    rsi_confirmed = (
        RSI_MIN <= rsi <= RSI_MAX
    )

    volume_confirmed = (
        volume_ratio >= MIN_VOLUME_RATIO
    )

    breakout_confirmed = (
        close > resistance
    )

    # -------------------------------------------------
    # QUALITY SCORE
    # -------------------------------------------------

    conditions = {
        "fresh_ema50_cross": fresh_ema50_cross,
        "weekly_trend_confirmed": weekly_trend_confirmed,
        "trend_confirmed": trend_confirmed,
        "rsi_confirmed": rsi_confirmed,
        "volume_confirmed": volume_confirmed,
        "breakout_confirmed": breakout_confirmed,
    }
    score = sum(conditions.values())
        # BUY requires fresh EMA50 crossover,
    # weekly confirmation and minimum 5/6 score
    if (
        fresh_ema50_cross
        and weekly_trend_confirmed
        and score >= 5
    ):
        signal = "BUY"

    elif score >= 3:
        signal = "WAIT"

    else:
        signal = "NO_TRADE"

    # -------------------------------------------------
    # RISK LEVELS
    # -------------------------------------------------

    stop_loss = round(
        close - (atr * STOP_ATR_MULTIPLIER),
        2
    )

    target = round(
        close + (atr * TARGET_ATR_MULTIPLIER),
        2
    )

    risk = close - stop_loss
    reward = target - close

    risk_reward = (
        round(reward / risk, 2)
        if risk > 0 else None
    )

    if signal != "BUY":
        stop_loss = None
        target = None
        risk_reward = None

    # -------------------------------------------------
    # RESULT
    # -------------------------------------------------

    return {
        "symbol": symbol,
        "signal": signal,
        "strategy": "DELIVERY_EMA50_CROSS",
        "timeframe": "1D",
        "score": f"{score}/6",
        "conditions": conditions,
        "price": round(close, 2),
        "ema20": round(ema20, 2),
        "ema50": round(ema50, 2),
        "rsi": round(rsi, 2),
        "volume_ratio": round(volume_ratio, 2),
        "atr": round(atr, 2),
        "stop_loss": stop_loss,
        "target": target,
        "risk_reward": risk_reward,
        "candle_date": str(data.index[-1]),
        "data_candle_count": len(data),
        "status": "ANALYSIS_COMPLETE",
    }


# =====================================================
# MULTI-STOCK SCANNER
# =====================================================

def scan_delivery_market(
    market_data: dict[str, pd.DataFrame]
) -> list[dict[str, Any]]:

    results = []

    for symbol, df in market_data.items():

        try:
            result = analyze_delivery(
                symbol=symbol,
                df=df
            )

            results.append(result)

        except Exception as error:

            results.append({
                "symbol": str(symbol).upper(),
                "signal": "ERROR",
                "error": str(error),
            })

    priority = {
        "BUY": 0,
        "WAIT": 1,
        "NO_TRADE": 2,
        "ERROR": 3,
    }

    results.sort(
        key=lambda item: (
            priority.get(item.get("signal"), 4),
            -int(
                str(item.get("score", "0/5"))
                .split("/")[0]
            ) if item.get("score") else 0
        )
    )

    return results
# =====================================================
# APP INTEGRATION — DELIVERY MARKET SCAN
# =====================================================

def scan_market(
    selected_sectors: list[str],
    force_refresh: bool = False,
) -> tuple[
    list[dict[str, Any]],
    list[tuple[str, str]],
    list[dict[str, Any]]
]:

    selected = list(selected_sectors or [])

    symbols_by_sector = {
        symbol: sector
        for sector in selected
        for symbol in SECTORS.get(sector, [])
    }

    if not symbols_by_sector:
        return [], [
            ("Universe", "No valid sectors or symbols selected")
        ], []

    market_data = {}
    skipped = []

    for symbol, sector in symbols_by_sector.items():

        result = market_data_engine.get_market_data(
            symbol=symbol,
            timeframe="1d",
            force_refresh=force_refresh,
        )

        if (
            not result.success
            or not result.is_fresh
            or result.data is None
            or result.data.empty
        ):
            skipped.append((
                symbol,
                result.message or "Fresh daily data unavailable"
            ))
            continue

        market_data[symbol] = result.data

    scanned = scan_delivery_market(market_data)

    rows = []
    picks = []

    for row in scanned:

        row["sector"] = symbols_by_sector.get(
            row.get("symbol", ""),
            "Unknown"
        )

        if row.get("signal") == "ERROR":
            skipped.append((
                row.get("symbol", "UNKNOWN"),
                row.get("error", "Analysis failed")
            ))
            continue

        rows.append(row)

        if row.get("signal") == "BUY":
            picks.append(row)

    return picks, skipped, rows
    





# =====================================================
# SELF TEST
# =====================================================


if __name__ == "__main__":

    print("Swift Trade Delivery Engine")
    print("Import this module and pass daily OHLCV data.")
    print("Live market data is not fetched by this file.")
  
