"""
SWIFT TRADE | PROFESSIONAL DELIVERY ENGINE
Version: 3.1.0
Market: NSE India
Timeframe: Daily (1D)

Clean rewrite – simple, readable, drop-in replacement.
"""

from typing import Any

import numpy as np
import pandas as pd

import market_data as market_data_engine
from intraday_engine import SECTORS


# =====================================================
# CONFIGURATION
# =====================================================

ENGINE_NAME = "SWIFT TRADE DELIVERY"
ENGINE_VERSION = "3.1.0"

EMA_FAST = 20
EMA_SLOW = 50
RSI_PERIOD = 14
ATR_PERIOD = 14

VOLUME_LOOKBACK = 20
BREAKOUT_LOOKBACK = 20

RSI_MIN = 50.0
RSI_MAX = 72.0
MIN_VOLUME_RATIO = 1.20

STOP_ATR_MULTIPLIER = 2.0
TARGET_ATR_MULTIPLIER = 3.0

MIN_REQUIRED_CANDLES = 120
MIN_BUY_SCORE = 5
MIN_WAIT_SCORE = 3


# =====================================================
# DATA VALIDATION
# =====================================================

def validate_data(df: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(df, pd.DataFrame):
        raise TypeError("Input must be a pandas DataFrame")

    if df.empty:
        raise ValueError("Market data is empty")

    data = df.copy()
    data.columns = [str(c).strip().lower() for c in data.columns]

    required = ["open", "high", "low", "close", "volume"]
    missing = [c for c in required if c not in data.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    if not isinstance(data.index, pd.DatetimeIndex):
        raise TypeError("Market data index must be DatetimeIndex")

    data = data[~data.index.isna()]
    data = data.sort_index()
    data = data[~data.index.duplicated(keep="last")]
    

    for col in required:
        data[col] = pd.to_numeric(data[col], errors="coerce")

    data = data.replace([np.inf, -np.inf], np.nan)
    data = data.dropna(subset=required)

    valid = (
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
    )
    data = data.loc[valid].copy()

    if len(data) < MIN_REQUIRED_CANDLES:
        raise ValueError(
            f"Need at least {MIN_REQUIRED_CANDLES} valid daily candles"
        )

    return data


# =====================================================
# TECHNICAL INDICATORS
# =====================================================

def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    data = df.copy()

    # EMA
    data["ema20"] = data["close"].ewm(span=EMA_FAST, adjust=False).mean()
    data["ema50"] = data["close"].ewm(span=EMA_SLOW, adjust=False).mean()

    # RSI (Wilder style)
    delta = data["close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1 / RSI_PERIOD, adjust=False, min_periods=RSI_PERIOD
    ).mean()
    avg_loss = loss.ewm(
        alpha=1 / RSI_PERIOD, adjust=False, min_periods=RSI_PERIOD
    ).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    data["rsi"] = 100 - (100 / (1 + rs))
    data["rsi"] = data["rsi"].mask(avg_loss == 0, 100)
    data["rsi"] = data["rsi"].mask((avg_gain == 0) & (avg_loss == 0), 50)

    # ATR
    prev_close = data["close"].shift(1)
    tr = pd.concat(
        [
            data["high"] - data["low"],
            (data["high"] - prev_close).abs(),
            (data["low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)

    data["atr"] = tr.ewm(
        alpha=1 / ATR_PERIOD, adjust=False, min_periods=ATR_PERIOD
    ).mean()

    # Volume
    data["average_volume"] = (
        data["volume"].shift(1).rolling(VOLUME_LOOKBACK).mean()
    )
    data["volume_ratio"] = data["volume"] / data["average_volume"].replace(
        0, np.nan
    )

    # Previous resistance (for breakout)
    data["previous_resistance"] = (
        data["high"].shift(1).rolling(BREAKOUT_LOOKBACK).max()
    )

    return data


# =====================================================
# WEEKLY TREND CONFIRMATION
# =====================================================

def calculate_weekly_confirmation(df: pd.DataFrame) -> bool:
    if df is None or df.empty:
        return False

    weekly = (
        df[["open", "high", "low", "close", "volume"]]
        .resample("W-FRI")
        .agg(
            {
                "open": "first",
                "high": "max",
                "low": "min",
                "close": "last",
                "volume": "sum",
            }
        )
        .dropna(subset=["close"])
    )

    if weekly.empty:
        return False

      # Exclude incomplete current week when market has not closed Friday
    last_date = df.index[-1]
    last_week_end = last_date + pd.Timedelta(
        days=(4 - last_date.weekday()) % 7
    )
    is_week_complete = last_date.weekday() == 4 or last_date.weekday() == 6
    if not is_week_complete:
        weekly = weekly.loc[
            weekly.index.normalize() < last_week_end.normalize()
        ]
        
    if len(weekly) < 20:
        return False

    weekly_ema20 = (
        weekly["close"]
        .ewm(span=20, adjust=False, min_periods=20)
        .mean()
        .iloc[-1]
    )
    latest_close = weekly["close"].iloc[-1]

    if pd.isna(weekly_ema20):
        return False

    return bool(latest_close > weekly_ema20)
    # =====================================================
# DELIVERY ANALYSIS
# =====================================================

def analyze_delivery(symbol: str, df: pd.DataFrame) -> dict[str, Any]:
    symbol = str(symbol).strip().upper()
    if not symbol:
        raise ValueError("Invalid stock symbol")

    data = calculate_indicators(validate_data(df))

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
        previous["close"],
        previous["ema50"],
    ]
    if any(pd.isna(v) for v in required_values):
        raise ValueError("Insufficient indicator data")

    close = float(latest["close"])
    ema20 = float(latest["ema20"])
    ema50 = float(latest["ema50"])
    rsi = float(latest["rsi"])
    atr = float(latest["atr"])
    volume_ratio = float(latest["volume_ratio"])
    resistance = float(latest["previous_resistance"])

    prev_close = float(previous["close"])
    prev_ema50 = float(previous["ema50"])

    # ----- Conditions -----
    # Fresh EMA50 bullish crossover
    fresh_cross = prev_close <= prev_ema50 and close > ema50

    # Daily trend
    trend_confirmed = close > ema20 > ema50

    # Weekly trend
    weekly_confirmed = calculate_weekly_confirmation(data)

    # RSI filter
    rsi_confirmed = RSI_MIN <= rsi <= RSI_MAX

    # Volume confirmation
    volume_confirmed = volume_ratio >= MIN_VOLUME_RATIO

    # Breakout
    breakout_confirmed = close > resistance

    conditions = {
        "fresh_ema50_cross": fresh_cross,
        "weekly_trend_confirmed": weekly_confirmed,
        "trend_confirmed": trend_confirmed,
        "rsi_confirmed": rsi_confirmed,
        "volume_confirmed": volume_confirmed,
        "breakout_confirmed": breakout_confirmed,
    }

    score = sum(conditions.values())

    # ----- Signal Decision -----
    # BUY: core 3 conditions must be true + total score high enough
        if (
        fresh_cross
        and weekly_confirmed
        and trend_confirmed
        and score >= MIN_BUY_SCORE
    ):
        signal = "BUY"
    elif (
        score >= 4
        and (trend_confirmed or weekly_confirmed)
        and rsi >= RSI_MIN
    ):
        signal = "NEAR BUY"
    elif score >= MIN_WAIT_SCORE:
        signal = "WAIT"
    else:
        signal = "NO_TRADE"
        

    # ----- Risk Management (only for BUY) -----
    stop_loss = target = risk_reward = None
    if signal == "BUY":
        stop_loss = round(close - atr * STOP_ATR_MULTIPLIER, 2)
        target = round(close + atr * TARGET_ATR_MULTIPLIER, 2)
        risk = close - stop_loss
        reward = target - close
        risk_reward = round(reward / risk, 2) if risk > 0 else None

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

    for symbol, df in (market_data or {}).items():
        try:
            results.append(analyze_delivery(symbol, df))
                except Exception as error:
            results.append(
                {
                    "symbol": str(symbol).upper(),
                    "signal": "ERROR",
                    "error": str(error),
                }
            )

    priority = {
        "BUY": 0,
        "NEAR BUY": 1,
        "WAIT": 2,
        "NO_TRADE": 3,
        "ERROR": 4,
    }
    

    def sort_key(item):
        score_str = item.get("score", "0/6")
        try:
            numeric_score = int(str(score_str).split("/")[0])
        except (ValueError, IndexError):
            numeric_score = 0
        vol_ratio = float(item.get("volume_ratio") or 0.0)
        rsi_val = float(item.get("rsi") or 0.0)
        return (
            priority.get(item.get("signal"), 5),
            -numeric_score,
            -vol_ratio,
            -rsi_val,
        )

    return sorted(results, key=sort_key)
    
        try:
            numeric_score = int(str(score_str).split("/")[0])
        except (ValueError, IndexError):
            numeric_score = 0
        return (priority.get(item.get("signal"), 4), -numeric_score)

    return sorted(results, key=sort_key)


# =====================================================
# DASHBOARD INTEGRATION
# =====================================================

def scan_market(
    selected_sectors: list[str],
    force_refresh: bool = False,
) -> tuple[list[dict[str, Any]], list[tuple[str, str]], list[dict[str, Any]]]:

    symbols_by_sector = {
        symbol: sector
        for sector in (selected_sectors or [])
        for symbol in SECTORS.get(sector, [])
    }

    if not symbols_by_sector:
        return [], [("Universe", "No valid sectors selected")], []

    market_data = {}
    skipped = []

    for symbol, sector in symbols_by_sector.items():
        try:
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
                skipped.append(
                    (
                        symbol,
                        getattr(result, "message", None)
                        or "Fresh daily data unavailable",
                    )
                )
                continue

            market_data[symbol] = result.data

        except Exception as error:
            skipped.append((symbol, str(error)))

    scanned = scan_delivery_market(market_data)

    rows = []
    picks = []

    for row in scanned:
        row["sector"] = symbols_by_sector.get(row.get("symbol", ""), "Unknown")

        if row["signal"] == "ERROR":
            skipped.append(
                (row["symbol"], row.get("error", "Analysis failed"))
            )
            continue

        rows.append(row)

        if row["signal"] == "BUY":
            picks.append(row)

    return picks, skipped, rows


# =====================================================
# ENGINE INFORMATION
# =====================================================

if __name__ == "__main__":
    print(f"{ENGINE_NAME} | Version {ENGINE_VERSION}")
    print("Timeframe: Daily (1D)")
    print("Market data: External market_data engine")
    print("Status: Ready for integration")
