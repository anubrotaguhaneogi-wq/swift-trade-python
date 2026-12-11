# ============================== 1_config.py ==============================
# CONFIGURATION, CONSTANTS, SECTOR UNIVERSE

from __future__ import annotations

APP_TITLE = "Swift Trade | Professional Stock Scanner"
APP_CAPTION = "Educational Multi-Timeframe Quality Filter · Not a Buy Signal"

IST = "Asia/Kolkata"

# EMA periods
EMA_FAST = 20
EMA_SLOW = 50

# RSI settings
RSI_PERIOD = 14
RSI_MIN = 48
RSI_MAX = 72

# Volume filter
VOLUME_MA_PERIOD = 20
VOLUME_MULTIPLIER = 1.15

# Minimum history required
MIN_DAILY_BARS = 60
MIN_HOURLY_BARS = 60

# Yahoo Finance periods
YF_PERIODS = {
    "1d": "9mo",
    "1h": "3mo",
}

# Nifty for market context
NIFTY_SYMBOL = "^NSEI"

# Sector universe (curated liquid stocks)
SECTORS = {
    "Bank": [
        "HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK",
        "KOTAKBANK", "INDUSINDBK", "FEDERALBNK", "BANDHANBNK"
    ],
    "IT": [
        "TCS", "INFY", "HCLTECH", "WIPRO", "TECHM",
        "LTIM", "PERSISTENT", "COFORGE", "MPHASIS"
    ],
    "Auto": [
        "MARUTI", "M&M", "BAJAJ-AUTO", "EICHERMOT",
        "HEROMOTOCO", "TVSMOTOR", "ASHOKLEY", "BALKRISIND"
    ],
    "Pharma": [
        "SUNPHARMA", "DRREDDY", "CIPLA", "DIVISLAB",
        "LUPIN", "AUROPHARMA", "BIOCON", "TORNTPHARM"
    ],
    "Energy": [
        "RELIANCE", "ONGC", "COALINDIA", "NTPC",
        "POWERGRID", "BPCL", "IOC", "GAIL"
    ],
    "FMCG": [
        "ITC", "HINDUNILVR", "NESTLEIND", "BRITANNIA",
        "DABUR", "MARICO", "TATACONSUM", "GODREJCP"
    ],
    "Metal": [
        "TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL",
        "NMDC", "SAIL", "JINDALSTEL", "NATIONALUM"
    ],
    "PSU & Defence": [
        "BEL", "HAL", "IRFC", "RVNL", "RECLTD",
        "PFC", "BHEL", "MAZDOCK", "BDL", "COCHINSHIP"
    ],
    "Capital Goods & Infra": [
        "LT", "SIEMENS", "ABB", "HAVELLS", "POLYCAB",
        "DIXON", "CGPOWER", "KEI"
    ],
    "Others": [
        "ASIANPAINT", "TITAN", "TRENT", "ADANIENT",
        "ULTRACEMCO", "PIDILITIND", "BERGEPAINT", "PAGEIND"
    ],
}

OHLCV = ["Open", "High", "Low", "Close", "Volume"]

# UI Theme colors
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
# ============================== 2_data_engine.py ==============================
# YAHOO FINANCE DATA ENGINE + CLEANING + IST HANDLING

from __future__ import annotations

import time
from typing import Dict, List, Tuple

import pandas as pd
import streamlit as st
import yfinance as yf

from config import IST, OHLCV, YF_PERIODS


def now_ist() -> pd.Timestamp:
    return pd.Timestamp.now(tz=IST)


def to_ist_frame(frame: pd.DataFrame) -> pd.DataFrame:
    if frame is None or frame.empty:
        return pd.DataFrame(columns=OHLCV)

    out = frame.copy()
    idx = pd.DatetimeIndex(out.index)

    if idx.tz is None:
        idx = idx.tz_localize("UTC").tz_convert(IST)
    else:
        idx = idx.tz_convert(IST)

    out.index = idx
    return out.sort_index()


def clean_ohlcv(frame: pd.DataFrame) -> pd.DataFrame:
    if frame is None or frame.empty:
        return pd.DataFrame(columns=OHLCV)

    df = frame.copy()

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    required = [c for c in OHLCV if c in df.columns]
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


@st.cache_data(ttl=90, show_spinner=False)
def download_market_data(
    symbols: Tuple[str, ...],
    interval: str,
    period: str,
    cache_bucket: int,
) -> Dict[str, pd.DataFrame]:
    if not symbols:
        return {}

    tickers = [f"{s}.NS" if not s.startswith("^") else s for s in symbols]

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
                result[symbol] = frame
        except Exception:
            continue

    return result


def fetch_interval(symbols: List[str], interval: str) -> Dict[str, pd.DataFrame]:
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
    """Keep only completed 1H candles inside regular NSE session."""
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
    # ============================== 3_indicators.py ==============================
# TECHNICAL INDICATORS

from __future__ import annotations

import pandas as pd

from config import EMA_FAST, EMA_SLOW, RSI_PERIOD, VOLUME_MA_PERIOD


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False, min_periods=period).mean()


def rsi(series: pd.Series, period: int = RSI_PERIOD) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0, 1e-10)
    return 100 - (100 / (1 + rs))


def volume_sma(series: pd.Series, period: int = VOLUME_MA_PERIOD) -> pd.Series:
    return series.rolling(window=period, min_periods=period).mean()


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Add EMA20, EMA50, RSI, Volume SMA to OHLCV dataframe."""
    if df is None or df.empty or len(df) < 30:
        return df

    out = df.copy()
    out["EMA20"] = ema(out["Close"], EMA_FAST)
    out["EMA50"] = ema(out["Close"], EMA_SLOW)
    out["RSI"] = rsi(out["Close"], RSI_PERIOD)
    out["VolSMA"] = volume_sma(out["Volume"], VOLUME_MA_PERIOD)
    return out
    # ============================== 4_scanner_logic.py ==============================
# SCREENING LOGIC – QUALITY FOCUSED

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

from config import (
    MIN_DAILY_BARS,
    MIN_HOURLY_BARS,
    NIFTY_SYMBOL,
    RSI_MAX,
    RSI_MIN,
    VOLUME_MULTIPLIER,
)
from data_engine import (
    clean_ohlcv,
    completed_hourly_candles,
    fetch_interval,
    now_ist,
)
from indicators import add_indicators


def build_symbol_sector(selected_sectors: List[str], sectors: dict) -> Dict[str, str]:
    mapping = {}
    for sector in selected_sectors:
        for symbol in sectors.get(sector, []):
            mapping.setdefault(symbol, sector)
    return mapping


def check_nifty_trend(daily_nifty: Optional[pd.DataFrame]) -> Tuple[bool, str]:
    """Simple market context filter."""
    if daily_nifty is None or daily_nifty.empty or len(daily_nifty) < 55:
        return True, "Nifty data unavailable – skipped"

    df = add_indicators(clean_ohlcv(daily_nifty))
    if df.empty or "EMA20" not in df.columns:
        return True, "Nifty indicators missing – skipped"

    last = df.iloc[-1]
    if pd.isna(last["EMA20"]) or pd.isna(last["EMA50"]):
        return True, "Nifty EMA incomplete – skipped"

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
    Quality filter (educational only):

    PASS when ALL are true:
      1. Daily Close > EMA20 > EMA50
      2. Latest completed 1H Close > EMA20 > EMA50
      3. 1H RSI between RSI_MIN and RSI_MAX
      4. Latest 1H Volume > VOLUME_MULTIPLIER × VolSMA
      5. Nifty context is acceptable
    """
    if daily_raw is None or daily_raw.empty:
        return None, "Daily data missing"
    if hourly_raw is None or hourly_raw.empty:
        return None, "1H data missing"

    daily = clean_ohlcv(daily_raw)
    if daily.empty:
        return None, "Daily OHLCV invalid"

    # Remove today's incomplete daily candle
    daily_index = pd.DatetimeIndex(daily.index)
    if daily_index.tz is not None:
        daily_index = daily_index.tz_convert("Asia/Kolkata").tz_localize(None)
    daily.index = daily_index.normalize()
    daily = daily[daily.index.date < current.date()]

    hourly = completed_hourly_candles(hourly_raw, current)

    if len(daily) < MIN_DAILY_BARS:
        return None, f"Insufficient daily bars: {len(daily)}"
    if len(hourly) < MIN_HOURLY_BARS:
        return None, f"Insufficient 1H bars: {len(hourly)}"

    daily = add_indicators(daily)
    hourly = add_indicators(hourly)

    d = daily.iloc[-1]
    h = hourly.iloc[-1]

    # Required columns check
    needed = ["EMA20", "EMA50", "RSI", "VolSMA", "Close", "Volume"]
    if any(pd.isna(d.get(c)) for c in ["EMA20", "EMA50", "Close"]):
        return None, "Daily indicators incomplete"
    if any(pd.isna(h.get(c)) for c in needed):
        return None, "1H indicators incomplete"

    daily_trend = bool(d["Close"] > d["EMA20"] > d["EMA50"])
    hourly_trend = bool(h["Close"] > h["EMA20"] > h["EMA50"])
    rsi_ok = bool(RSI_MIN <= h["RSI"] <= RSI_MAX)
    vol_ok = bool(h["Volume"] >= h["VolSMA"] * VOLUME_MULTIPLIER)

    score = sum([daily_trend, hourly_trend, rsi_ok, vol_ok, nifty_ok])

    passed = daily_trend and hourly_trend and rsi_ok and vol_ok and nifty_ok

    reasons = []
    reasons.append("Daily trend ✓" if daily_trend else "Daily trend ✗")
    reasons.append("1H trend ✓" if hourly_trend else "1H trend ✗")
    reasons.append(f"RSI {h['RSI']:.1f} ✓" if rsi_ok else f"RSI {h['RSI']:.1f} ✗")
    reasons.append("Volume ✓" if vol_ok else "Volume ✗")
    reasons.append("Nifty context ✓" if nifty_ok else "Nifty context ✗")

    return {
        "symbol": symbol,
        "sector": sector,
        "status": "PASS" if passed else "FILTERED",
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
        "volume_ratio": float(h["Volume"] / h["VolSMA"]) if h["VolSMA"] > 0 else 0,
        "reason": " | ".join(reasons),
    }, None


def scan_market(
    selected_sectors: List[str],
    sectors: dict,
    force_refresh: bool = False,
):
    mapping = build_symbol_sector(selected_sectors, sectors)
    symbols = list(mapping.keys())

    if not symbols:
        return [], [("Universe", "No stocks selected")], {}

    if force_refresh:
        from data_engine import download_market_data
        download_market_data.clear()

    progress = st.progress(0, text="Downloading market data...")

    # Fetch stock data
    all_symbols = symbols + [NIFTY_SYMBOL]
    data_1d = fetch_interval(all_symbols, "1d")
    progress.progress(35, text="Downloading hourly data...")
    data_1h = fetch_interval(symbols, "1h")

    current = now_ist()
    nifty_daily = data_1d.get(NIFTY_SYMBOL)
    nifty_ok, nifty_msg = check_nifty_trend(nifty_daily)

    rows = []
    skipped = []

    total = len(symbols)
    for i, symbol in enumerate(symbols):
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
            35 + int((i + 1) / total * 65),
            text=f"Scanning {symbol}...",
        )

    progress.empty()

    rows.sort(
        key=lambda r: (
            r["status"] != "PASS",
            -r["score"],
            r["symbol"],
        )
    )

    passed = [r for r in rows if r["status"] == "PASS"]

    return passed, skipped, {
        "rows": rows,
        "scan_time": current,
        "nifty_msg": nifty_msg,
        "nifty_ok": nifty_ok,
    }
    # ============================== 5_ui_components.py ==============================
# UI COMPONENTS + PROFESSIONAL STYLING

from __future__ import annotations

import streamlit as st

from config import THEME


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
    st.markdown(f'<div class="main-header">📈 {st.session_state.get("app_title", "Swift Trade Scanner")}</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="sub-header">Educational Quality Filter · Daily + 1H Trend + RSI + Volume · Not Financial Advice</div>',
        unsafe_allow_html=True,
    )


def render_metrics(analyzed: int, passed: int, filtered: int):
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-value">{analyzed}</div>
                <div class="metric-label">Analyzed</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f"""
            <div class="metric-card">
                <div class="metric-value" style="color:{THEME['accent']}">{passed}</div>
                <div class="metric-label">Quality Pass</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c3:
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
    st.markdown(
        f"""
        <div class="pass-card">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:8px;">
                <div>
                    <span style="color:{THEME['text_muted']};font-size:0.85rem;">#{rank}</span>
                    <span class="symbol-name"> {row['symbol']}</span>
                    <div class="sector-tag">{row['sector']}</div>
                </div>
                <div style="text-align:right;">
                    <div class="price-tag">₹{row['price']:,.2f}</div>
                    <div style="font-size:0.75rem;color:{THEME['text_muted']};">
                        {row['price_time']} IST
                    </div>
                </div>
            </div>

            <div class="pass-badge">QUALITY PASS · Score {row['score']}/5</div>

            <div class="detail-row">
                Daily EMA20: ₹{row['daily_ema20']:,.2f} &nbsp;·&nbsp;
                Daily EMA50: ₹{row['daily_ema50']:,.2f}
            </div>
            <div class="detail-row">
                1H EMA20: ₹{row['hourly_ema20']:,.2f} &nbsp;·&nbsp;
                1H EMA50: ₹{row['hourly_ema50']:,.2f} &nbsp;·&nbsp;
                RSI: {row['rsi']:.1f} &nbsp;·&nbsp;
                Vol × {row['volume_ratio']:.2f}
            </div>
            <div class="reason-text">{row['reason']}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_disclaimer():
    st.markdown("---")
    st.caption(
        "⚠️ DISCLAIMER: This is an educational screening tool only. "
        "A PASS result means the stock currently meets the defined technical conditions. "
        "It is NOT a buy recommendation, entry signal, or guarantee of future performance. "
        "Always do your own research and risk management. Past patterns do not guarantee future results. "
        "Data is sourced from Yahoo Finance and may be delayed or incomplete."
)
    # ============================== 6_app.py ==============================
# MAIN STREAMLIT APPLICATION

from __future__ import annotations

import pandas as pd
import streamlit as st

from config import APP_TITLE, APP_CAPTION, SECTORS
from scanner_logic import scan_market
from ui_components import (
    inject_custom_css,
    render_disclaimer,
    render_header,
    render_metrics,
    render_stock_card,
)

st.set_page_config(
    page_title=APP_TITLE,
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_custom_css()
st.session_state["app_title"] = APP_TITLE

# Sidebar
with st.sidebar:
    st.markdown("### Scanner Settings")
    selected_sectors = st.multiselect(
        "Select Sectors",
        options=list(SECTORS.keys()),
        default=list(SECTORS.keys()),
    )

    auto_refresh = st.toggle("Auto Refresh (2 min)", value=False)
    show_all = st.toggle("Show All Screened Stocks", value=False)

    run_btn = st.button("🚀 RUN SCAN", type="primary", use_container_width=True)

    st.markdown("---")
    st.caption(
        "Data: Yahoo Finance (may be delayed).\n"
        "This tool is for educational purposes only."
    )

# Auto refresh handling
if auto_refresh:
    try:
        from streamlit_autorefresh import st_autorefresh
        st_autorefresh(interval=120_000, key="scanner_refresh")
        run_btn = True
    except ImportError:
        st.sidebar.warning("Install streamlit-autorefresh for auto refresh.")

# Session state
if "scan_result" not in st.session_state:
    st.session_state["scan_result"] = None

# Run scan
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
all_rows = result["meta"].get("rows", [])
passed = result["passed"]
skipped = result["skipped"]

total_pass = sum(1 for r in all_rows if r["status"] == "PASS")
total_filtered = len(all_rows) - total_pass

# Header + Metrics
render_header()
render_metrics(len(all_rows), total_pass, total_filtered)

scan_time = result["meta"].get("scan_time")
nifty_msg = result["meta"].get("nifty_msg", "")
if scan_time is not None:
    st.caption(
        f"Scan time: {scan_time.strftime('%d-%m-%Y %H:%M:%S')} IST  ·  "
        f"Market context: {nifty_msg}"
    )

st.markdown("---")

# Passed stocks
if passed:
    st.subheader(f"{len(passed)} High-Quality Pass")
    for rank, row in enumerate(passed, start=1):
        render_stock_card(row, rank)
else:
    st.info(
        "No stocks passed all quality filters in this scan. "
        "This is normal — the filters are intentionally strict."
    )

# All screened table
if show_all and all_rows:
    st.subheader("All Screened Stocks")
    table = [
        {
            "Symbol": r["symbol"],
            "Sector": r["sector"],
            "Result": r["status"],
            "Score": f"{r['score']}/5",
            "Price": r["price"],
            "RSI": round(r["rsi"], 1),
            "Vol Ratio": round(r["volume_ratio"], 2),
            "Daily": "PASS" if r["daily_pass"] else "FAIL",
            "1H": "PASS" if r["hourly_pass"] else "FAIL",
            "Reason": r["reason"],
        }
        for r in all_rows
    ]
    st.dataframe(pd.DataFrame(table), use_container_width=True, hide_index=True)

# Export buttons
if all_rows:
    export_df = pd.DataFrame(
        [
            {
                "Symbol": r["symbol"],
                "Sector": r["sector"],
                "Status": r["status"],
                "Score": r["score"],
                "Price": r["price"],
                "RSI": r["rsi"],
                "Volume_Ratio": r["volume_ratio"],
                "Daily_Pass": r["daily_pass"],
                "Hourly_Pass": r["hourly_pass"],
                "RSI_Pass": r["rsi_pass"],
                "Volume_Pass": r["volume_pass"],
                "Daily_EMA20": r["daily_ema20"],
                "Daily_EMA50": r["daily_ema50"],
                "Hourly_EMA20": r["hourly_ema20"],
                "Hourly_EMA50": r["hourly_ema50"],
                "Reason": r["reason"],
            }
            for r in all_rows
        ]
    )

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
        watchlist = "\n".join(f"NSE:{r['symbol']}" for r in passed)
        st.download_button(
            "📥 TradingView Watchlist",
            watchlist,
            file_name="swift_trade_watchlist.txt",
            mime="text/plain",
            use_container_width=True,
        )

# Skipped
if skipped:
    with st.expander(f"Skipped Symbols ({len(skipped)})"):
        st.dataframe(
            pd.DataFrame(skipped, columns=["Symbol", "Reason"]),
            use_container_width=True,
            hide_index=True,
        )

render_disclaimer()
