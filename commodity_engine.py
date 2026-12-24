
"""
SWIFT TRADE | PROFESSIONAL COMMODITY ENGINE
Version: 1.0.0

Market: MCX
Timeframes:
    1H  = Trend
    15M = Momentum / Setup
    5M  = Entry Confirmation

Supports LONG and SHORT signal analysis.
This engine does not place broker orders.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Dict, Optional, Any

import numpy as np
import pandas as pd
import yfinance as yf

# ============================================================
# 01. ENGINE CONFIGURATION
# ============================================================

ENGINE_NAME = "SWIFT TRADE COMMODITY ENGINE"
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

MIN_VOLUME_RATIO = 1.20
RSI_LONG_MIN = 50
RSI_LONG_MAX = 70

RSI_SHORT_MIN = 30
RSI_SHORT_MAX = 50

MIN_RISK_REWARD = 2.0
ATR_STOP_MULTIPLIER = 1.5

DATA_AGE_LIMITS = {
    "1h": 90,
    "15m": 25,
    "5m": 10,
}

REQUIRED_COLUMNS = [
    "Open",
    "High",
    "Low",
    "Close",
    "Volume",
]


# ============================================================
# 02. COMMODITY CONFIGURATION
# ============================================================

# Yahoo Global Futures reference instruments (NOT MCX contracts)
COMMODITY_UNIVERSE = {
    "GOLD": {
        "exchange": "Yahoo Global Futures",
        "ticker": "GC=F",
        "category": "PRECIOUS_METAL",
    },
    "SILVER": {
        "exchange": "Yahoo Global Futures",
        "ticker": "SI=F",
        "category": "PRECIOUS_METAL",
    },
    "CRUDEOIL": {
        "exchange": "Yahoo Global Futures",
        "ticker": "CL=F",
        "category": "ENERGY",
    },
    "NATURALGAS": {
        "exchange": "Yahoo Global Futures",
        "ticker": "NG=F",
        "category": "ENERGY",
    },
}

COMMODITIES = COMMODITY_UNIVERSE


# ============================================================
# 03. SIGNAL RESULT MODEL
# ============================================================

@dataclass
class CommoditySignal:

    symbol: str
    exchange: str
    direction: str
    status: str

    score: int
    strength: str

    entry: Optional[float] = None
    stop_loss: Optional[float] = None

    target_1: Optional[float] = None
    target_2: Optional[float] = None

    risk_reward: Optional[float] = None
    rsi: Optional[float] = None
    atr: Optional[float] = None

    volume_ratio: Optional[float] = None

    timestamp: Optional[str] = None
    reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# ============================================================
# 04. DATA VALIDATION
# ============================================================


def validate_data(
    frame: Optional[pd.DataFrame],
) -> bool:

    if frame is None:
        return False

    if not isinstance(frame, pd.DataFrame):
        return False

    if frame.empty or len(frame) < MIN_BARS:
        return False

    if not all(
        column in frame.columns
        for column in REQUIRED_COLUMNS
    ):
        return False

    # Validate candle timestamps
    try:
        timestamps = pd.to_datetime(
            frame.index,
            errors="coerce",
        )
    except (TypeError, ValueError):
        return False

    if timestamps.isna().any():
        return False

    if timestamps.has_duplicates:
        return False

    if not timestamps.is_monotonic_increasing:
        return False

    # Validate numeric OHLCV data
    try:
        values = frame[REQUIRED_COLUMNS].to_numpy(
            dtype=float
        )
    except (TypeError, ValueError):
        return False

    if not np.isfinite(values).all():
        return False

    # Validate prices and volume
    if (frame[["Open", "High", "Low", "Close"]] <= 0).any().any():
        return False

    if (frame["Volume"] < 0).any():
        return False

    # Validate candle structure
    if (frame["High"] < frame["Low"]).any():
        return False

    if (frame["High"] < frame["Open"]).any():
        return False

    if (frame["High"] < frame["Close"]).any():
        return False

    if (frame["Low"] > frame["Open"]).any():
        return False

    if (frame["Low"] > frame["Close"]).any():
        return False

    return True
    

# ============================================================
# 05. TIMESTAMP AND FRESHNESS
# ============================================================

def normalize_time(value: Any) -> pd.Timestamp:

    timestamp = pd.Timestamp(value)

    if timestamp.tzinfo is None:
        return timestamp.tz_localize(IST)

    return timestamp.tz_convert(IST)


def check_freshness(
    frame: pd.DataFrame,
    timeframe: str,
    current: Optional[pd.Timestamp] = None,
) -> Dict[str, Any]:

    if timeframe not in DATA_AGE_LIMITS:
        return {
            "fresh": False,
            "reason": "Unsupported timeframe",
        }

    if frame is None or frame.empty:
        return {
            "fresh": False,
            "reason": "Market data unavailable",
        }

    current = normalize_time(
        current or pd.Timestamp.now(tz=IST)
    )

    latest = normalize_time(frame.index[-1])

      latest = normalize_time(frame.index[-1])

    candle_minutes = {
        "1h": 60,
        "15m": 15,
        "5m": 5,
    }[timeframe]

    latest_close = latest + pd.Timedelta(
        minutes=candle_minutes
    )

    age = max(
        0.0,
        (current - latest_close).total_seconds() / 60,
    )
    )

    limit = DATA_AGE_LIMITS[timeframe]

    return {
        "fresh": age <= limit,
        "age_minutes": round(age, 2),
        "latest_candle": latest.isoformat(),
        "reason": (
            "Data within age limit"
            if age <= limit
            else "Stale market data"
        ),
    }


# ============================================================
# 06. INDICATOR ENGINE
# ============================================================

def calculate_indicators(
    frame: pd.DataFrame,
) -> pd.DataFrame:

    if not validate_data(frame):
        return pd.DataFrame()

    df = frame.copy()

    close = df["Close"]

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

    rs = avg_gain / avg_loss.replace(
        0,
        np.nan,
    )

    df["RSI"] = 100 - (
        100 / (1 + rs)
    )

    fast = close.ewm(
        span=MACD_FAST,
        adjust=False,
    ).mean()

    slow = close.ewm(
        span=MACD_SLOW,
        adjust=False,
    ).mean()

    df["MACD"] = fast - slow

    df["MACD_SIGNAL"] = df["MACD"].ewm(
        span=MACD_SIGNAL,
        adjust=False,
    ).mean()

    previous_close = close.shift(1)

    true_range = pd.concat(
        [
            df["High"] - df["Low"],
            (df["High"] - previous_close).abs(),
            (df["Low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)

    df["ATR"] = true_range.ewm(
        alpha=1 / ATR_PERIOD,
        adjust=False,
        min_periods=ATR_PERIOD,
    ).mean()

    df["VOLUME_AVG"] = df["Volume"].shift(
        1
    ).rolling(
        20,
        min_periods=10,
    ).mean()

    df["VOLUME_RATIO"] = (
        df["Volume"]
        / df["VOLUME_AVG"].replace(0, np.nan)
    )

    return df


# ============================================================
# 07. TREND ANALYSIS
# ============================================================

def analyze_trend(
    frame: pd.DataFrame,
) -> Dict[str, Any]:

    df = calculate_indicators(frame)

    if df.empty:
        return {
            "valid": False,
            "direction": "NONE",
            "reason": "Invalid hourly data",
        }

    candle = df.iloc[-1]
    previous = df.iloc[-2]

    bullish = (
        candle["Close"] > candle["EMA20"]
        and candle["EMA20"] > candle["EMA50"]
        and candle["EMA20"] >= previous["EMA20"]
    )

    bearish = (
        candle["Close"] < candle["EMA20"]
        and candle["EMA20"] < candle["EMA50"]
        and candle["EMA20"] <= previous["EMA20"]
    )

    direction = (
        "LONG" if bullish
        else "SHORT" if bearish
        else "NONE"
    )

    return {
        "valid": True,
        "direction": direction,
        "reason": f"Hourly trend: {direction}",
    }


# ============================================================
# 08. MOMENTUM ANALYSIS
# ============================================================

def analyze_momentum(
    frame: pd.DataFrame,
    direction: str,
) -> Dict[str, Any]:

    df = calculate_indicators(frame)

    if df.empty or len(df) < 3:
        return {
            "valid": False,
            "confirmed": False,
            "reason": "Insufficient setup data",
        }

    candle = df.iloc[-1]
    previous = df.iloc[-2]

    volume_ratio = candle["VOLUME_RATIO"]
    rsi_value = candle["RSI"]

    if pd.isna(volume_ratio) or pd.isna(rsi_value):
        return {
            "valid": False,
            "confirmed": False,
            "reason": "Indicators not ready",
        }

    long_signal = (
        direction == "LONG"
        and candle["Close"] > candle["EMA20"]
        and candle["EMA20"] > candle["EMA50"]
        and candle["Close"] > previous["High"]
        and RSI_LONG_MIN <= rsi_value <= RSI_LONG_MAX
        and volume_ratio >= MIN_VOLUME_RATIO
        and candle["MACD"] > candle["MACD_SIGNAL"]
    )

    short_signal = (
        direction == "SHORT"
        and candle["Close"] < candle["EMA20"]
        and candle["EMA20"] < candle["EMA50"]
        and candle["Close"] < previous["Low"]
        and RSI_SHORT_MIN <= rsi_value <= RSI_SHORT_MAX
        and volume_ratio >= MIN_VOLUME_RATIO
        and candle["MACD"] < candle["MACD_SIGNAL"]
    )

    return {
        "valid": True,
        "confirmed": bool(
            long_signal or short_signal
        ),
        "direction": direction,
        "rsi": float(rsi_value),
        "volume_ratio": float(volume_ratio),
        "atr": float(candle["ATR"]),
        "reason": (
            "Momentum confirmed"
            if long_signal or short_signal
            else "Momentum conditions not met"
        ),
    }


# ============================================================
# 09. ENTRY CONFIRMATION
# ============================================================

def confirm_entry(
    frame: pd.DataFrame,
    direction: str,
) -> Dict[str, Any]:

    df = calculate_indicators(frame)

    if df.empty or len(df) < 3:
        return {
            "confirmed": False,
            "reason": "Insufficient entry data",
        }

    candle = df.iloc[-1]
    previous = df.iloc[-2]

    long_confirmed = (
        direction == "LONG"
        and candle["Close"] > candle["EMA20"]
        and candle["Close"] > previous["High"]
        and candle["MACD"] > candle["MACD_SIGNAL"]
    )

    short_confirmed = (
        direction == "SHORT"
        and candle["Close"] < candle["EMA20"]
        and candle["Close"] < previous["Low"]
        and candle["MACD"] < candle["MACD_SIGNAL"]
    )

    return {
        "confirmed": bool(
            long_confirmed or short_confirmed
        ),
        "entry": float(candle["Close"]),
        "atr": float(candle["ATR"]),
        "timestamp": normalize_time(
            df.index[-1]
        ).isoformat(),
        "reason": (
            "Entry confirmed"
            if long_confirmed or short_confirmed
            else "5M confirmation failed"
        ),
    }


# ============================================================
# 10. TRADE PLAN
# ============================================================

def calculate_trade_plan(
    entry: float,
    atr: float,
    direction: str,
) -> Dict[str, Any]:

    if entry <= 0 or atr <= 0:
        return {
            "valid": False,
            "reason": "Invalid entry or ATR",
        }

    risk = atr * ATR_STOP_MULTIPLIER

    if direction == "LONG":

        stop = entry - risk

        target_1 = entry + (risk * 2)
        target_2 = entry + (risk * 3)

    elif direction == "SHORT":

        stop = entry + risk

        target_1 = entry - (risk * 2)
        target_2 = entry - (risk * 3)

    else:

        return {
            "valid": False,
            "reason": "Unknown direction",
        }

    return {
        "valid": True,
        "entry": round(entry, 2),
        "stop_loss": round(stop, 2),
        "target_1": round(target_1, 2),
        "target_2": round(target_2, 2),
        "risk_reward": MIN_RISK_REWARD,
    }


# ============================================================
# 11. COMPLETE COMMODITY ANALYSIS
# ============================================================

def analyze_commodity(
    symbol: str,
    hourly: pd.DataFrame,
    fifteen_min: pd.DataFrame,
    five_min: pd.DataFrame,
) -> CommoditySignal:

    symbol = symbol.upper().strip()

    if symbol not in COMMODITY_UNIVERSE:

        return CommoditySignal(
            symbol=symbol,
            exchange="UNKNOWN",
            direction="NONE",
            status="REJECTED",
            score=0,
            strength="NONE",
            reason="Symbol not in configured universe",
        )

    frames = {
        "1h": hourly,
        "15m": fifteen_min,
        "5m": five_min,
    }

    for timeframe, frame in frames.items():

        freshness = check_freshness(
            frame,
            timeframe,
        )

        if not freshness["fresh"]:

            return CommoditySignal(
                symbol=symbol,
                exchange="MCX",
                direction="NONE",
                status="BLOCKED",
                score=0,
                strength="NONE",
                reason=(
                    f"{timeframe} data blocked: "
                    f"{freshness['reason']}"
                ),
            )

    trend = analyze_trend(hourly)

    if not trend["valid"] or trend["direction"] == "NONE":

        return CommoditySignal(
            symbol=symbol,
            exchange="MCX",
            direction="NONE",
            status="WAIT",
            score=0,
            strength="NONE",
            reason=trend["reason"],
        )

    direction = trend["direction"]

    momentum = analyze_momentum(
        fifteen_min,
        direction,
    )

    if not momentum["valid"] or not momentum["confirmed"]:

        return CommoditySignal(
            symbol=symbol,
            exchange="MCX",
            direction=direction,
            status="WAIT",
            score=1,
            strength="LOW",
            reason=momentum["reason"],
        )

    confirmation = confirm_entry(
        five_min,
        direction,
    )

    if not confirmation["confirmed"]:

        return CommoditySignal(
            symbol=symbol,
            exchange="MCX",
            direction=direction,
            status="WAIT",
            score=2,
            strength="MEDIUM",
            rsi=momentum["rsi"],
            volume_ratio=momentum["volume_ratio"],
            reason=confirmation["reason"],
        )

    plan = calculate_trade_plan(
        confirmation["entry"],
        confirmation["atr"],
        direction,
    )

    if not plan["valid"]:

        return CommoditySignal(
            symbol=symbol,
            exchange="MCX",
            direction=direction,
            status="BLOCKED",
            score=2,
            strength="MEDIUM",
            reason=plan["reason"],
        )

    return CommoditySignal(
        symbol=symbol,
        exchange="MCX",
        direction=direction,
        status="SETUP_CONFIRMED",
        score=3,
        strength="HIGH",
        entry=plan["entry"],
        stop_loss=plan["stop_loss"],
        target_1=plan["target_1"],
        target_2=plan["target_2"],
        risk_reward=plan["risk_reward"],
        rsi=round(momentum["rsi"], 2),
        atr=round(confirmation["atr"], 2),
        volume_ratio=round(
            momentum["volume_ratio"], 2
        ),
        timestamp=confirmation["timestamp"],
        reason=(
            "1H trend + 15M momentum + "
            "5M entry confirmation"
        ),
    )

# ============================================================
# 11A. YAHOO GLOBAL FUTURES SCANNER
# ============================================================

def _download_yahoo_futures(ticker, timeframe):
    if yf is None:
        raise RuntimeError("yfinance is not installed")

    intervals = {
        "1h": ("3mo", "60m"),
        "15m": ("1mo", "15m"),
        "5m": ("5d", "5m"),
    }

    period, interval = intervals[timeframe]

    raw = yf.download(
        ticker,
        period=period,
        interval=interval,
        auto_adjust=False,
        progress=False,
        threads=False,
    )

    if raw is None or raw.empty:
        raise RuntimeError(f"No Yahoo data for {ticker}")

    if isinstance(raw.columns, pd.MultiIndex):
        price_level = next(
            (
                level
                for level in range(raw.columns.nlevels)
                if set(REQUIRED_COLUMNS).issubset(
                    set(str(c) for c in raw.columns.get_level_values(level))
                )
            ),
            None,
        )

        if price_level is None:
            raise RuntimeError(
                f"Yahoo column layout not recognized for {ticker}"
            )

        raw.columns = raw.columns.get_level_values(price_level)

    raw = raw.rename_axis("Datetime").reset_index()

    if "Datetime" not in raw.columns:
        raw = raw.rename(columns={"Date": "Datetime"})

    required = ["Open", "High", "Low", "Close", "Volume"]

    if not all(c in raw.columns for c in required):
        raise RuntimeError("Yahoo OHLCV columns missing")

    index = pd.DatetimeIndex(
    pd.to_datetime(raw.pop("Datetime"), errors="coerce")
    )

    if index.isna().any():
        raise RuntimeError("Invalid Yahoo timestamps")

    if index.tz is None:
        index = index.tz_localize("UTC").tz_convert(IST)
    else:
        index = index.tz_convert(IST)

    frame = raw[required].copy()
    frame.index = index

    for col in required:
        frame[col] = pd.to_numeric(frame[col], errors="coerce")

    frame = frame.dropna(subset=required)
    frame = frame[~frame.index.duplicated(keep="last")].sort_index()

    duration = pd.Timedelta(
        minutes={"1h": 60, "15m": 15, "5m": 5}[timeframe]
    )

    now = pd.Timestamp.now(tz=IST)
    frame = frame.loc[(frame.index + duration) <= now]

    return frame


def scan_commodities(selected, force_refresh=False):
    rows = []
    errors = []

    for symbol in selected:
        key = str(symbol).upper().strip()
        config = COMMODITY_UNIVERSE.get(key)

        if config is None:
            errors.append({
                "Commodity": key,
                "Error": "Unknown commodity",
            })
            continue

        try:
            ticker = config["ticker"]

            hourly = _download_yahoo_futures(ticker, "1h")
            fifteen = _download_yahoo_futures(ticker, "15m")
            five = _download_yahoo_futures(ticker, "5m")

            if not all(
                validate_data(frame)
                for frame in (hourly, fifteen, five)
            ):
                raise RuntimeError("Insufficient candle data")

            signal = analyze_commodity(
                key, hourly, fifteen, five
            )

            row = signal.to_dict()
            row["ticker"] = ticker
            rows.append(row)

        except Exception as exc:
            errors.append({
                "Commodity": key,
                "Ticker": config["ticker"],
                "Error": str(exc),
            })

    return rows, errors
# ============================================================
# 12. ENGINE STATUS
# ============================================================

def commodity_engine_status() -> Dict[str, Any]:

    return {
        "name": ENGINE_NAME,
        "version": ENGINE_VERSION,
        "exchange": "Yahoo Global Futures Reference (Not MCX)",
        "timeframes": TIMEFRAMES,
        "configured_symbols": list(
            COMMODITY_UNIVERSE.keys()
        ),
        "status": "ENGINE READY - DATA CONNECTION REQUIRED",
}
  
