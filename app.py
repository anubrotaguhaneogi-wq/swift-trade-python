# ============================================================
# SWIFT TRADE - SINGLE FILE EDITION
# Paste PART 1, PART 2, and PART 3 in order into app.py.
# This version keeps the existing Daily + 1H quality-filter logic.
# ============================================================

# ========================= PART 1/3 =========================
# IMPORTS, CONFIGURATION, DATA ENGINE, INDICATORS

from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st
import yfinance as yf


# ------------------------- CONFIG ----------------------------

APP_TITLE = "Swift Trade | Professional Stock Scanner"
APP_CAPTION = "Educational Multi-Timeframe Quality Filter · Not a Buy Signal"

IST = "Asia/Kolkata"

EMA_FAST = 20
EMA_SLOW = 50

RSI_PERIOD = 14
RSI_MIN = 48
RSI_MAX = 72

VOLUME_MA_PERIOD = 20
VOLUME_MULTIPLIER = 1.15

MIN_DAILY_BARS = 60
MIN_HOURLY_BARS = 60

YF_PERIODS = {
    "1d": "9mo",
    "1h": "3mo",
}

NIFTY_SYMBOL = "^NSEI"

# --- NSE EQUITY HOLIDAYS 2026 ---
NSE_HOLIDAYS_2026 = {
    "2026-01-15",
    "2026-01-26",
    "2026-03-03",
    "2026-03-26",
    "2026-03-31",
    "2026-04-03",
    "2026-04-14",
    "2026-05-01",
    "2026-05-28",
    "2026-06-26",
    "2026-09-14",
    "2026-10-02",
    "2026-10-20",
    "2026-11-10",
    "2026-11-24",
    "2026-12-25",
}

SECTORS = {
    "Bank": [
        "HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK",
        "KOTAKBANK", "INDUSINDBK", "FEDERALBNK", "BANDHANBNK",
    ],
    "IT": [
        "TCS", "INFY", "HCLTECH", "WIPRO", "TECHM",
       "LTM", "PERSISTENT", "COFORGE", "MPHASIS", 
    ],
    "Auto": [
        "MARUTI", "M&M", "BAJAJ-AUTO", "EICHERMOT",
        "HEROMOTOCO", "TVSMOTOR", "ASHOKLEY", "BALKRISIND",
    ],
    "Pharma": [
        "SUNPHARMA", "DRREDDY", "CIPLA", "DIVISLAB",
        "LUPIN", "AUROPHARMA", "BIOCON", "TORNTPHARM",
    ],
    "Energy": [
        "RELIANCE", "ONGC", "COALINDIA", "NTPC",
        "POWERGRID", "BPCL", "IOC", "GAIL",
    ],
    "FMCG": [
        "ITC", "HINDUNILVR", "NESTLEIND", "BRITANNIA",
        "DABUR", "MARICO", "TATACONSUM", "GODREJCP",
    ],
    "Metal": [
        "TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL",
        "NMDC", "SAIL", "JINDALSTEL", "NATIONALUM",
    ],
    "PSU & Defence": [
        "BEL", "HAL", "IRFC", "RVNL", "RECLTD",
        "PFC", "BHEL", "MAZDOCK", "BDL", "COCHINSHIP",
    ],
    "Capital Goods & Infra": [
        "LT", "SIEMENS", "ABB", "HAVELLS", "POLYCAB",
        "DIXON", "CGPOWER", "KEI",
    ],
    "Others": [
        "ASIANPAINT", "TITAN", "TRENT", "ADANIENT",
        "ULTRACEMCO", "PIDILITIND", "BERGEPAINT", "PAGEIND",
    ],
}

OHLCV = ["Open", "High", "Low", "Close", "Volume"]

THEME = {
    "bg": "#0b1420",
    "card_bg": "#111d2e",
    "card_border": "#1e334d",
    "accent": "#00c853",
    "accent_dim": "#00a844",
    "text": "#e8f0f8",
    "text_muted": "#8fa4bc",
    "danger": "#ff5252",
    "warning": "#ffb300",
}


# ---------------------- DATA ENGINE --------------------------

def now_ist() -> pd.Timestamp:
    """Return current time in India Standard Time."""
    return pd.Timestamp.now(tz=IST)



def format_data_age(age: pd.Timedelta) -> str:
    """Format data age into days, hours, minutes and seconds."""

    if pd.isna(age):
        return "Unknown"

    total_seconds = max(0, int(age.total_seconds()))

    days, remaining = divmod(total_seconds, 86400)
    hours, remaining = divmod(remaining, 3600)
    minutes, seconds = divmod(remaining, 60)

    if days > 0:
        return f"{days}d {hours}h {minutes}m {seconds}s"

    return f"{hours}h {minutes}m {seconds}s"
def to_ist_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Convert an intraday dataframe index to IST."""
    if frame is None or frame.empty:
        return pd.DataFrame(columns=OHLCV)

    out = frame.copy()
    idx = pd.DatetimeIndex(out.index)

    if idx.tz is None:
        # Yahoo intraday timestamps are expected to represent UTC if naive.
        idx = idx.tz_localize("UTC").tz_convert(IST)
    else:
        idx = idx.tz_convert(IST)

    out.index = idx
    return out.sort_index()


def clean_ohlcv(frame: pd.DataFrame) -> pd.DataFrame:
    """Validate and clean OHLCV rows without changing their timestamps."""
    if frame is None or frame.empty:
        return pd.DataFrame(columns=OHLCV)

    df = frame.copy()

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    required = [col for col in OHLCV if col in df.columns]
    if len(required) < 4:
        return pd.DataFrame(columns=OHLCV)

    df = df[required].apply(pd.to_numeric, errors="coerce")
    df = df.dropna(subset=["Open", "High", "Low", "Close"])

    if "Volume" not in df.columns:
        df["Volume"] = 0

    df["Volume"] = df["Volume"].fillna(0).clip(lower=0)

    valid = (
        (df[["Open", "High", "Low", "Close"]] > 0).all(axis=1)
        & (df["High"] >= df[["Open", "Close"]].max(axis=1))
        & (df["Low"] <= df[["Open", "Close"]].min(axis=1))
        & (df["High"] >= df["Low"])
    )

    df = df.loc[valid].copy()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df


def extract_symbol(raw: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """Extract one ticker from yfinance's single- or multi-ticker result."""
    if raw is None or raw.empty:
        return pd.DataFrame(columns=OHLCV)

    if isinstance(raw.columns, pd.MultiIndex):
        levels = raw.columns.get_level_values

        if ticker in levels(-1):
            part = raw.xs(ticker, axis=1, level=-1, drop_level=True)
        elif ticker in levels(0):
            part = raw.xs(ticker, axis=1, level=0, drop_level=True)
        else:
            return pd.DataFrame(columns=OHLCV)
    else:
        part = raw

    return clean_ohlcv(part)


@st.cache_data(ttl=300, show_spinner=False)
def download_market_data(
    symbols: Tuple[str, ...],
    interval: str,
    period: str,
    cache_bucket: int,
) -> Dict[str, pd.DataFrame]:
    """Download market data and return a dictionary keyed by NSE symbol."""
    if not symbols:
        return {}

    tickers = [
        f"{symbol}.NS" if not symbol.startswith("^") else symbol
        for symbol in symbols
    ]

    try:
        raw = yf.download(
            tickers=tickers,
            period=period,
            interval=interval,
            group_by="ticker",
            auto_adjust=False,
            actions=False,
            progress=False,
            threads=True,
            prepost=False,
        )
    except Exception as exc:
        return {"__ERROR__": str(exc)}

    if raw is None or raw.empty:
        return {"__ERROR__": f"No data returned for interval {interval}"}

    result: Dict[str, pd.DataFrame] = {}

    for symbol, ticker in zip(symbols, tickers):
        try:
            frame = extract_symbol(raw, ticker)
            if not frame.empty:
                if interval != "1d":
                    frame = to_ist_frame(frame)
              
                # Record actual application-side fetch time.
                frame.attrs["yahoo_fetched_at_ist"] = (
                now_ist().isoformat()
                    )
    
                result[symbol] = frame
        except Exception:
            continue

    return result


def fetch_interval(
    symbols: List[str],
    interval: str,
) -> Dict[str, pd.DataFrame]:
    """Fetch an interval with a time bucket in the cache key."""
    seconds = 86400 if interval == "1d" else 3600
    cache_bucket = int(time.time() // seconds)

    return download_market_data(
        tuple(symbols),
        interval,
        YF_PERIODS.get(interval, "3mo"),
        cache_bucket,
    )


def completed_hourly_candles(
    frame: pd.DataFrame,
    current: pd.Timestamp,
) -> pd.DataFrame:
    """Keep only completed 1H candles within the regular NSE session."""
    if frame is None or frame.empty:
        return pd.DataFrame(columns=OHLCV)

    df = to_ist_frame(frame)
    idx = pd.DatetimeIndex(df.index)

    session_open = idx.normalize() + pd.Timedelta(hours=9, minutes=15)
    session_close = idx.normalize() + pd.Timedelta(hours=15, minutes=30)

    in_session = (idx >= session_open) & (idx < session_close)

    candle_end = idx + pd.Timedelta(hours=1)
    candle_end = pd.DatetimeIndex(
        [min(end, close) for end, close in zip(candle_end, session_close)]
    )

    return df.loc[in_session & (candle_end <= current)].copy()



def check_hourly_freshness(
    frame: pd.DataFrame,
    current: pd.Timestamp,
) -> Tuple[bool, str]:
    """Validate hourly data against the latest NSE session."""

    if frame is None or frame.empty:
        return False, "Hourly data unavailable"

    current = pd.Timestamp(current)
    if current.tzinfo is None:
        current = current.tz_localize(IST)
    else:
        current = current.tz_convert(IST)

    df = frame.sort_index()
    latest = pd.Timestamp(df.index[-1])

    if latest.tzinfo is None:
        latest = latest.tz_localize(IST)
    else:
        latest = latest.tz_convert(IST)

    market_open = pd.Timestamp("09:15").time()
    market_close = pd.Timestamp("15:30").time()
    current_time = current.time()

    is_trading_day = (
        current.weekday() < 5
        and current.strftime("%Y-%m-%d") not in NSE_HOLIDAYS_2026
    )

    market_open_now = (
        is_trading_day
        and market_open <= current_time < market_close
    )

 
    candidate = current.normalize()

    # Before 10:15, use the previous completed trading session.
    if (
        not is_trading_day
        or current_time < pd.Timestamp("10:15").time()
    ):
        candidate -= pd.Timedelta(days=1)

    while (
        candidate.weekday() >= 5
        or candidate.strftime("%Y-%m-%d") in NSE_HOLIDAYS_2026
    ):
        candidate -= pd.Timedelta(days=1)

    expected_date = (
        current.date()
        if is_trading_day
        and current_time >= pd.Timestamp("10:15").time()
        else candidate.date()
    )
    
    

    if latest.date() != expected_date:
        if market_open_now and current_time < pd.Timestamp("10:15").time():
            return False, "Waiting for first completed 1H candle"

        return False, f"Hourly data not from expected session: {expected_date}"

    session_close = latest.normalize() + pd.Timedelta(
        hours=15, minutes=30
    )
    latest_end = min(
        latest + pd.Timedelta(hours=1),
        session_close,
    )

    age = current - latest_end

    if age < pd.Timedelta(0):
        return False, "Invalid future hourly candle"

    
    if (
        market_open_now
        and expected_date == current.date()
        and age > pd.Timedelta(minutes=90)
    ):
        return False, f"Stale hourly data: {age}"
        

    return True, (
        "Current session hourly data fresh"
        if expected_date == current.date()
        else "Last completed session data"
    )
    
    

# ---------------------- INDICATORS ---------------------------

def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(
        span=period,
        adjust=False,
        min_periods=period,
    ).mean()


def rsi(series: pd.Series, period: int = RSI_PERIOD) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False,
    ).mean()

    avg_loss = loss.ewm(
        alpha=1 / period,
        min_periods=period,
        adjust=False,
    ).mean()

    rs = avg_gain / avg_loss.replace(0, 1e-10)
    return 100 - (100 / (1 + rs))





def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Add EMA20, EMA50, RSI and Volume SMA columns."""
    if df is None or df.empty or len(df) < 30:
        return df

    out = df.copy()
    out["EMA20"] = ema(out["Close"], EMA_FAST)
    out["EMA50"] = ema(out["Close"], EMA_SLOW)
    out["RSI"] = rsi(out["Close"], RSI_PERIOD)
    
    return out
# ========================= PART 2/3 =========================
# SCANNER LOGIC

def build_symbol_sector(
    selected_sectors: List[str],
    sectors: dict,
) -> Dict[str, str]:
    mapping: Dict[str, str] = {}

    for sector in selected_sectors:
        for symbol in sectors.get(sector, []):
            mapping.setdefault(symbol, sector)

    return mapping



def check_nifty_trend(
    daily_nifty: Optional[pd.DataFrame],
) -> Tuple[bool, str]:
    """Check Nifty trend using completed daily candles only."""
    if daily_nifty is None or daily_nifty.empty:
        return False, "Nifty data unavailable - filter blocked"

    df = clean_ohlcv(daily_nifty)

    if df.empty:
        return False, "Nifty data unavailable - filter blocked"

    current = now_ist()
    idx = pd.DatetimeIndex(df.index)

    if idx.tz is not None:
        idx = idx.tz_convert(IST).tz_localize(None)

    df.index = idx.normalize()
    df = df[~df.index.duplicated(keep="last")]
    df = df[df.index.date < current.date()]

    if len(df) < 55:
        return False, "Insufficient completed Nifty daily data"

    df = add_indicators(df)
    last = df.iloc[-1]

    if pd.isna(last["EMA20"]) or pd.isna(last["EMA50"]):
        return False, "Nifty EMA incomplete - filter blocked"

    uptrend = last["Close"] > last["EMA20"] > last["EMA50"]

    if uptrend:
        return True, "Nifty in uptrend"

    return False, "Nifty not in clear uptrend"


def analyze_stock(
    symbol: str,
    sector: str,
    daily_raw: pd.DataFrame,
    hourly_raw: pd.DataFrame,
    current: pd.Timestamp,
    nifty_ok: bool,
) -> Tuple[Optional[dict], Optional[str]]:
    """
    Existing quality-filter rules are intentionally preserved.

    PASS requires a score of at least 4 out of 5:
    1. Daily Close > EMA20 > EMA50
    2. Latest completed 1H Close > EMA20 > EMA50
    3. 1H RSI between RSI_MIN and RSI_MAX
    4. 1H Volume >= VOLUME_MULTIPLIER x 1H Volume SMA
    5. Nifty market context is acceptable
    """
    if daily_raw is None or daily_raw.empty:
        return None, "Daily data missing"

    if hourly_raw is None or hourly_raw.empty:
        return None, "1H data missing"

    daily = clean_ohlcv(daily_raw)

    if daily.empty:
        return None, "Daily OHLCV invalid"

    # Exclude today's unfinished daily candle.
    daily_index = pd.DatetimeIndex(daily.index)

    if daily_index.tz is not None:
        daily_index = (
            daily_index.tz_convert(IST)
            .tz_localize(None)
        )

    daily.index = daily_index.normalize()
    daily = daily[daily.index.date < current.date()]

    hourly = completed_hourly_candles(hourly_raw, current)

    fresh, freshness_msg = check_hourly_freshness(
        hourly, current
    )

    if not fresh:
        return None, freshness_msg
    
    if len(daily) < MIN_DAILY_BARS:
        return None, f"Insufficient daily bars: {len(daily)}"

    if len(hourly) < MIN_HOURLY_BARS:
        return None, f"Insufficient 1H bars: {len(hourly)}"

    daily = add_indicators(daily)
    hourly = add_indicators(hourly)

    
    hourly["SameTimeVolAvg"] = (
        hourly.groupby(hourly.index.strftime("%H:%M"))["Volume"]
        .transform(
            lambda values: values.shift(1).rolling(
                window=20,
                min_periods=20
            ).mean()
        )
    )

    d = daily.iloc[-1]
    h = hourly.iloc[-1]

    daily_needed = ["EMA20", "EMA50", "Close"]
    hourly_needed = [
        "EMA20", "EMA50", "RSI",
        "SameTimeVolAvg", "Close", "Volume"
    ]

    if any(pd.isna(d.get(col)) for col in daily_needed):
        return None, "Daily indicators incomplete"

    if any(pd.isna(h.get(col)) for col in hourly_needed):
        return None, "1H indicators incomplete"

    daily_trend = bool(d["Close"] > d["EMA20"] > d["EMA50"])
    hourly_trend = bool(h["Close"] > h["EMA20"] > h["EMA50"])
    rsi_ok = bool(RSI_MIN <= h["RSI"] <= RSI_MAX)

    vol_ok = bool(
        pd.notna(h["SameTimeVolAvg"])
        and h["SameTimeVolAvg"] > 0
        and h["Volume"] >= h["SameTimeVolAvg"] * VOLUME_MULTIPLIER
    )

    score = sum([
        daily_trend,
        hourly_trend,
        rsi_ok,
        vol_ok,
        nifty_ok,
    ])

    
    passed = score >= 4

    prev_h = hourly.iloc[-2]

    # --- BALANCED BUY SIGNAL LOGIC ---
    buy_cond_score = (score >= 4)

    buy_cond_trend = (
        daily_trend and hourly_trend
    )

    buy_cond_rsi = (
        50.0 <= h["RSI"] <= 70.0
    )

    buy_cond_volume = (
        pd.notna(h["SameTimeVolAvg"])
        and h["SameTimeVolAvg"] > 0
        and h["Volume"] >= h["SameTimeVolAvg"] * 1.20
    )

    buy_cond_momentum = (
        h["Close"] > prev_h["Close"]
    )

    buy_signal = all([
        buy_cond_score,
        buy_cond_trend,
        buy_cond_rsi,
        buy_cond_volume,
        buy_cond_momentum,
    ])

    signal = (
        "BUY" if buy_signal
        else "WATCH" if score >= 4
        else "NO SIGNAL"
    )
    
    

    reasons = [
        "Daily trend ✓" if daily_trend else "Daily trend ✗",
        "1H trend ✓" if hourly_trend else "1H trend ✗",
        f"RSI {h['RSI']:.1f} ✓" if rsi_ok else f"RSI {h['RSI']:.1f} ✗",
        "Volume ✓" if vol_ok else "Volume ✗",
        "Nifty context ✓" if nifty_ok else "Nifty context ✗",
    ]

    row = {
        "symbol": symbol,
        "sector": sector,
        "status": "PASS" if passed else "FILTERED",
        "buy_signal": buy_signal,
        "signal": signal,
        "score": score,
        "daily_pass": daily_trend,
        "hourly_pass": hourly_trend,
        "rsi_pass": rsi_ok,
        "volume_pass": vol_ok,
        "nifty_pass": nifty_ok,
        "price": float(h["Close"]),
        "price_time": hourly.index[-1].strftime("%Y-%m-%d %H:%M"),
        "daily_close": float(d["Close"]),
        "daily_ema20": float(d["EMA20"]),
        "daily_ema50": float(d["EMA50"]),
        "hourly_ema20": float(h["EMA20"]),
        "hourly_ema50": float(h["EMA50"]),
        "rsi": float(h["RSI"]),
        "volume_ratio": (
            float(h["Volume"] / h["SameTimeVolAvg"])
            if pd.notna(h["SameTimeVolAvg"])
            and h["SameTimeVolAvg"] > 0 else 0.0
        ),
        "reason": " | ".join(reasons),
    }

    return row, None

            

def scan_market(
    selected_sectors: List[str],
    sectors: dict,
    force_refresh: bool = False,
):
    """Download data, scan selected stocks and return results."""
    mapping = build_symbol_sector(selected_sectors, sectors)
    symbols = list(mapping.keys())

    if not symbols:
        return [], [("Universe", "No stocks selected")], {
            "rows": [],
            "scan_time": now_ist(),
            "nifty_msg": "No sectors selected",
            "nifty_ok": False,
        }

    if force_refresh:
        # This is the same cached function defined in this single file.
        download_market_data.clear()

    progress = st.progress(0, text="Downloading daily market data...")

    all_symbols = symbols + [NIFTY_SYMBOL]
    data_1d = fetch_interval(all_symbols, "1d")

    if "__ERROR__" in data_1d:
        progress.empty()
        message = data_1d["__ERROR__"]
        return [], [("Market Data", message)], {
            "rows": [],
            "scan_time": now_ist(),
            "nifty_msg": "Daily data download failed",
            "nifty_ok": False,
        }

    progress.progress(35, text="Downloading hourly market data...")
    data_1h = fetch_interval(symbols, "1h")

    if "__ERROR__" in data_1h:
        progress.empty()
        message = data_1h["__ERROR__"]
        return [], [("Market Data", message)], {
            "rows": [],
            "scan_time": now_ist(),
            "nifty_msg": "Hourly data download failed",
            "nifty_ok": False,
        }

    current = now_ist()
    nifty_daily = data_1d.get(NIFTY_SYMBOL)
    nifty_ok, nifty_msg = check_nifty_trend(nifty_daily)

    rows = []
    skipped = []
    total = len(symbols)

    for index, symbol in enumerate(symbols):
        daily = data_1d.get(symbol)
        hourly = data_1h.get(symbol)

        try:
            row, reason = analyze_stock(
                symbol=symbol,
                sector=mapping[symbol],
                daily_raw=daily,
                hourly_raw=hourly,
                current=current,
                nifty_ok=nifty_ok,
            )

            if row is not None:
                rows.append(row)
            else:
                skipped.append((symbol, reason or "Insufficient data"))

        except Exception as exc:
            skipped.append((symbol, f"Error: {exc}"))

        progress.progress(
            35 + int((index + 1) / total * 65),
            text=f"Scanning {symbol}...",
        )

    progress.empty()

    rows.sort(
        key=lambda row: (
            row["status"] != "PASS",
            -row["score"],
            row["symbol"],
        )
    )

    passed = [row for row in rows if row["status"] == "PASS"]

    meta = {
        "rows": rows,
        "scan_time": current,
        "nifty_msg": nifty_msg,
        "nifty_ok": nifty_ok,
    }

    return passed, skipped, meta


# ========================= PART 3/3 =========================
# USER INTERFACE, MAIN STREAMLIT APP

def inject_custom_css():
    st.markdown(
        f"""
        <style>
        .stApp {{
            background-color: {THEME['bg']};
            color: {THEME['text']};
        }}
        .main-header {{
            font-size: 1.85rem;
            font-weight: 700;
            color: {THEME['text']};
            margin-bottom: 0.2rem;
        }}
        .sub-header {{
            color: {THEME['text_muted']};
            font-size: 0.92rem;
            margin-bottom: 1.2rem;
        }}
        .metric-card {{
            background: {THEME['card_bg']};
            border: 1px solid {THEME['card_border']};
            border-radius: 12px;
            padding: 16px 18px;
            text-align: center;
        }}
        .metric-value {{
            font-size: 1.6rem;
            font-weight: 700;
            color: {THEME['text']};
        }}
        .metric-label {{
            font-size: 0.8rem;
            color: {THEME['text_muted']};
            margin-top: 4px;
        }}
        .pass-card {{
            background: {THEME['card_bg']};
            border: 1px solid {THEME['card_border']};
            border-left: 5px solid {THEME['accent']};
            border-radius: 12px;
            padding: 16px 18px;
            margin-bottom: 14px;
        }}
        .symbol-name {{
            font-size: 1.25rem;
            font-weight: 700;
            color: {THEME['text']};
        }}
        .sector-tag {{
            font-size: 0.78rem;
            color: {THEME['text_muted']};
        }}
        .price-tag {{
            font-size: 1.15rem;
            font-weight: 600;
            color: {THEME['text']};
        }}
        .pass-badge {{
            display: inline-block;
            background: rgba(0, 200, 83, 0.15);
            color: {THEME['accent']};
            font-weight: 700;
            font-size: 0.82rem;
            padding: 3px 10px;
            border-radius: 6px;
            margin: 8px 0;
        }}
        .detail-row {{
            font-size: 0.84rem;
            color: {THEME['text_muted']};
            margin-top: 6px;
        }}
        .reason-text {{
            font-size: 0.82rem;
            color: #b0c4d8;
            margin-top: 8px;
        }}
        div[data-testid="stMetricValue"] {{
            color: {THEME['text']};
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_header():
    st.markdown(
        f'<div class="main-header">📈 {APP_TITLE}</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="sub-header">'
        'Educational Quality Filter · Daily + 1H Trend + RSI + Volume '
        '· Not a Buy Signal'
        '</div>',
        unsafe_allow_html=True,
    )


def render_metrics(analyzed: int, passed: int, filtered: int):
    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-value">{analyzed}</div>
                <div class="metric-label">Analyzed</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col2:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-value" style="color:{THEME['accent']}">
                    {passed}
                </div>
                <div class="metric-label">Quality Pass</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col3:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-value">{filtered}</div>
                <div class="metric-label">Filtered Out</div>
            </div>
            """,
            unsafe_allow_html=True,
        )




def render_stock_card(row: dict, rank: int):
    import textwrap

    html = textwrap.dedent(f"""
    <div class="pass-card">
        <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;">
            <div>
                <span style="color:{THEME['text_muted']}">#{rank}</span>
                <span class="symbol-name">{row['symbol']}</span>
                <div class="sector-tag">{row['sector']}</div>
            </div>
            <div style="text-align:right;">
                <div class="price-tag">₹{row['price']:,.2f}</div>
                <div class="sector-tag">{row['price_time']} IST</div>
            </div>
        </div>

        <div class="pass-badge">
            {row['signal']} SIGNAL · Score {row['score']}/5
        </div>

        <div class="detail-row">
            Daily EMA20: ₹{row['daily_ema20']:,.2f}
        </div>
        <div class="detail-row">
            Daily EMA50: ₹{row['daily_ema50']:,.2f}
        </div>
        <div class="detail-row">
            1H EMA20: ₹{row['hourly_ema20']:,.2f}
        </div>
        <div class="detail-row">
            1H EMA50: ₹{row['hourly_ema50']:,.2f}
        </div>
        <div class="detail-row">
            RSI: {row['rsi']:.1f} · Volume: {row['volume_ratio']:.2f}x
        </div>
        <div class="reason-text">{row['reason']}</div>
    </div>
    """)

    st.html(html)
    

def render_disclaimer():
    st.markdown("---")
    st.caption(
        "DISCLAIMER: Educational screening tool only. A PASS result means "
        "the stock meets the defined technical conditions. It is NOT a buy "
        "recommendation, entry signal, or guarantee of future performance. "
        "Use independent research and risk management. Yahoo Finance data "
        "may be delayed or incomplete."
    )


# ----------------------- MAIN APP ----------------------------

# Keep set_page_config before other Streamlit UI commands.
st.set_page_config(
    page_title=APP_TITLE,
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_custom_css()

with st.sidebar:
    st.markdown("### Scanner Settings")

    selected_sectors = st.multiselect(
        "Select Sectors",
        options=list(SECTORS.keys()),
        default=list(SECTORS.keys()),
    )

    auto_refresh = st.toggle(
        "Auto Refresh (2 min)",
        value=False,
    )

    show_all = st.toggle(
        "Show All Screened Stocks",
        value=False,
    )

    run_btn = st.button(
        "🚀 RUN SCAN",
        type="primary",
        use_container_width=True,
    )

    st.markdown("---")
    st.caption(
        "Data: Yahoo Finance (may be delayed).\n"
        "Educational purposes only."
    )

# ---------------------- SCANNER NAVIGATION -------------------
with st.sidebar:
    st.markdown("### Select Scanner")
    selected_scanner = st.radio(
        "Trading Mode",
        options=["Intraday", "Delivery", "Commodity"],
        index=1,
        key="selected_scanner",
    )

# Delivery is the only connected scanner.
if selected_scanner != "Delivery":
    render_header()
    st.info(
        f"{selected_scanner} Scanner is not connected yet. "
        "Its engine must be added before scanning."
    )
    st.stop()
# Auto-refresh is optional. If the package is missing, manual scanning
# remains available and the app does not crash.
if auto_refresh:
    try:
        from streamlit_autorefresh import st_autorefresh

        st_autorefresh(
            interval=120_000,
            key="scanner_refresh",
        )
        run_btn = True
    except ImportError:
        st.sidebar.warning(
            "Auto refresh package missing. Install streamlit-autorefresh."
        )


if "scan_result" not in st.session_state:
    st.session_state["scan_result"] = None


if run_btn or st.session_state["scan_result"] is None:
    with st.spinner("Scanning market..."):
        passed, skipped, meta = scan_market(
            selected_sectors=selected_sectors,
            sectors=SECTORS,
            force_refresh=run_btn,
        )

        st.session_state["scan_result"] = {
            "passed": passed,
            "skipped": skipped,
            "meta": meta,
        }


result = st.session_state["scan_result"]
meta = result.get("meta", {})
all_rows = meta.get("rows", [])
passed = result.get("passed", [])
skipped = result.get("skipped", [])

total_pass = sum(
    1 for row in all_rows if row["status"] == "PASS"
)
total_filtered = len(all_rows) - total_pass

render_header()
render_metrics(
    analyzed=len(all_rows),
    passed=total_pass,
    filtered=total_filtered,
)

scan_time = meta.get("scan_time")
nifty_msg = meta.get("nifty_msg", "")

if scan_time is not None:
    st.caption(
        f"Scan time: {scan_time.strftime('%d-%m-%Y %H:%M:%S')} IST"
        f"  ·  Market context: {nifty_msg}"
    )

st.markdown("---")


buy_rows = [
    row for row in all_rows
    if row["signal"] == "BUY"
]

watch_rows = [
    row for row in all_rows
    if row["signal"] == "WATCH"
    ]
  
# MARKET SESSION STATUS
market_now = now_ist()
is_trading_day = (
    market_now.weekday() < 5
    and market_now.strftime("%Y-%m-%d") not in NSE_HOLIDAYS_2026
)

market_is_open = (
    is_trading_day
    and pd.Timestamp("09:15").time()
    <= market_now.time()
    < pd.Timestamp("15:30").time()
)

if market_is_open:
    st.success("MARKET OPEN — Current session signals")
    display_buy_rows = buy_rows
    display_watch_rows = watch_rows
else:
    st.warning("MARKET CLOSED — Previous session results only")
    display_buy_rows = [
        {**row, "signal": "PREVIOUS SESSION BUY"}
        for row in buy_rows
    ]
    display_watch_rows = [
        {**row, "signal": "PREVIOUS SESSION WATCH"}
        for row in watch_rows
]
    


# SIGNAL DISPLAY
if market_is_open:
    buy_title = "🟢 CURRENT SESSION BUY SIGNALS"
    watch_title = "🟡 CURRENT SESSION WATCH SIGNALS"
else:
    buy_title = "🟢 PREVIOUS SESSION BUY SIGNALS"
    watch_title = "🟡 PREVIOUS SESSION WATCH SIGNALS"

# BUY SIGNALS
if display_buy_rows:
    st.subheader(f"{buy_title} ({len(display_buy_rows)})")

    for rank, row in enumerate(display_buy_rows, start=1):
        render_stock_card(row, rank)
else:
    st.info("No BUY signals available for this session.")

# WATCH SIGNALS
if display_watch_rows:
    st.subheader(f"{watch_title} ({len(display_watch_rows)})")

    for rank, row in enumerate(display_watch_rows, start=1):
        render_stock_card(row, rank)
else:
    st.info("No WATCH signals available for this session.")
    
    


# Optional full screening table
if show_all and all_rows:
    st.subheader("All Screened Stocks")

    table = [
        {
            "Symbol": row["symbol"],
            "Sector": row["sector"],
            "Result": row["status"],
            "Score": f"{row['score']}/5",
            "Price": row["price"],
            "RSI": round(row["rsi"], 1),
            "Vol Ratio": round(row["volume_ratio"], 2),
            "Daily": "PASS" if row["daily_pass"] else "FAIL",
            "1H": "PASS" if row["hourly_pass"] else "FAIL",
            "Reason": row["reason"],
        }
        for row in all_rows
    ]

    st.dataframe(
        pd.DataFrame(table),
        use_container_width=True,
        hide_index=True,
    )


# CSV and TradingView watchlist exports
if all_rows:
    export_rows = [
        {
            "Symbol": row["symbol"],
            "Sector": row["sector"],
            "Status": row["status"],
            "Score": row["score"],
            "Price": row["price"],
            "RSI": row["rsi"],
            "Volume_Ratio": row["volume_ratio"],
            "Daily_Pass": row["daily_pass"],
            "Hourly_Pass": row["hourly_pass"],
            "RSI_Pass": row["rsi_pass"],
            "Volume_Pass": row["volume_pass"],
            "Daily_EMA20": row["daily_ema20"],
            "Daily_EMA50": row["daily_ema50"],
            "Hourly_EMA20": row["hourly_ema20"],
            "Hourly_EMA50": row["hourly_ema50"],
            "Reason": row["reason"],
        }
        for row in all_rows
    ]

    export_df = pd.DataFrame(export_rows)

    col_a, col_b = st.columns(2)

    with col_a:
        st.download_button(
            "📥 Download CSV",
            export_df.to_csv(index=False).encode("utf-8-sig"),
            file_name="swift_trade_quality_scan.csv",
            mime="text/csv",
            use_container_width=True,
        )

    with col_b:
        watchlist = "\n".join(
            f"NSE:{row['symbol']}" for row in passed
        )

        st.download_button(
            "📥 TradingView Watchlist",
            watchlist,
            file_name="swift_trade_watchlist.txt",
            mime="text/plain",
            use_container_width=True,
        )


# Skipped symbols and their reasons
if skipped:
    with st.expander(f"Skipped Symbols ({len(skipped)})"):
        st.dataframe(
            pd.DataFrame(skipped, columns=["Symbol", "Reason"]),
            use_container_width=True,
            hide_index=True,
        )


render_disclaimer()
                

