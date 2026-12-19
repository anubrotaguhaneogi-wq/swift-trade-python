
"""
SWIFT TRADE | PROFESSIONAL MARKET DATA ENGINE
Version: 1.0.0

Supports:
- Historical and intraday market data
- Yahoo Finance provider
- Broker provider interface
- OHLCV validation and cleaning
- Candle freshness checks
- Completed candle filtering
- Multi-timeframe data access
- Provider health monitoring

No broker orders are placed by this module.
"""

from __future__ import annotations

import time
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Optional, Any

import pandas as pd
import numpy as np
import yfinance as yf


# ============================================================
# 01. ENGINE CONFIGURATION
# ============================================================

ENGINE_NAME = "SWIFT TRADE MARKET DATA"
ENGINE_VERSION = "1.0.0"

IST = "Asia/Kolkata"

TIMEFRAME_INTERVALS = {
    "1m": "1m",
    "5m": "5m",
    "15m": "15m",
    "1h": "60m",
    "1d": "1d",
}

YAHOO_PERIODS = {
    "1m": "5d",
    "5m": "5d",
    "15m": "1mo",
    "1h": "3mo",
    "1d": "1y",
}

REQUIRED_COLUMNS = [
    "Open",
    "High",
    "Low",
    "Close",
    "Volume",
]

MAX_DATA_AGE_MINUTES = {
    "1m": 5,
    "5m": 10,
    "15m": 25,
    "1h": 90,
    "1d": 1500,
}

CACHE_TTL_SECONDS = {
    "1m": 15,
    "5m": 30,
    "15m": 60,
    "1h": 120,
    "1d": 300,
}

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger("swift_trade.market_data")


# ============================================================
# 02. DATA RESULT MODEL
# ============================================================

@dataclass
class MarketDataResult:

    symbol: str
    timeframe: str
    provider: str

    success: bool
    message: str

    data: Optional[pd.DataFrame] = None

    fetched_at: Optional[str] = None
    latest_candle: Optional[str] = None

    age_minutes: Optional[float] = None
    is_fresh: bool = False

    def to_dict(self) -> Dict[str, Any]:

        return {
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "provider": self.provider,
            "success": self.success,
            "message": self.message,
            "fetched_at": self.fetched_at,
            "latest_candle": self.latest_candle,
            "age_minutes": self.age_minutes,
            "is_fresh": self.is_fresh,
        }


# ============================================================
# 03. TIME ENGINE
# ============================================================

def now_ist() -> pd.Timestamp:

    return pd.Timestamp.now(tz=IST)


def normalize_timestamp(
    timestamp: Any,
) -> pd.Timestamp:

    value = pd.Timestamp(timestamp)

    if value.tzinfo is None:
        return value.tz_localize(IST)

    return value.tz_convert(IST)


# ============================================================
# 04. SYMBOL NORMALIZATION
# ============================================================

def normalize_symbol(
    symbol: str,
) -> str:

    if not isinstance(symbol, str):
        raise ValueError("Symbol must be text")

    symbol = symbol.strip().upper()

    if not symbol:
        raise ValueError("Symbol cannot be empty")

    return symbol


def yahoo_symbol(
    symbol: str,
) -> str:

    symbol = normalize_symbol(symbol)

    if symbol.startswith("^"):
        return symbol

    if symbol.endswith(".NS") or symbol.endswith(".BO"):
        return symbol

    return f"{symbol}.NS"


# ============================================================
# 05. DATA VALIDATION ENGINE
# ============================================================

def validate_ohlcv(
    frame: Optional[pd.DataFrame],
) -> bool:

    if frame is None:
        return False

    if not isinstance(frame, pd.DataFrame):
        return False

    if frame.empty:
        return False

    if not all(
        column in frame.columns
        for column in REQUIRED_COLUMNS
    ):
        return False

    try:
        values = frame[REQUIRED_COLUMNS].to_numpy(
            dtype=float
        )
    except (TypeError, ValueError):
        return False

    if not np.isfinite(values).all():
        return False

    if (frame["Volume"] < 0).any():
        return False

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
# 06. DATA CLEANING ENGINE
# ============================================================

def clean_ohlcv(
    frame: Optional[pd.DataFrame],
) -> pd.DataFrame:

    if frame is None or frame.empty:
        return pd.DataFrame()

    df = frame.copy()

     if isinstance(df.columns, pd.MultiIndex):
    required_names = set(REQUIRED_COLUMNS)
    selected_level = None

    for level in range(df.columns.nlevels):
        level_names = {
            str(value).strip().title()
            for value in df.columns.get_level_values(level)
        }

        if required_names.issubset(level_names):
            selected_level = level
            break

    if selected_level is None:
        return pd.DataFrame()

    df.columns = df.columns.get_level_values(selected_level)

    df.columns = [
        str(col).strip().title()
        for col in df.columns
    ]

    df = df.rename(
        columns={
            "Adj Close": "Close",
        }
    )

    missing = [
        col for col in REQUIRED_COLUMNS
        if col not in df.columns
    ]

    if missing:
        return pd.DataFrame()

    df = df[REQUIRED_COLUMNS].copy()

    for column in REQUIRED_COLUMNS:
        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
        )

    df = df.replace(
        [np.inf, -np.inf],
        np.nan,
    )

    df = df.dropna(
        subset=REQUIRED_COLUMNS
    )

    if df.empty:
        return pd.DataFrame()

    df = df[
        (df["High"] >= df["Low"])
        & (df["Volume"] >= 0)
    ]

    df.index = pd.to_datetime(
        df.index,
        errors="coerce",
    )

    df = df[
        ~df.index.isna()
    ]

    if df.index.tz is None:
        df.index = df.index.tz_localize(
            IST,
            ambiguous="NaT",
            nonexistent="NaT",
        )
    else:
        df.index = df.index.tz_convert(IST)

    df = df[
        ~df.index.isna()
    ]

    df = df[
        ~df.index.duplicated(keep="last")
    ]

    df = df.sort_index()

    if not validate_ohlcv(df):
        return pd.DataFrame()

    return df


# ============================================================
# 07. CANDLE FRESHNESS ENGINE
# ============================================================

def check_data_freshness(
    frame: pd.DataFrame,
    timeframe: str,
    current: Optional[pd.Timestamp] = None,
) -> Dict[str, Any]:

    if timeframe not in TIMEFRAME_INTERVALS:
        return {
            "fresh": False,
            "reason": "Unsupported timeframe",
        }

    if frame is None or frame.empty:
        return {
            "fresh": False,
            "reason": "No market data",
        }

    current = normalize_timestamp(
        current or now_ist()
    )

    latest = normalize_timestamp(
        frame.index[-1]
    )

    durations = {
        "1m": pd.Timedelta(minutes=1),
        "5m": pd.Timedelta(minutes=5),
        "15m": pd.Timedelta(minutes=15),
        "1h": pd.Timedelta(hours=1),
        "1d": pd.Timedelta(hours=15, minutes=30),
    }

    if timeframe == "1d":
        candle_close = (
            latest.normalize()
            + durations["1d"]
        )
    else:
        candle_close = (
            latest + durations[timeframe]
        )

    age = (
        current - candle_close
    ).total_seconds() / 60

    limit = MAX_DATA_AGE_MINUTES[timeframe]

    fresh = (
        age >= 0
        and age <= limit
    )

    return {
        "fresh": fresh,
        "age_minutes": round(age, 2),
        "maximum_age_minutes": limit,
        "latest_candle": latest.isoformat(),
        "candle_close": candle_close.isoformat(),
        "reason": (
            "Data within configured age limit"
            if fresh
            else "Data is stale or candle is not completed"
        ),
    }


# ============================================================
# 08. COMPLETED CANDLE ENGINE
# ============================================================

def completed_candles(
    frame: pd.DataFrame,
    timeframe: str,
    current: Optional[pd.Timestamp] = None,
) -> pd.DataFrame:

    if timeframe not in TIMEFRAME_INTERVALS:
        return pd.DataFrame()

    if frame is None or frame.empty:
        return pd.DataFrame()

    if not isinstance(frame.index, pd.DatetimeIndex):
        return pd.DataFrame()

    current = normalize_timestamp(
        current or now_ist()
    )

    frame = frame.copy()

    normalized_index = pd.DatetimeIndex([
        normalize_timestamp(ts)
        for ts in frame.index
    ])

    frame.index = normalized_index
    frame = frame.sort_index()

    if timeframe == "1d":
        today = current.normalize()
        market_close = today + pd.Timedelta(
            hours=15, minutes=30
        )

        candle_dates = frame.index.normalize()

        completed = (
            (candle_dates < today)
            | (
                (candle_dates == today)
                & (current >= market_close)
            )
        )

        return frame.loc[completed].copy()

    durations = {
        "1m": pd.Timedelta(minutes=1),
        "5m": pd.Timedelta(minutes=5),
        "15m": pd.Timedelta(minutes=15),
        "1h": pd.Timedelta(hours=1),
    }

    duration = durations.get(timeframe)

    if duration is None:
        return pd.DataFrame()

    candle_close = frame.index + duration

    completed = candle_close <= current

    return frame.loc[completed].copy()


# ============================================================
# 09. PROVIDER INTERFACE
# ============================================================

class MarketDataProvider(ABC):

    @abstractmethod
    def fetch(
        self,
        symbol: str,
        timeframe: str,
    ) -> pd.DataFrame:

        raise NotImplementedError


# ============================================================
# 10. YAHOO FINANCE PROVIDER
# ============================================================

class YahooProvider(MarketDataProvider):

    def fetch(
        self,
        symbol: str,
        timeframe: str,
    ) -> pd.DataFrame:

        if timeframe not in TIMEFRAME_INTERVALS:
            raise ValueError(
                f"Unsupported timeframe: {timeframe}"
            )

        ticker = yahoo_symbol(symbol)

        max_attempts = 3
        last_error = None

        for attempt in range(max_attempts):

            try:
                logger.info(
                    "Yahoo download: %s %s attempt %s/%s",
                    ticker,
                    timeframe,
                    attempt + 1,
                    max_attempts,
                )

                data = yf.download(
                    ticker,
                    period=YAHOO_PERIODS[timeframe],
                    interval=TIMEFRAME_INTERVALS[timeframe],
                    auto_adjust=False,
                    progress=False,
                    threads=False,
                    timeout=20,
                )

                if data is None or data.empty:
                    raise RuntimeError(
                        f"No Yahoo data returned for {ticker}"
                    )

                result = clean_ohlcv(data)

                if result.empty:
                    raise RuntimeError(
                        f"Invalid Yahoo OHLCV for {ticker}"
                    )

                return result

            except Exception as exc:
                last_error = exc

                logger.warning(
                    "Yahoo attempt %s failed for %s: %s",
                    attempt + 1,
                    ticker,
                    exc,
                )

                if attempt < max_attempts - 1:
                    time.sleep(1 + attempt)

        raise RuntimeError(
            f"Yahoo download failed after "
            f"{max_attempts} attempts for {ticker}: "
            f"{last_error}"
        ) from last_error

# ============================================================
# 11. BROKER PROVIDER INTERFACE
# ============================================================

class BrokerProvider(MarketDataProvider):

    def __init__(
        self,
        adapter: Any = None,
    ):

        self.adapter = adapter

    def fetch(
        self,
        symbol: str,
        timeframe: str,
    ) -> pd.DataFrame:

        if self.adapter is None:
            raise RuntimeError(
                "Broker API adapter is not configured"
            )

        if not hasattr(self.adapter, "fetch_ohlcv"):
            raise RuntimeError(
                "Broker adapter must implement fetch_ohlcv"
            )

        data = self.adapter.fetch_ohlcv(
            symbol=normalize_symbol(symbol),
            timeframe=timeframe,
        )

        result = clean_ohlcv(data)

        if result.empty:
            raise RuntimeError(
                "Broker returned invalid market data"
            )

        return result


# ============================================================
# 12. MARKET DATA MANAGER
# ============================================================

class MarketDataManager:

    def __init__(
        self,
        provider: Optional[MarketDataProvider] = None,
    ):

        self.provider = (
            provider
            if provider is not None
            else YahooProvider()
        )

        self.cache = {}

        self.provider_name = type(
            self.provider
        ).__name__

    def clear_cache(self):

        self.cache.clear()

    
    def get_data(
        self,
        symbol: str,
        timeframe: str,
        force_refresh: bool = False,
    ) -> MarketDataResult:

        try:
            symbol = normalize_symbol(symbol)

            if timeframe not in TIMEFRAME_INTERVALS:
                raise ValueError(
                    f"Unsupported timeframe: {timeframe}"
                )

            cache_key = (
                symbol,
                timeframe,
                self.provider_name,
            )

            cached = self.cache.get(cache_key)
            current_time = time.time()
            ttl = CACHE_TTL_SECONDS[timeframe]

            use_cache = (
                cached is not None
                and not force_refresh
                and current_time - cached["time"] < ttl
                and isinstance(
                    cached.get("data"),
                    pd.DataFrame,
                )
                and not cached["data"].empty
            )

            if use_cache:
                frame = cached["data"].copy()
                data_source = "CACHE"

            else:
                frame = self.provider.fetch(
                    symbol,
                    timeframe,
                )

                if (
                    frame is None
                    or not isinstance(frame, pd.DataFrame)
                    or frame.empty
                ):
                    raise RuntimeError(
                        "Provider returned empty market data"
                    )

                frame = clean_ohlcv(frame)

                if frame.empty:
                    raise RuntimeError(
                        "Invalid OHLCV market data"
                    )

                self.cache[cache_key] = {
                    "time": time.time(),
                    "data": frame.copy(),
                }

                data_source = "LIVE"

            frame = completed_candles(
                frame,
                timeframe,
            )

            if frame.empty:
                raise RuntimeError(
                    "No completed candles available"
                )

            freshness = check_data_freshness(
                frame,
                timeframe,
            )

            latest = normalize_timestamp(
                frame.index[-1]
            )

            return MarketDataResult(
                symbol=symbol,
                timeframe=timeframe,
                provider=self.provider_name,
                success=True,
                message=(
                    f"{data_source}: {freshness['reason']}"
                ),
                data=frame,
                fetched_at=now_ist().isoformat(),
                latest_candle=latest.isoformat(),
                age_minutes=freshness.get(
                    "age_minutes"
                ),
                is_fresh=freshness["fresh"],
            )

        except Exception as exc:

            logger.exception(
                "Market data failure: %s %s",
                symbol,
                timeframe,
            )

            return MarketDataResult(
                symbol=str(symbol),
                timeframe=str(timeframe),
                provider=self.provider_name,
                success=False,
                message=str(exc),
    )
            


# ============================================================
# 13. MULTI-TIMEFRAME DATA ACCESS
# ============================================================

def get_multi_timeframe_data(
    manager: MarketDataManager,
    symbol: str,
    force_refresh: bool = False,
) -> Dict[str, MarketDataResult]:

    results = {}

    for timeframe in ["1h", "15m", "5m"]:

        results[timeframe] = manager.get_data(
            symbol=symbol,
            timeframe=timeframe,
            force_refresh=force_refresh,
        )

    return results


# ============================================================
# 14. ENGINE STATUS
# ============================================================

def market_data_status(
    manager: MarketDataManager,
) -> Dict[str, Any]:

    return {
        "engine": ENGINE_NAME,
        "version": ENGINE_VERSION,
        "provider": manager.provider_name,
        "supported_timeframes": list(
            TIMEFRAME_INTERVALS.keys()
        ),
        "status": (
            "PROVIDER CONFIGURED"
            if manager.provider is not None
            else "PROVIDER MISSING"
        ),
        "live_broker_connected": isinstance(
            manager.provider,
            BrokerProvider,
        ) and manager.provider.adapter is not None,
    }


# ============================================================
# 15. DEFAULT MANAGER
# ============================================================

market_data_manager = MarketDataManager()


def get_market_data(
    symbol: str,
    timeframe: str,
    force_refresh: bool = False,
) -> MarketDataResult:

    return market_data_manager.get_data(
        symbol=symbol,
        timeframe=timeframe,
        force_refresh=force_refresh,
)
          
