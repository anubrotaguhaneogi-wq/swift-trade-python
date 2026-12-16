
"""
SWIFT TRADE | PROFESSIONAL DASHBOARD COMPONENTS
Version: 1.0.0

Premium dark and gold trading interface.
Streamlit UI components for:
- Market overview
- Trading signals
- Risk and reward
- Active trades
- Performance statistics
"""

from __future__ import annotations

from typing import Dict, List, Optional, Any

import streamlit as st
import pandas as pd


# ============================================================
# 01. THEME CONFIGURATION
# ============================================================

THEME = {
    "background": "#080D18",
    "surface": "#111827",
    "surface_light": "#182235",
    "gold": "#D6B45A",
    "gold_light": "#F2D98A",
    "green": "#16C784",
    "red": "#EA3943",
    "blue": "#3861FB",
    "text": "#F0F3FA",
    "muted": "#8994A8",
    "border": "#263349",
}


# ============================================================
# 02. GLOBAL DASHBOARD STYLE
# ============================================================

def inject_dashboard_theme():

    st.markdown(
        f"""
        <style>

        .stApp {{
            background: {THEME["background"]};
            color: {THEME["text"]};
        }}

        [data-testid="stHeader"] {{
            background: transparent;
        }}

        .block-container {{
            padding-top: 1.5rem;
            padding-bottom: 3rem;
            max-width: 1500px;
        }}

        .swift-header {{
            background: linear-gradient(
                120deg,
                #111827,
                #202A3D
            );
            border: 1px solid {THEME["border"]};
            border-radius: 16px;
            padding: 24px;
            margin-bottom: 20px;
        }}

        .swift-title {{
            color: {THEME["gold_light"]};
            font-size: 30px;
            font-weight: 800;
            letter-spacing: 2px;
        }}

        .swift-subtitle {{
            color: {THEME["muted"]};
            font-size: 12px;
            letter-spacing: 2px;
        }}

        .swift-card {{
            background: {THEME["surface"]};
            border: 1px solid {THEME["border"]};
            border-radius: 14px;
            padding: 18px;
            margin-bottom: 12px;
        }}

        .swift-label {{
            color: {THEME["muted"]};
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 1px;
        }}

        .swift-value {{
            color: {THEME["text"]};
            font-size: 24px;
            font-weight: 800;
        }}

        .swift-gold {{
            color: {THEME["gold_light"]};
        }}

        .swift-buy {{
            color: {THEME["green"]};
            font-weight: 800;
        }}

        .swift-sell {{
            color: {THEME["red"]};
            font-weight: 800;
        }}

        .swift-muted {{
            color: {THEME["muted"]};
            font-size: 12px;
        }}

        .swift-divider {{
            border-top: 1px solid {THEME["border"]};
            margin: 14px 0;
        }}

        div[data-testid="stMetric"] {{
            background: {THEME["surface"]};
            border: 1px solid {THEME["border"]};
            border-radius: 12px;
            padding: 14px;
        }}

        div[data-testid="stMetricLabel"] {{
            color: {THEME["muted"]};
        }}

        div[data-testid="stMetricValue"] {{
            color: {THEME["gold_light"]};
        }}

        </style>
        """,
        unsafe_allow_html=True,
    )


# ============================================================
# 03. DASHBOARD HEADER
# ============================================================

def render_header(
    subtitle: str = "PROFESSIONAL TRADING INTELLIGENCE",
):

    st.markdown(
        f"""
        <div class="swift-header">
            <div class="swift-title">
                SWIFT TRADE
            </div>
            <div class="swift-subtitle">
                {subtitle}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ============================================================
# 04. MARKET STATUS
# ============================================================

def render_market_status(
    market: str,
    status: str,
    data_source: str,
    data_age: Optional[float] = None,
):

    st.subheader("MARKET STATUS")

    age_text = (
        f"{data_age:.1f} minutes"
        if data_age is not None
        else "Unknown"
    )

    columns = st.columns(4)

    columns[0].metric(
        "MARKET",
        market.upper(),
    )

    columns[1].metric(
        "STATUS",
        status.upper(),
    )

    columns[2].metric(
        "DATA SOURCE",
        data_source,
    )

    columns[3].metric(
        "DATA AGE",
        age_text,
    )


# ============================================================
# 05. PERFORMANCE OVERVIEW
# ============================================================

def render_performance(
    statistics: Dict[str, Any],
):

    st.subheader("PERFORMANCE OVERVIEW")

    columns = st.columns(4)

    metrics = [
        ("ACTIVE SIGNALS", statistics.get(
            "active_signals", 0
        )),
        ("TOTAL TRADES", statistics.get(
            "total_trades", 0
        )),
        ("WIN RATE", statistics.get(
            "win_rate", 0
        )),
        ("NET PROFIT", statistics.get(
            "net_profit", 0
        )),
    ]

    for column, (label, value) in zip(
        columns,
        metrics,
    ):

        column.metric(
            label,
            value,
        )


# ============================================================
# 06. SIGNAL CARD
# ============================================================

def render_signal_card(
    signal: Dict[str, Any],
):

    direction = str(
        signal.get("direction", "WAIT")
    ).upper()

    symbol = str(
        signal.get("symbol", "UNKNOWN")
    )

    color = (
        THEME["green"]
        if direction == "BUY"
        else THEME["red"]
        if direction == "SELL"
        else THEME["gold"]
    )

    entry = signal.get("entry")
    stop = signal.get("stop_loss")
    target_1 = signal.get("target_1")
    target_2 = signal.get("target_2")

    def display_price(value):

        if value is None:
            return "N/A"

        try:
            return f"{float(value):,.2f}"
        except (TypeError, ValueError):
            return "N/A"

    st.markdown(
        f"""
        <div class="swift-card">

            <div style="
                display:flex;
                justify-content:space-between;
                align-items:center;
            ">
                <div style="
                    font-size:22px;
                    font-weight:800;
                ">
                    {symbol}
                </div>

                <div style="
                    color:{color};
                    font-weight:900;
                    font-size:18px;
                ">
                    {direction}
                </div>
            </div>

            <div class="swift-divider"></div>

            <div style="
                display:grid;
                grid-template-columns:repeat(2,1fr);
                gap:14px;
            ">

                <div>
                    <div class="swift-label">ENTRY</div>
                    <div class="swift-value swift-gold">
                        {display_price(entry)}
                    </div>
                </div>

                <div>
                    <div class="swift-label">STOP LOSS</div>
                    <div class="swift-value">
                        {display_price(stop)}
                    </div>
                </div>

                <div>
                    <div class="swift-label">TARGET 1</div>
                    <div class="swift-value swift-buy">
                        {display_price(target_1)}
                    </div>
                </div>

                <div>
                    <div class="swift-label">TARGET 2</div>
                    <div class="swift-value swift-buy">
                        {display_price(target_2)}
                    </div>
                </div>

            </div>

            <div class="swift-divider"></div>

            <div class="swift-muted">
                Strength: {signal.get("strength", "N/A")}
                &nbsp; | &nbsp;
                RSI: {signal.get("rsi", "N/A")}
                &nbsp; | &nbsp;
                Volume: {signal.get("volume_ratio", "N/A")}
            </div>

            <div class="swift-muted" style="margin-top:8px;">
                {signal.get("reason", "No reason provided")}
            </div>

        </div>
        """,
        unsafe_allow_html=True,
    )


# ============================================================
# 07. SIGNAL COLLECTION
# ============================================================

def render_signal_list(
    signals: List[Dict[str, Any]],
    title: str = "TRADING SIGNALS",
):

    st.subheader(title)

    if not signals:

        st.info(
            "No qualifying signals available."
        )

        return

    for signal in signals:
        render_signal_card(signal)


# ============================================================
# 08. ACTIVE TRADE TABLE
# ============================================================

def render_active_trades(
    trades: List[Dict[str, Any]],
):

    st.subheader("ACTIVE TRADES")

    if not trades:

        st.info(
            "No active trades."
        )

        return

    frame = pd.DataFrame(trades)

    preferred = [
        "symbol",
        "direction",
        "entry",
        "stop_loss",
        "target_1",
        "target_2",
        "status",
    ]

    columns = [
        column
        for column in preferred
        if column in frame.columns
    ]

    st.dataframe(
        frame[columns],
        use_container_width=True,
        hide_index=True,
    )


# ============================================================
# 09. TRADE HISTORY
# ============================================================

def render_trade_history(
    history: List[Dict[str, Any]],
):

    st.subheader("TRADE HISTORY")

    if not history:

        st.info(
            "Trade history is empty."
        )

        return

    frame = pd.DataFrame(history)

    st.dataframe(
        frame,
        use_container_width=True,
        hide_index=True,
    )

    csv_data = frame.to_csv(
        index=False
    ).encode("utf-8")

    st.download_button(
        label="DOWNLOAD TRADE HISTORY",
        data=csv_data,
        file_name="swift_trade_history.csv",
        mime="text/csv",
    )


# ============================================================
# 10. MARKET DATA DIAGNOSTICS
# ============================================================

def render_data_diagnostics(
    diagnostics: Dict[str, Any],
):

    st.subheader("DATA DIAGNOSTICS")

    with st.expander(
        "View Data Quality Information"
    ):

        st.json(diagnostics)


# ============================================================
# 11. MAIN DASHBOARD LAYOUT
# ============================================================

def render_dashboard(
    market_status: Dict[str, Any],
    statistics: Dict[str, Any],
    signals: List[Dict[str, Any]],
    active_trades: Optional[List[Dict]] = None,
    history: Optional[List[Dict]] = None,
    diagnostics: Optional[Dict] = None,
):

    inject_dashboard_theme()

    render_header()

    render_market_status(
        market=market_status.get(
            "market", "NSE"
        ),
        status=market_status.get(
            "status", "UNKNOWN"
        ),
        data_source=market_status.get(
            "data_source", "UNKNOWN"
        ),
        data_age=market_status.get(
            "data_age"
        ),
    )

    render_performance(
        statistics
    )

    st.divider()

    render_signal_list(
        signals
    )

    st.divider()

    render_active_trades(
        active_trades or []
    )

    st.divider()

    render_trade_history(
        history or []
    )

    if diagnostics:

        st.divider()

        render_data_diagnostics(
            diagnostics
        )


# ============================================================
# 12. ENGINE STATUS
# ============================================================

def dashboard_status() -> Dict[str, Any]:

    return {
        "name": "SWIFT TRADE DASHBOARD",
        "version": "1.0.0",
        "theme": "DARK GOLD",
        "components": [
            "HEADER",
            "MARKET STATUS",
            "PERFORMANCE",
            "SIGNAL CARDS",
            "ACTIVE TRADES",
            "TRADE HISTORY",
            "DIAGNOSTICS",
        ],
        "status": "READY",
                    }
  
