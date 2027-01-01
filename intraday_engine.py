
"""
SWIFT TRADE | Intraday Signal Engine
NSE | Multi-Timeframe (1H + 15M + 5M)
Version: 3.0.0
"""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# ENGINE CONFIGURATION
# ---------------------------------------------------------------------------

ENGINE_NAME = "SWIFT TRADE INTRADAY"
ENGINE_VERSION = "3.0.0"

TIMEFRAMES = {
    "trend": "1h",
    "setup": "15m",
    "entry": "5m",
}


# ---------------------------------------------------------------------------
# TECHNICAL INDICATOR SETTINGS
# ---------------------------------------------------------------------------

EMA_FAST = 9
EMA_MID = 20
EMA_SLOW = 50

RSI_PERIOD = 14
ATR_PERIOD = 14

MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9


# ---------------------------------------------------------------------------
# SIGNAL FILTER SETTINGS
# ---------------------------------------------------------------------------

MIN_BARS = 60

RESISTANCE_LOOKBACK = 20
VOLUME_LOOKBACK = 20
MIN_VOLUME_SAMPLES = 10

MIN_VOLUME_RATIO = 1.30

RSI_MIN = 50.0
RSI_MAX = 70.0

MIN_RISK_REWARD = 2.0

MAX_ENTRY_EXTENSION_PCT = 1.5
MAX_ENTRY_RISK_PCT = 1.5

MAX_SIGNALS = 3

REQUIRED_COLUMNS = [
    "Open",
    "High",
    "Low",
    "Close",
    "Volume",
]


# ---------------------------------------------------------------------------
# NSE SECTOR MAPPING
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# NIFTY MIDCAP 150 UNIVERSE
# Constituents snapshot: 01-Jan-2027
# Source: NSE Indices
# ---------------------------------------------------------------------------

MIDCAP_150_SYMBOLS = [
    "360ONE", "ABBOTINDIA", "ABCAPITAL", "AIAENG", "AIIL",
    "AJANTPHARM", "ALKEM", "ANTHEM", "APARINDS", "APLAPOLLO",
    "ASHOKLEY", "ASTERDM", "ASTRAL", "ATGL", "AUBANK",
    "AUROPHARMA", "BAJAJHFL", "BALKRISIND", "BANKINDIA", "BDL",
    "BERGEPAINT", "BHARATFORG", "BHARTIHEXA", "BHEL", "BIOCON",
    "BLUESTARCO", "COCHINSHIP", "COFORGE", "COLPAL", "CONCOR",
    "COROMANDEL", "CRISIL", "DABUR", "DALBHARAT", "DIXON",
    "EMBASSY", "ENDURANCE", "ESCORTS", "EXIDEIND", "FACT",
    "FEDERALBNK", "FLUOROCHEM", "FORTIS", "GICRE", "GLAXO",
    "GLENMARK", "GMRAIRPORT", "GODFRYPHLP", "GODREJIND",
    "GODREJPROP", "GROWW", "GVT&D", "HAVELLS", "HDBFS",
    "HEROMOTOCO", "HEXT", "HINDCOPPER", "HINDPETRO", "HUDCO",
    "ICICIAMC", "ICICIGI", "ICICILIFE", "IDFCFIRSTB", "INDHOTEL",
    "INDIANB", "INDUSINDBK", "INDUSTOWER", "IOB", "IPCALAB",
    "IRCTC", "IREDA", "ITCHOTELS", "JKCEMENT", "JSL",
    "JSWENERGY", "JSWINFRA", "JUBLFOOD", "KALYANKJIL", "KEI",
    "KPRMILL", "LAURUSLABS", "LENSKART", "LGEINDIA", "LICHSGFIN",
    "LICI", "LINDEINDIA", "LLOYDSME", "LODHA", "LTF",
    "LTTS", "LUPIN", "M&MFIN", "MAHABANK", "MANKIND",
    "MARICO", "MCX", "MEDANTA", "MEESHO", "MFSL",
    "MOTILALOFS", "MPHASIS", "MRF", "NAM-INDIA", "NATIONALUM",
    "NAUKRI", "NH", "NHPC", "NLCINDIA", "NMDC",
    "NTPCGREEN", "NYKAA", "OBEROIRLTY", "OFSS", "OIL",
    "PAGEIND", "PATANJALI", "PAYTM", "PERSISTENT", "PETRONET",
    "PHOENIXLTD", "PIIND", "PIRAMALFIN", "POLICYBZR", "PREMIERENE",
    "PRESTIGE", "RADICO", "RECLTD", "RVNL", "SAIL",
    "SBICARD", "SCHAEFFLER", "SHREECEM", "SRF", "SUNDARMFIN",
    "SUPREMEIND", "SUZLON", "SWIGGY", "TATACOMM", "TATAINVEST",
    "THERMAX", "TIINDIA", "TORNTPOWER", "UBL", "UNITDSPR",
    "UNOMINDA", "UPL", "VMM", "VOLTAS", "WAAREEENER",
    "YESBANK",
]

# Keep scanner interface compatible.
SECTORS = {
    "Mid Cap 150": MIDCAP_150_SYMBOLS,
}


# ---------------------------------------------------------------------------
# DATA VALIDATION
# ---------------------------------------------------------------------------

def validate_frame(
    frame: Optional[pd.DataFrame],
    min_bars: int = MIN_BARS,
) -> bool:
    """
    Validate OHLCV market data.

    Rejects:
    - Missing columns
    - Insufficient candles
    - Duplicate timestamps
    - Invalid numeric values
    - Incorrect OHLC relationships
    """

    if not isinstance(frame, pd.DataFrame):
        return False

    if len(frame) < min_bars:
        return False

    if not all(
        column in frame.columns
        for column in REQUIRED_COLUMNS
    ):
        return False

    if not isinstance(frame.index, pd.DatetimeIndex):
        return False

    if frame.index.has_duplicates:
        return False

    if not frame.index.is_monotonic_increasing:
        return False

    try:

        data = frame.loc[
            :, REQUIRED_COLUMNS
        ].apply(
            pd.to_numeric,
            errors="coerce",
        )

        values = data.to_numpy(dtype=float)

        if not np.isfinite(values).all():
            return False

        if (data["Volume"] < 0).any():
            return False

        if (
            data[
                ["Open", "High", "Low", "Close"]
            ] <= 0
        ).any().any():
            return False

        if (data["High"] < data["Low"]).any():
            return False

        if (
            data["High"]
            < data[["Open", "Close"]].max(axis=1)
        ).any():
            return False

        if (
            data["Low"]
            > data[["Open", "Close"]].min(axis=1)
        ).any():
            return False

        return True

    except (TypeError, ValueError, KeyError):

        return False


# ---------------------------------------------------------------------------
# DATA CLEANING
# ---------------------------------------------------------------------------

def _clean_frame(
    frame: pd.DataFrame,
) -> pd.DataFrame:
    """
    Return a clean numeric OHLCV copy.
    Original market data remains unchanged.
    """

    data = frame.loc[
        :, REQUIRED_COLUMNS
    ].copy()

    data[REQUIRED_COLUMNS] = data[
        REQUIRED_COLUMNS
    ].apply(
        pd.to_numeric,
        errors="coerce",
    )

    return data
    
# ---------------------------------------------------------------------------
# TECHNICAL INDICATOR CALCULATION
# ---------------------------------------------------------------------------

def calculate_indicators(
    frame: pd.DataFrame,
) -> pd.DataFrame:
    """
    Calculate EMA, RSI, MACD, ATR and Volume Ratio.
    """

    if not validate_frame(frame):
        return pd.DataFrame()

    df = _clean_frame(frame)

    close = df["Close"]
    high = df["High"]
    low = df["Low"]

    # EMA CALCULATION

    df["EMA9"] = close.ewm(
        span=EMA_FAST,
        adjust=False,
    ).mean()

    df["EMA20"] = close.ewm(
        span=EMA_MID,
        adjust=False,
    ).mean()

    df["EMA50"] = close.ewm(
        span=EMA_SLOW,
        adjust=False,
    ).mean()

    # RSI CALCULATION

    delta = close.diff()

    gain = delta.clip(lower=0).ewm(
        alpha=1 / RSI_PERIOD,
        adjust=False,
        min_periods=RSI_PERIOD,
    ).mean()

    loss = (-delta.clip(upper=0)).ewm(
        alpha=1 / RSI_PERIOD,
        adjust=False,
        min_periods=RSI_PERIOD,
    ).mean()

    rs = gain / loss.replace(0, np.nan)

    rsi = 100 - (100 / (1 + rs))

    rsi = rsi.mask(
        (loss == 0) & (gain > 0),
        100.0,
    )

    rsi = rsi.mask(
        (gain == 0) & (loss > 0),
        0.0,
    )

    rsi = rsi.mask(
        (gain == 0) & (loss == 0),
        50.0,
    )

    df["RSI"] = rsi

    # MACD CALCULATION

    macd_fast = close.ewm(
        span=MACD_FAST,
        adjust=False,
    ).mean()

    macd_slow = close.ewm(
        span=MACD_SLOW,
        adjust=False,
    ).mean()

    df["MACD"] = macd_fast - macd_slow

    df["MACD_SIGNAL"] = df["MACD"].ewm(
        span=MACD_SIGNAL,
        adjust=False,
    ).mean()

    df["MACD_HIST"] = (
        df["MACD"] - df["MACD_SIGNAL"]
    )

    # ATR CALCULATION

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

   
    # SAME TIME-OF-DAY VOLUME COMPARISON

    volume_by_time = df["Volume"].groupby(
        df.index.time,
        sort=False,
    )

    df["VOLUME_AVG"] = volume_by_time.transform(
        lambda values: values.shift(1).rolling(
            VOLUME_LOOKBACK,
            min_periods=MIN_VOLUME_SAMPLES,
        ).mean()
    )

    # CALCULATE VOLUME RATIO
    df["VOLUME_RATIO"] = (
        df["Volume"]
        / df["VOLUME_AVG"].replace(0, np.nan)
    )

    # RETURN CALCULATED INDICATORS
    return df
    
# 1H TREND ANALYSIS
# ---------------------------------------------------------------------------

def analyze_trend(
    hourly: pd.DataFrame,
) -> Dict[str, Any]:

    df = calculate_indicators(hourly)

    if (
        df.empty
        or len(df) < 2
        or pd.isna(df.iloc[-1]["EMA50"])
    ):
        return {
            "valid": False,
            "bullish": False,
            "reason": "Insufficient 1H history",
        }

    current = df.iloc[-1]
    previous = df.iloc[-2]

    bullish = bool(
        current["Close"] > current["EMA20"]
        > current["EMA50"]
        and current["EMA20"] >= previous["EMA20"]
    )

    return {
        "valid": True,
        "bullish": bullish,
        "reason": (
            "1H uptrend"
            if bullish
            else "1H trend not confirmed"
        ),
    }


# ---------------------------------------------------------------------------
# 15M BREAKOUT SETUP ANALYSIS
# ---------------------------------------------------------------------------

def analyze_setup(
    fifteen_min: pd.DataFrame,
) -> Dict[str, Any]:

    df = calculate_indicators(fifteen_min)

    if (
        df.empty
        or len(df) < RESISTANCE_LOOKBACK + 2
    ):
        return {
            "valid": False,
            "bullish": False,
            "score": 0,
            "reason": "Insufficient 15M history",
        }

    current = df.iloc[-1]
    previous = df.iloc[-2]

    if (
        pd.isna(current["VOLUME_RATIO"])
        or pd.isna(current["RSI"])
    ):
        return {
            "valid": False,
            "bullish": False,
            "score": 0,
            "reason": "Insufficient 15M indicator history",
        }

    prior = df.iloc[
        -(RESISTANCE_LOOKBACK + 1):-1
    ]

    if len(prior) < RESISTANCE_LOOKBACK:
        return {
            "valid": False,
            "bullish": False,
            "score": 0,
            "reason": "No resistance history",
        }

    resistance = float(
        prior["High"].max()
    )

    conditions = {

        "ema_trend": bool(
            current["Close"] > current["EMA20"]
            > current["EMA50"]
        ),

        "momentum": bool(
            current["Close"] > previous["Close"]
        ),

        "macd": bool(
            current["MACD"] > current["MACD_SIGNAL"]
            and current["MACD"] > previous["MACD"]
        ),

        "rsi": bool(
            RSI_MIN <= current["RSI"] <= RSI_MAX
        ),

        "volume": bool(
            current["VOLUME_RATIO"] >= MIN_VOLUME_RATIO
        ),
    }

    score = int(sum(conditions.values()))

    breakout = bool(
        current["Close"] > resistance
    )

    macd_cross = bool(
        current["MACD"] > current["MACD_SIGNAL"]
        and previous["MACD"] <= previous["MACD_SIGNAL"]
    )

    
    confirmed = bool(
        breakout
        and score >= 4
        and conditions["macd"]
        and macd_cross
    )
    

    return {

        "valid": True,

        "bullish": confirmed,

        "score": score,

        "conditions": conditions,

        "breakout": breakout,

        "resistance": resistance,

        "macd_cross": macd_cross,

        "price": float(current["Close"]),

        "rsi": float(current["RSI"]),

        "volume_ratio": float(
            current["VOLUME_RATIO"]
        ),

        "data_time": current.name.isoformat(),

        "reason": (
            "15M breakout confirmed"
            if confirmed
            else "15M breakout/setup not confirmed"
        ),
    }


# ---------------------------------------------------------------------------
# 5M ENTRY CONFIRMATION
# ---------------------------------------------------------------------------

def analyze_entry(
    five_min: pd.DataFrame,
    resistance: float,
) -> Dict[str, Any]:

    df = calculate_indicators(five_min)

    if (
        df.empty
        or len(df) < 2
        or pd.isna(df.iloc[-1]["ATR"])
    ):
        return {
            "valid": False,
            "confirmed": False,
            "reason": "Insufficient 5M history",
        }

    current = df.iloc[-1]
    previous = df.iloc[-2]

    checks = {

        "above_ema9": bool(
            current["Close"] > current["EMA9"]
        ),

        "higher_close": bool(
            current["Close"] > previous["Close"]
        ),

        "holds_breakout": bool(
            current["Close"] >= resistance * 0.999
        ),
    }

    confirmed = bool(
            checks["holds_breakout"]
            and (
                checks["above_ema9"]
                or checks["higher_close"]
            )
        )

    return {          

        

        "valid": True,

        "confirmed": confirmed,

        "conditions": checks,

        "price": float(current["Close"]),

        "atr": float(current["ATR"]),

        "data_time": current.name.isoformat(),
    }
    
# ---------------------------------------------------------------------------
# SIGNAL BUILDER
# ---------------------------------------------------------------------------

def _safe_round(
    value: Any,
    digits: int = 2,
) -> Optional[float]:
    """Round finite numeric values safely."""

    try:
        number = float(value)

        return (
            round(number, digits)
            if np.isfinite(number)
            else None
        )

    except (TypeError, ValueError):

        return None


# ---------------------------------------------------------------------------
# FINAL SIGNAL GENERATION
# ---------------------------------------------------------------------------

def build_signal(
    symbol: str,
    sector: str,
    hourly: pd.DataFrame,
    fifteen_min: pd.DataFrame,
    five_min: pd.DataFrame,
) -> Dict[str, Any]:
    """
    Combine 1H trend, 15M breakout and 5M entry confirmation.
    """

    trend = analyze_trend(hourly)

    setup = analyze_setup(fifteen_min)

    if setup["valid"]:

        entry = analyze_entry(
            five_min,
            setup["resistance"],
        )

    else:

        entry = {
            "valid": False,
            "confirmed": False,
        }

    status = "WAIT"

    note = "Waiting for a valid setup"

    price = np.nan

    if (
        isinstance(five_min, pd.DataFrame)
        and not five_min.empty
        and "Close" in five_min.columns
    ):

        try:

            price = float(
                pd.to_numeric(
                    five_min["Close"].iloc[-1],
                    errors="coerce",
                )
            )

        except (TypeError, ValueError):

            price = np.nan

    entry_price = np.nan
    stop_loss = np.nan
    target = np.nan
    risk_pct = np.nan
    risk_reward = np.nan

    # DECISION ENGINE

    if (
        not trend["valid"]
        or not setup["valid"]
        or not entry["valid"]
    ):

        note = "Required timeframe data/indicators unavailable"

    elif not trend["bullish"]:

        status = "AVOID"

        note = trend["reason"]

    elif not setup["bullish"]:

        status = "WAIT"

        note = setup["reason"]

    elif not entry["confirmed"]:

        status = "NEAR"

        note = "15M breakout found; waiting for 5M confirmation"

    else:

        entry_price = entry["price"]

        atr = entry["atr"]

        stop_loss = min(
            entry_price - 1.5 * atr,
            setup["resistance"] - 0.1 * atr,
        )

        risk = entry_price - stop_loss

        risk_pct = (
            risk / entry_price * 100
            if entry_price > 0
            else np.nan
        )

        extension = (
            (entry_price - setup["resistance"])
            / setup["resistance"] * 100
            if setup["resistance"] > 0
            else np.inf
        )

        if (
            not np.isfinite(risk)
            or risk <= 0
            or risk_pct > MAX_ENTRY_RISK_PCT
        ):

            status = "LATE"

            note = "Risk exceeds the configured entry limit"

        elif extension > MAX_ENTRY_EXTENSION_PCT:

            status = "LATE"

            note = "Price is extended above breakout"

        else:

            target = (
                entry_price
                + MIN_RISK_REWARD * risk
            )

            risk_reward = (
                (target - entry_price) / risk
            )

            status = "BUY"

            note = (
                "1H trend + 15M breakout + 5M confirmation"
            )

    # STANDARD OUTPUT FORMAT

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

        "Volume x": _safe_round(
            setup.get("volume_ratio", np.nan)
        ),

        "RSI 15M": _safe_round(
            setup.get("rsi", np.nan),
            digits=1,
        ),

        "Breakout Time": setup.get("data_time"),

        "Note": note,

        "_score": int(setup.get("score", 0)),
    }


# ---------------------------------------------------------------------------
# PUBLIC ENGINE API
# ---------------------------------------------------------------------------

def engine_status() -> Dict[str, str]:
    """Return engine version and timeframe information."""

    return {

        "name": ENGINE_NAME,

        "version": ENGINE_VERSION,

        "trend_timeframe": TIMEFRAMES["trend"],

        "setup_timeframe": TIMEFRAMES["setup"],

        "entry_timeframe": TIMEFRAMES["entry"],

        "status": "CORE READY",
    }


# ---------------------------------------------------------------------------
# SCANNER INTEGRATION
# ---------------------------------------------------------------------------

def run_scan(
    active_sectors,
    force: bool = False,
):
    """
    Backward-compatible scanner entry point.
    Market data remains managed by intraday_data.py.
    """

    from intraday_data import run_scan as _run_scan

    return _run_scan(
        active_sectors,
        force=force,
    )


# ---------------------------------------------------------------------------
# END OF SWIFT TRADE INTRADAY ENGINE V3.0
# ---------------------------------------------------------------------------
