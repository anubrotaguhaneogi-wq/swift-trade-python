"""SWIFT TRADE | Dynamic Market Data Engine v2.1
Provider-agnostic market data layer for NSE scanners.
Only completed candles are returned. This module never places orders.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime, time as dt_time, timedelta
from typing import Any, Dict, Optional

import numpy as np
import pandas as pd

try:
    import yfinance as yf
except ImportError:
    yf = None

# -----------------------------------------------------------------------------
# 1. CONFIGURATION
# -----------------------------------------------------------------------------
ENGINE_NAME = "SWIFT TRADE MARKET DATA"
ENGINE_VERSION = "2.1.0"
IST = "Asia/Kolkata"

MARKET_OPEN = dt_time(9, 15)
MARKET_CLOSE = dt_time(15, 30)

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

REQUIRED_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]

BAR_MINUTES = {
    "1m": 1,
    "5m": 5,
    "15m": 15,
    "1h": 60,
}

MAX_DATA_AGE_MINUTES = {
    "1m": 5,
    "5m": 12,
    "15m": 35,
    "1h": 100,
    "1d": 1560,
}

CACHE_TTL_SECONDS = {
    "1m": 15,
    "5m": 30,
    "15m": 60,
    "1h": 120,
    "1d": 300,
}

YAHOO_MAX_ATTEMPTS = 3
YAHOO_TIMEOUT_SECONDS = 20
RETRY_BASE_SECONDS = 1.0

# Optional comma-separated YYYY-MM-DD list from environment

# NSE Capital Market trading holidays for 2027
NSE_HOLIDAYS = {
    "2027-01-26",  # Republic Day
    "2027-03-10",  # Id-Ul-Fitr
    "2027-03-22",  # Holi
    "2027-03-26",  # Good Friday
    "2027-04-14",  # Ambedkar Jayanti
    "2027-04-15",  # Ram Navami
    "2027-04-19",  # Mahavir Jayanti
    "2027-05-17",  # Bakri Id
    "2027-06-16",  # Muharram
    "2027-10-29",  # Diwali Laxmi Pujan
} | {
    value.strip()
    for value in os.getenv("NSE_HOLIDAYS", "").split(",")
    if value.strip()
}




logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("swift_trade.market_data")


# -----------------------------------------------------------------------------
# 2. RESULT MODEL
# -----------------------------------------------------------------------------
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
    data_source: Optional[str] = None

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
            "data_source": self.data_source,
        }


# -----------------------------------------------------------------------------
# 3. TIME AND NSE SESSION HELPERS
# -----------------------------------------------------------------------------
def now_ist() -> pd.Timestamp:
    return pd.Timestamp.now(tz=IST)


def normalize_timestamp(value: Any) -> pd.Timestamp:
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        return ts.tz_localize(IST)
    return ts.tz_convert(IST)


def _as_date(value: Any) -> date:
    return normalize_timestamp(value).date()


def is_nse_trading_day(day: date) -> bool:
    return day.weekday() < 5 and day.isoformat() not in NSE_HOLIDAYS


def _previous_trading_day(day: date) -> date:
    candidate = day - timedelta(days=1)
    for _ in range(15):
        if is_nse_trading_day(candidate):
            return candidate
        candidate -= timedelta(days=1)
    return day - timedelta(days=1)


def _session_open(day: date) -> pd.Timestamp:
    return pd.Timestamp(datetime.combine(day, MARKET_OPEN), tz=IST)


def _session_close(day: date) -> pd.Timestamp:
    return pd.Timestamp(datetime.combine(day, MARKET_CLOSE), tz=IST)


def _latest_expected_close(current: pd.Timestamp, timeframe: str) -> pd.Timestamp:
    """Return expected close time of latest completed regular-session candle."""
    current = normalize_timestamp(current)
    day = current.date()

    if timeframe == "1d":
        if is_nse_trading_day(day) and current >= _session_close(day):
            return _session_close(day)

        prior = _previous_trading_day(day)
        return _session_close(prior)

    minutes = BAR_MINUTES[timeframe]

    def previous_session_close() -> pd.Timestamp:
        prior = _previous_trading_day(day)
        count = (15 * 60 + 30 - (9 * 60 + 15)) // minutes
        return _session_open(prior) + pd.Timedelta(minutes=count * minutes)

    if not is_nse_trading_day(day) or current < _session_open(day):
        return previous_session_close()

    elapsed = (current - _session_open(day)).total_seconds() / 60
    completed_count = int(elapsed // minutes)

    if completed_count <= 0:
        return previous_session_close()

    close = _session_open(day) + pd.Timedelta(
        minutes=completed_count * minutes
    )

    return min(close, _session_close(day))


def normalize_symbol(symbol: str) -> str:
    if not isinstance(symbol, str):
        raise ValueError("Symbol must be text")
    value = symbol.strip().upper()
    if not value:
        raise ValueError("Symbol cannot be empty")
    return value


def yahoo_symbol(symbol: str) -> str:
    value = normalize_symbol(symbol)
    if value.startswith("^") or value.endswith((".NS", ".BO")):
        return value
    return f"{value}.NS"


# -----------------------------------------------------------------------------
# 4. OHLCV VALIDATION AND NORMALIZATION
# -----------------------------------------------------------------------------
def validate_ohlcv(frame: Optional[pd.DataFrame]) -> bool:
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return False

    if not all(col in frame.columns for col in REQUIRED_COLUMNS):
        return False

    try:
        values = frame[REQUIRED_COLUMNS].to_numpy(dtype=float)
    except (TypeError, ValueError):
        return False

    if not np.isfinite(values).all():
        return False

    if (frame["Volume"] < 0).any():
        return False

    if (frame["High"] < frame["Low"]).any():
        return False
    return True
 
def clean_ohlcv(
    frame: Optional[pd.DataFrame],
) -> pd.DataFrame:

    if frame is None or frame.empty:
        return pd.DataFrame()

    df = frame.copy()

    if isinstance(df.columns, pd.MultiIndex):
        selected_level = None

        for level in range(df.columns.nlevels):
            names = {
                str(v).strip().title()
                for v in df.columns.get_level_values(level)
            }

            if set(REQUIRED_COLUMNS).issubset(names):
                selected_level = level
                break

        if selected_level is None:
            return pd.DataFrame()

        df.columns = df.columns.get_level_values(selected_level)

    df.columns = [
        str(col).strip().title()
        for col in df.columns
    ]

    df = df.rename(columns={"Adj Close": "Close"})

    if not all(col in df.columns for col in REQUIRED_COLUMNS):
        return pd.DataFrame()

    df = df[REQUIRED_COLUMNS].copy()

    for col in REQUIRED_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.replace([np.inf, -np.inf], np.nan)
    df = df.dropna(subset=REQUIRED_COLUMNS)

    if df.empty:
        return pd.DataFrame()

    df.index = pd.to_datetime(df.index, errors="coerce")
    df = df[~df.index.isna()]

    if df.empty:
        return pd.DataFrame()

    if df.index.tz is None:
        df.index = df.index.tz_localize(
            IST,
            ambiguous="NaT",
            nonexistent="NaT",
        )
    else:
        df.index = df.index.tz_convert(IST)

    df = df[~df.index.isna()]
    df = df[~df.index.duplicated(keep="last")]
    df = df.sort_index()

    if not validate_ohlcv(df):
        return pd.DataFrame()

    return df
    

def _flatten_yahoo_columns(frame: pd.DataFrame) -> pd.DataFrame:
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
        
            

        

    df.columns = [str(col).strip().title() for col in df.columns]

    if "Close" not in df.columns and "Adj Close" in df.columns:
        df = df.rename(columns={"Adj Close": "Close"})

    return df


def clean_ohlcv(frame: Optional[pd.DataFrame]) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return pd.DataFrame(columns=REQUIRED_COLUMNS)

    try:
        df = _flatten_yahoo_columns(frame)
    except (ValueError, TypeError, KeyError) as exc:
        logger.warning("Column normalization failed: %s", exc)
        return pd.DataFrame(columns=REQUIRED_COLUMNS)

    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        logger.warning("Missing OHLCV columns: %s", missing)
        return pd.DataFrame(columns=REQUIRED_COLUMNS)

    df = df[REQUIRED_COLUMNS].copy()

    for col in REQUIRED_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.replace([np.inf, -np.inf], np.nan)
    df = df.dropna(subset=REQUIRED_COLUMNS)

    if df.empty:
        return pd.DataFrame(columns=REQUIRED_COLUMNS)

    try:
        idx = pd.to_datetime(df.index, errors="coerce")
        df.index = pd.DatetimeIndex(idx)

        if df.index.tz is None:
            df.index = df.index.tz_localize(IST, ambiguous="NaT", nonexistent="NaT")
        else:
            df.index = df.index.tz_convert(IST)
    except (TypeError, ValueError) as exc:
        logger.warning("Timestamp normalization failed: %s", exc)
        return pd.DataFrame(columns=REQUIRED_COLUMNS)

    df = df[~df.index.isna()]
    df = df[~df.index.duplicated(keep="last")]
    df = df.sort_index()

    # Final OHLC consistency filter
    df = df[
        (df["High"] >= df[["Open", "Close", "Low"]].max(axis=1))
        & (df["Low"] <= df[["Open", "Close", "High"]].min(axis=1))
        & (df["Volume"] >= 0)
    ]

    if not validate_ohlcv(df):
        return pd.DataFrame(columns=REQUIRED_COLUMNS)

    return df
    # -----------------------------------------------------------------------------
# 5. COMPLETED CANDLE AND FRESHNESS ENGINE
# -----------------------------------------------------------------------------
def completed_candles(
    frame: pd.DataFrame,
    timeframe: str,
    current: Optional[pd.Timestamp] = None,
) -> pd.DataFrame:
    if timeframe not in TIMEFRAME_INTERVALS or not isinstance(frame, pd.DataFrame) or frame.empty:
        return pd.DataFrame(columns=REQUIRED_COLUMNS)

    df = clean_ohlcv(frame)
    if df.empty:
        return df

    current = normalize_timestamp(current or now_ist())

    if timeframe == "1d":
        mask = []
        for candle_day in df.index.date:
            close = _session_close(candle_day)
            mask.append(is_nse_trading_day(candle_day) and current >= close)
        return df.loc[mask].copy()

    minutes = BAR_MINUTES[timeframe]
    duration = pd.Timedelta(minutes=minutes)
    close_times = df.index + duration

    # Keep only regular NSE-session bars that are fully completed
    session_starts = [
        _session_open(ts.date()) <= ts < _session_close(ts.date())
        and is_nse_trading_day(ts.date())
        for ts in df.index
    ]

    session_ends = [
        min(_session_close(ts.date()), ts + duration) == ts + duration
        for ts in df.index
    ]

    mask = (
        (close_times <= current)
        & np.asarray(session_starts)
        & np.asarray(session_ends)
    )

    return df.loc[mask].copy()


def check_data_freshness(
    frame: pd.DataFrame,
    timeframe: str,
    current: Optional[pd.Timestamp] = None,
) -> Dict[str, Any]:
    if timeframe not in TIMEFRAME_INTERVALS:
        return {"fresh": False, "reason": "Unsupported timeframe"}

    if not isinstance(frame, pd.DataFrame) or frame.empty:
        return {"fresh": False, "reason": "No market data"}

    current = normalize_timestamp(current or now_ist())
    latest = normalize_timestamp(frame.index[-1])

    if timeframe == "1d":
        latest_close = _session_close(latest.date())
    else:
        latest_close = latest + pd.Timedelta(minutes=BAR_MINUTES[timeframe])

    expected_close = _latest_expected_close(current, timeframe)

    lag_minutes = max(0.0, (expected_close - latest_close).total_seconds() / 60)
    limit = MAX_DATA_AGE_MINUTES[timeframe]

    fresh = latest_close <= current and lag_minutes <= limit

    return {
        "fresh": bool(fresh),
        "age_minutes": round(max(0.0, (current - latest_close).total_seconds() / 60), 2),
        "lag_minutes": round(lag_minutes, 2),
        "maximum_age_minutes": limit,
        "latest_candle": latest.isoformat(),
        "candle_close": latest_close.isoformat(),
        "expected_latest_close": expected_close.isoformat(),
        "reason": (
            "Data is current within configured tolerance"
            if fresh
            else "Data is stale or missing expected candles"
        ),
    }


# -----------------------------------------------------------------------------
# 6. PROVIDER INTERFACES
# -----------------------------------------------------------------------------
class MarketDataProvider(ABC):
    @abstractmethod
    def fetch(self, symbol: str, timeframe: str) -> pd.DataFrame:
        raise NotImplementedError


class YahooProvider(MarketDataProvider):
    def fetch(self, symbol: str, timeframe: str) -> pd.DataFrame:
        if timeframe not in TIMEFRAME_INTERVALS:
            raise ValueError(f"Unsupported timeframe: {timeframe}")

        if yf is None:
            raise RuntimeError(
                "yfinance is not installed; install it with: pip install yfinance"
            )

        ticker = yahoo_symbol(symbol)
        last_error: Optional[Exception] = None

        for attempt in range(YAHOO_MAX_ATTEMPTS):
            try:
                logger.info(
                    "Yahoo download %s %s attempt %s/%s",
                    ticker, timeframe, attempt + 1, YAHOO_MAX_ATTEMPTS,
                )

                raw = yf.download(
                    ticker,
                    period=YAHOO_PERIODS[timeframe],
                    interval=TIMEFRAME_INTERVALS[timeframe],
                    auto_adjust=False,
                    progress=False,
                    threads=False,
                    timeout=YAHOO_TIMEOUT_SECONDS,
                )

                if raw is None or raw.empty:
                    raise RuntimeError(f"No Yahoo data returned for {ticker}")

                cleaned = clean_ohlcv(raw)
                if cleaned.empty:
                    raise RuntimeError(f"Yahoo returned invalid OHLCV for {ticker}")

                return cleaned

            except Exception as exc:
                last_error = exc
                logger.warning(
                    "Yahoo attempt %s failed for %s: %s",
                    attempt + 1, ticker, exc,
                )
                if attempt < YAHOO_MAX_ATTEMPTS - 1:
                    time.sleep(RETRY_BASE_SECONDS * (attempt + 1))

        raise RuntimeError(
            f"Yahoo download failed for {ticker} after {YAHOO_MAX_ATTEMPTS} attempts: {last_error}"
        ) from last_error


class BrokerProvider(MarketDataProvider):
    def __init__(self, adapter: Any = None):
        self.adapter = adapter

    def fetch(self, symbol: str, timeframe: str) -> pd.DataFrame:
        if self.adapter is None or not callable(getattr(self.adapter, "fetch_ohlcv", None)):
            raise RuntimeError("Broker adapter must provide fetch_ohlcv(symbol, timeframe)")

        if timeframe not in TIMEFRAME_INTERVALS:
            raise ValueError(f"Unsupported timeframe: {timeframe}")

        raw = self.adapter.fetch_ohlcv(
            symbol=normalize_symbol(symbol),
            timeframe=timeframe,
        )

        cleaned = clean_ohlcv(raw)
        if cleaned.empty:
            raise RuntimeError("Broker returned invalid or empty OHLCV data")

        return cleaned
        # -----------------------------------------------------------------------------
# 7. MARKET DATA MANAGER AND CACHE
# -----------------------------------------------------------------------------
class MarketDataManager:
    def __init__(self, provider: Optional[MarketDataProvider] = None):
        self.provider = provider if provider is not None else YahooProvider()
        self.provider_name = type(self.provider).__name__
        self.cache: Dict[tuple, Dict[str, Any]] = {}
        self._lock = threading.RLock()

    def clear_cache(
        self,
        symbol: Optional[str] = None,
        timeframe: Optional[str] = None,
    ) -> None:
        with self._lock:
            if symbol is None and timeframe is None:
                self.cache.clear()
                return

            
        with self._lock:
            normalized = (
                normalize_symbol(symbol)
                if symbol is not None
                else None
            )

            keys = [
                key for key in self.cache
                if (normalized is None or key[0] == normalized)
                and (timeframe is None or key[1] == timeframe)
            ]

            for key in keys:
                self.cache.pop(key, None)
                
    def _get_cached(self, key: tuple, ttl: int) -> Optional[pd.DataFrame]:
        with self._lock:
            item = self.cache.get(key)
            if not item or time.time() - item["time"] >= ttl:
                return None
            cached = item.get("data")
            if not isinstance(cached, pd.DataFrame) or cached.empty:
                return None
            return cached.copy()

    def _store_cache(self, key: tuple, frame: pd.DataFrame) -> None:
        with self._lock:
            self.cache[key] = {
                "time": time.time(),
                "data": frame.copy(),
            }

    def get_data(
        self,
        symbol: str,
        timeframe: str,
        force_refresh: bool = False,
    ) -> MarketDataResult:
        safe_symbol = str(symbol)

        try:
            safe_symbol = normalize_symbol(symbol)

            if timeframe not in TIMEFRAME_INTERVALS:
                raise ValueError(f"Unsupported timeframe: {timeframe}")

            key = (safe_symbol, timeframe, self.provider_name)

            frame = None if force_refresh else self._get_cached(
                key, CACHE_TTL_SECONDS[timeframe]
            )

            source = "CACHE" if frame is not None else "LIVE"

            if frame is None:
                raw = self.provider.fetch(safe_symbol, timeframe)
                frame = clean_ohlcv(raw)

                if frame.empty:
                    raise RuntimeError("Provider returned no valid OHLCV data")

                self._store_cache(key, frame)

            # Only completed candles are returned
            frame = completed_candles(frame, timeframe)

            if frame.empty:
                raise RuntimeError("No completed NSE-session candles available")

            freshness = check_data_freshness(frame, timeframe)
            latest = normalize_timestamp(frame.index[-1])

            # FAIL CLOSED: stale data is never passed to scanners
            if not freshness["fresh"]:
                return MarketDataResult(
                    symbol=safe_symbol,
                    timeframe=timeframe,
                    provider=self.provider_name,
                    success=False,
                    message=f"STALE DATA BLOCKED: {freshness['reason']}",
                    data=None,
                    fetched_at=now_ist().isoformat(),
                    latest_candle=latest.isoformat(),
                    age_minutes=freshness.get("age_minutes"),
                    is_fresh=False,
                    data_source=source,
                )

            return MarketDataResult(
                symbol=safe_symbol,
                timeframe=timeframe,
                provider=self.provider_name,
                success=True,
                message=f"{source}: {freshness['reason']}",
                data=frame,
                fetched_at=now_ist().isoformat(),
                latest_candle=latest.isoformat(),
                age_minutes=freshness.get("age_minutes"),
                is_fresh=True,
                data_source=source,
            )

        except Exception as exc:
            logger.exception("Market data failure: %s %s", safe_symbol, timeframe)
            return MarketDataResult(
                symbol=safe_symbol,
                timeframe=str(timeframe),
                provider=self.provider_name,
                success=False,
                message=str(exc),
                data=None,
                fetched_at=now_ist().isoformat(),
                is_fresh=False,
            )


# -----------------------------------------------------------------------------
# 8. PUBLIC API - KEEP THESE NAMES FOR SCANNER COMPATIBILITY
# -----------------------------------------------------------------------------
market_data_manager = MarketDataManager()


def get_market_data(
    symbol: str,
    timeframe: str,
    force_refresh: bool = False,
) -> MarketDataResult:
    return market_data_manager.get_data(symbol, timeframe, force_refresh)


def get_multi_timeframe_data(
    manager: MarketDataManager,
    symbol: str,
    force_refresh: bool = False,
) -> Dict[str, MarketDataResult]:
    return {
        timeframe: manager.get_data(symbol, timeframe, force_refresh)
        for timeframe in ("1h", "15m", "5m")
    }


def market_data_status(manager: MarketDataManager) -> Dict[str, Any]:
    provider = getattr(manager, "provider", None)
    return {
        "engine": ENGINE_NAME,
        "version": ENGINE_VERSION,
        "provider": getattr(manager, "provider_name", "UNKNOWN"),
        "supported_timeframes": list(TIMEFRAME_INTERVALS),
        "status": "PROVIDER CONFIGURED" if provider is not None else "PROVIDER MISSING",
        "live_broker_connected": (
            isinstance(provider, BrokerProvider) and provider.adapter is not None
        ),
        "cache_entries": len(getattr(manager, "cache", {})),
    }
# -----------------------------------------------------------------------------
# 9. QUICK SELF-TEST (optional – remove in production if not needed)
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    print("=" * 60)
    print(f"{ENGINE_NAME} v{ENGINE_VERSION}")
    print("=" * 60)

    status = market_data_status(market_data_manager)
    for k, v in status.items():
        print(f"{k:25}: {v}")

    print("\nTesting RELIANCE 15m ...")
    result = get_market_data("RELIANCE", "15m")
    print(f"Success     : {result.success}")
    print(f"Message     : {result.message}")
    print(f"Fresh       : {result.is_fresh}")
    print(f"Latest      : {result.latest_candle}")
    print(f"Age (min)   : {result.age_minutes}")
    
    if result.success and result.data is not None:
        print(f"Candles     : {len(result.data)}")
        print(result.data.tail(3))
        
        
