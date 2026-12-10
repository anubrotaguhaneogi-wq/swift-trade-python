# ============================== PART 1/3 ==============================
# CONFIGURATION, NSE STOCK UNIVERSE, YAHOO FINANCE DATA ENGINE

from __future__ import annotations

import time
from datetime import datetime
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf

APP_TITLE = "Swift Trade | Simple Stock Filter"
IST = "Asia/Kolkata"

# This filter displays every stock that passes. No artificial TOP_N limit.
EMA_FAST = 20
EMA_SLOW = 50

YF_PERIODS = {
    "1d": "6mo",
    "1h": "3mo",
}

SECTORS = {
    "Bank": ["HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "KOTAKBANK", "INDUSINDBK", "FEDERALBNK"],
    "IT": ["TCS", "INFY", "HCLTECH", "WIPRO", "TECHM", "LTIM", "PERSISTENT", "COFORGE"],
    "Auto": ["MARUTI", "M&M", "BAJAJ-AUTO", "EICHERMOT", "HEROMOTOCO", "ASHOKLEY", "TVSMOTOR"],
    "Pharma": ["SUNPHARMA", "DRREDDY", "CIPLA", "DIVISLAB", "LUPIN", "AUROPHARMA", "BIOCON"],
    "Energy": ["RELIANCE", "ONGC", "COALINDIA", "NTPC", "POWERGRID", "BPCL", "IOC"],
    "FMCG": ["ITC", "HINDUNILVR", "NESTLEIND", "BRITANNIA", "DABUR", "MARICO", "TATACONSUM"],
    "Metal": ["TATASTEEL", "JSWSTEEL", "HINDALCO", "VEDL", "NMDC", "SAIL", "JINDALSTEL"],
    "PSU & Defence": ["BEL", "HAL", "IRFC", "RVNL", "RECLTD", "PFC", "BHEL", "MAZDOCK", "BDL"],
    "Others": ["ASIANPAINT", "TITAN", "TRENT", "ADANIENT", "ETERNAL", "PAYTM", "POLYCAB", "DIXON", "LT", "ULTRACEMCO"],
}

OHLCV = ["Open", "High", "Low", "Close", "Volume"]


def now_ist() -> pd.Timestamp:
    return pd.Timestamp.now(tz=IST)


def to_ist_frame(frame: pd.DataFrame) -> pd.DataFrame:
    if frame is None or frame.empty:
        return pd.DataFrame(columns=OHLCV)

    out = frame.copy()
    idx = pd.DatetimeIndex(out.index)

    if idx.tz is None:
        idx = idx.tz_localize(IST)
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

    if not all(col in df.columns for col in OHLCV):
        return pd.DataFrame(columns=OHLCV)

    df = df[OHLCV].apply(pd.to_numeric, errors="coerce")
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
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
        if ticker in raw.columns.get_level_values(-1):
            part = raw.xs(ticker, axis=1, level=-1, drop_level=True)
        elif ticker in raw.columns.get_level_values(0):
            part = raw.xs(ticker, axis=1, level=0, drop_level=True)
        else:
            return pd.DataFrame(columns=OHLCV)
    else:
        part = raw

    return clean_ohlcv(part)


@st.cache_data(ttl=90, show_spinner=False)
@st.cache_data(ttl=90, show_spinner=False)
def download_market_data(
    symbols: Tuple[str, ...],
    interval: str,
    period: str,
    cache_bucket: int,
):
    if not symbols:
        return {}

    tickers = [f"{symbol}.NS" for symbol in symbols]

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
        return {"__ERROR__": f"No Yahoo Finance data returned for {interval}."}

    result = {}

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


def fetch_interval(symbols: List[str], interval: str):
    seconds = 86400 if interval == "1d" else 3600
    cache_bucket = int(time.time() // seconds)

    return download_market_data(
        tuple(symbols),
        interval,
        YF_PERIODS[interval],
        cache_bucket,
    )


def completed_hourly_candles(
    frame: pd.DataFrame,
    current: pd.Timestamp,
) -> pd.DataFrame:
    """Keep only completed 1H candles within regular NSE market hours."""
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


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(
        span=period,
        adjust=False,
        min_periods=period,
    ).mean()


# ============================ END PART 1/3 ============================
# ============================== PART 2/3 ==============================
# SIMPLE SCREENING LOGIC: DAILY TREND + COMPLETED 1H TREND


def build_symbol_sector(selected_sectors: List[str]) -> Dict[str, str]:
    mapping = {}

    for sector in selected_sectors:
        for symbol in SECTORS.get(sector, []):
            mapping.setdefault(symbol, sector)

    return mapping


def analyze_stock(
    symbol: str,
    sector: str,
    daily_raw: pd.DataFrame,
    hourly_raw: pd.DataFrame,
    current: pd.Timestamp,
):
    """
    Educational stock sieve only.

    PASS:
        Daily Close > Daily EMA20 > Daily EMA50
        AND
        Latest completed 1H Close > 1H EMA20 > 1H EMA50

    This is NOT a BUY signal and does not calculate entry, stop-loss,
    target, breakout, volume confirmation, or trade execution.
    """

    if daily_raw is None or daily_raw.empty:
        return None, "Daily data missing"

    if hourly_raw is None or hourly_raw.empty:
        return None, "1H data missing"

    daily = clean_ohlcv(daily_raw).copy()

    if daily.empty:
        return None, "Daily OHLCV data invalid"

    daily_index = pd.DatetimeIndex(daily.index)
    if daily_index.tz is not None:
        daily_index = daily_index.tz_convert(IST).tz_localize(None)

    daily.index = daily_index.normalize()

    # Never use today's still-forming daily candle.
    daily = daily[daily.index.date < current.date()]

    hourly = completed_hourly_candles(hourly_raw, current)

    if len(daily) < 55:
        return None, f"Insufficient daily history: {len(daily)} bars"

    if len(hourly) < 55:
        return None, f"Insufficient completed 1H history: {len(hourly)} bars"

    daily["EMA20"] = ema(daily["Close"], EMA_FAST)
    daily["EMA50"] = ema(daily["Close"], EMA_SLOW)

    hourly["EMA20"] = ema(hourly["Close"], EMA_FAST)
    hourly["EMA50"] = ema(hourly["Close"], EMA_SLOW)

    daily_last = daily.iloc[-1]
    hourly_last = hourly.iloc[-1]

    daily_pass = bool(
        daily_last["Close"] > daily_last["EMA20"]
        and daily_last["EMA20"] > daily_last["EMA50"]
    )

    hourly_pass = bool(
        hourly_last["Close"] > hourly_last["EMA20"]
        and hourly_last["EMA20"] > hourly_last["EMA50"]
    )

    passed = daily_pass and hourly_pass

    reasons = [
        "Daily trend PASS" if daily_pass else "Daily trend FAIL",
        "1H trend PASS" if hourly_pass else "1H trend FAIL",
    ]

    score = int(daily_pass) + int(hourly_pass)

    return {
        "symbol": symbol,
        "sector": sector,
        "status": "PASS" if passed else "FILTERED",
        "daily_pass": daily_pass,
        "hourly_pass": hourly_pass,
        "score": score,
        "price": float(hourly_last["Close"]),
        "price_time": hourly.index[-1].strftime("%Y-%m-%d %H:%M"),
        "daily_close": float(daily_last["Close"]),
        "daily_ema20": float(daily_last["EMA20"]),
        "daily_ema50": float(daily_last["EMA50"]),
        "hourly_ema20": float(hourly_last["EMA20"]),
        "hourly_ema50": float(hourly_last["EMA50"]),
        "reason": " | ".join(reasons),
    }, None


def scan_market(
    selected_sectors: List[str],
    force_refresh: bool = False,
):
    mapping = build_symbol_sector(selected_sectors)
    symbols = list(mapping.keys())

    if not symbols:
        return [], [("Universe", "No stocks selected.")], {}

    if force_refresh:
        download_market_data.clear()

    progress = st.progress(0, text="Downloading daily data...")
    data_by_interval = {}

    intervals = ["1d", "1h"]

    for index, interval in enumerate(intervals):
        data_by_interval[interval] = fetch_interval(symbols, interval)

        progress.progress(
            int((index + 1) / len(intervals) * 40),
            text=f"Downloading {interval} data...",
        )

    current = now_ist()
    rows = []
    skipped = []

    for index, symbol in enumerate(symbols):
        daily = data_by_interval.get("1d", {}).get(symbol)
        hourly = data_by_interval.get("1h", {}).get(symbol)

        try:
            row, reason = analyze_stock(
                symbol=symbol,
                sector=mapping[symbol],
                daily_raw=daily,
                hourly_raw=hourly,
                current=current,
            )

            if row is not None:
                rows.append(row)
            else:
                skipped.append((symbol, reason or "Insufficient data"))

        except Exception as exc:
            skipped.append((symbol, f"Analysis error: {exc}"))

        progress.progress(
            40 + int((index + 1) / len(symbols) * 60),
            text=f"Screening {symbol}...",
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

    return passed, skipped, {
        "rows": rows,
        "scan_time": current,
    }


# ============================ END PART 2/3 ============================
# ============================== PART 3/3 ==============================
# STREAMLIT DASHBOARD, RESULTS, TABLES, CSV EXPORT


def render_stock_card(row: dict, rank: int):
    st.markdown(
        f"""
        <div style="
            border:1px solid #29415c;
            border-left:5px solid #00c853;
            border-radius:12px;
            padding:14px;
            margin-bottom:12px;
            background:#101d2d;
        ">
          <div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;">
            <div>
              <span style="color:#9fb3c8;">#{rank}</span>
              <b style="font-size:1.15rem;color:#fff;">{row['symbol']}</b>
              <div style="color:#91a4b8;font-size:.78rem;">{row['sector']}</div>
            </div>
            <div style="text-align:right;">
              <b style="font-size:1.1rem;color:#fff;">₹{row['price']:,.2f}</b>
              <div style="font-size:.78rem;color:#9fb3c8;">
                Last completed 1H candle: {row['price_time']} IST
              </div>
            </div>
          </div>

          <div style="margin:10px 0;color:#00c853;font-weight:800;">PASS</div>

          <div style="display:flex;gap:12px;flex-wrap:wrap;font-size:.85rem;color:#dce6f0;">
            <span>Daily trend: PASS</span>
            <span>1H trend: PASS</span>
          </div>

          <div style="margin-top:9px;color:#b7c7d8;font-size:.78rem;">
            Daily EMA20: ₹{row['daily_ema20']:,.2f}
            · Daily EMA50: ₹{row['daily_ema50']:,.2f}
          </div>
          <div style="margin-top:5px;color:#b7c7d8;font-size:.78rem;">
            1H EMA20: ₹{row['hourly_ema20']:,.2f}
            · 1H EMA50: ₹{row['hourly_ema50']:,.2f}
          </div>
          <div style="margin-top:7px;color:#e0e8f0;font-size:.82rem;">
            {row['reason']}
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def main():
    st.set_page_config(
        page_title=APP_TITLE,
        page_icon="📈",
        layout="wide",
    )

    st.title("📈 Swift Trade | Simple Stock Filter")
    st.caption(
        "Educational stock sieve · Daily EMA20/EMA50 + "
        "1H EMA20/EMA50 · Shortlisting only"
    )

    with st.sidebar:
        st.subheader("Scanner Settings")

        selected_sectors = st.multiselect(
            "Select sectors",
            list(SECTORS.keys()),
            default=list(SECTORS.keys()),
        )

        auto_refresh = st.toggle(
            "Auto refresh (2 minutes)",
            value=False,
        )

        show_all = st.toggle(
            "Show all screened stocks",
            value=True,
        )

        run_button = st.button(
            "🚀 RUN SCAN",
            type="primary",
            use_container_width=True,
        )

        st.caption(
            "Yahoo Finance data can be delayed or incomplete. "
            "This filter is not a broker feed or execution system."
        )

    if auto_refresh:
        try:
            from streamlit_autorefresh import st_autorefresh
            st_autorefresh(
                interval=120_000,
                key="simple_filter_refresh",
            )
            run_button = True
        except ImportError:
            st.warning(
                "Auto refresh is unavailable. Install "
                "streamlit-autorefresh to enable it."
            )

    if "simple_filter_result" not in st.session_state:
        st.session_state["simple_filter_result"] = None

    if run_button or st.session_state["simple_filter_result"] is None:
        passed, skipped, meta = scan_market(
            selected_sectors,
            force_refresh=run_button,
        )

        st.session_state["simple_filter_result"] = {
            "passed": passed,
            "skipped": skipped,
            "meta": meta,
        }

    result = st.session_state["simple_filter_result"]
    all_rows = result["meta"].get("rows", [])
    passed = result["passed"]

    total_passed = sum(
        row["status"] == "PASS" for row in all_rows
    )
    total_filtered = sum(
        row["status"] == "FILTERED" for row in all_rows
    )

    st.markdown("---")

    col1, col2, col3 = st.columns(3)
    col1.metric("Analyzed", len(all_rows))
    col2.metric("Passed", total_passed)
    col3.metric("Filtered out", total_filtered)

    scan_time = result["meta"].get("scan_time")
    if scan_time is not None:
        st.caption(
            f"Scan time: {scan_time.strftime('%d-%m-%Y %H:%M:%S')} IST "
            "· Data source: Yahoo Finance"
        )

    if passed:
        st.subheader(f"{len(passed)} Stocks Passed the Filter")

        for rank, row in enumerate(passed, start=1):
            render_stock_card(row, rank)
    else:
        st.warning(
            "No stocks passed both trend conditions in this scan. "
            "Do not weaken the filter just to force results."
        )

    if show_all and all_rows:
        st.subheader("All Screened Stocks")

        table_rows = [
            {
                "Symbol": row["symbol"],
                "Sector": row["sector"],
                "Result": row["status"],
                "Price (last completed 1H)": row["price"],
                "Daily Trend": "PASS" if row["daily_pass"] else "FAIL",
                "1H Trend": "PASS" if row["hourly_pass"] else "FAIL",
                "Score": f"{row['score']}/2",
                "Reason": row["reason"],
            }
            for row in all_rows
        ]

        st.dataframe(
            pd.DataFrame(table_rows),
            use_container_width=True,
            hide_index=True,
        )

    if all_rows:
        export_rows = [
            {
                "Symbol": row["symbol"],
                "Sector": row["sector"],
                "Result": row["status"],
                "Price": row["price"],
                "Daily_Pass": row["daily_pass"],
                "Hourly_Pass": row["hourly_pass"],
                "Daily_EMA20": row["daily_ema20"],
                "Daily_EMA50": row["daily_ema50"],
                "Hourly_EMA20": row["hourly_ema20"],
                "Hourly_EMA50": row["hourly_ema50"],
                "Score": row["score"],
                "Reason": row["reason"],
            }
            for row in all_rows
        ]

        export_df = pd.DataFrame(export_rows)

        st.download_button(
            "Download CSV",
            export_df.to_csv(index=False).encode("utf-8-sig"),
            file_name="swift_trade_simple_filter.csv",
            mime="text/csv",
        )

        watchlist = "\n".join(
            f"NSE:{row['symbol']}" for row in passed
        )

        st.download_button(
            "Download TradingView Watchlist",
            watchlist,
            file_name="swift_trade_simple_filter_watchlist.txt",
            mime="text/plain",
        )

    if result["skipped"]:
        with st.expander(
            f"Skipped symbols ({len(result['skipped'])})"
        ):
            st.dataframe(
                pd.DataFrame(
                    result["skipped"],
                    columns=["Symbol", "Reason"],
                ),
                use_container_width=True,
                hide_index=True,
            )

    st.markdown("---")
    st.caption(
        "PASS means only that the stock meets both trend filters. "
        "It is not a BUY signal, investment recommendation, "
        "entry trigger, or trade execution instruction."
    )


if __name__ == "__main__":
    main()


# ============================ END PART 3/3 ============================
