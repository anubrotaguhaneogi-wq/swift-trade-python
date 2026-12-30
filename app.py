
from __future__ import annotations

import time
import pandas as pd
import streamlit as st

import intraday_engine
import delivery_engine
import commodity_engine


# ============================================================
# SWIFT TRADE | DYNAMIC CLASSIC DASHBOARD
# VERSION: 3.0.0
# ============================================================

st.set_page_config(
    page_title="Swift Trade | Classic Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ============================================================
# THEME CONFIGURATION
# ============================================================

st.markdown("""
<style>

.stApp {
    background: #050807;
    color: #E8EEE9;
}

.block-container {
    max-width: 1800px;
    padding: 0.7rem 0.55rem 1rem 0.55rem;
}

h1, h2, h3 {
    color: #D4AF37 !important;
}

p, label {
    color: #D8DED9;
}

/* GOLDEN HEADER */

.swift-header {
    background: linear-gradient(90deg, #10150F, #201A08);
    border: 1px solid #A98927;
    border-radius: 8px;
    padding: 12px;
    margin-bottom: 12px;
}

.swift-title {
    color: #D4AF37;
    font-size: 25px;
    font-weight: 900;
    letter-spacing: 1px;
}

.swift-subtitle {
    color: #AEB8AE;
    font-size: 11px;
}

/* COMPACT CONTROLS */

.stButton > button {
    background: #171B12;
    color: #D4AF37;
    border: 1px solid #A98927;
    border-radius: 5px;
    min-height: 36px;
    font-size: 13px;
    font-weight: 800;
}

.stButton > button:hover {
    background: #24351E;
    color: #00E676;
    border-color: #00E676;
}

div[data-baseweb="select"] > div {
    background: #101612;
    border-color: #8D762D;
}

[data-testid="stMetric"] {
    background: #101612;
    border: 1px solid #8D762D;
    border-radius: 6px;
    padding: 7px;
}

/* TABLE WRAPPER */

[data-testid="stDataFrame"] {
    border: 1px solid #806B27;
    border-radius: 5px;
    background: #050807;
}

/* EXPANDERS */

[data-testid="stExpander"] {
    border: 1px solid #806B27;
    border-radius: 5px;
    background: #0C110E;
}

/* CAPTIONS */

[data-testid="stCaptionContainer"] {
    color: #AEB8AE;
    font-size: 11px;
}

/* DIVIDER */

hr {
    border-color: #65531E;
}

</style>
""", unsafe_allow_html=True)


# ============================================================
# HEADER
# ============================================================

st.markdown("""
<div class="swift-header">
    <div class="swift-title">SWIFT TRADE</div>
    <div class="swift-subtitle">
        DYNAMIC CLASSIC MARKET SCANNER
        | INTRADAY • DELIVERY • COMMODITY
    </div>
</div>
""", unsafe_allow_html=True)


# ============================================================
# SESSION STATE
# ============================================================

DEFAULT_STATES = {
    "intraday_result": None,
    "delivery_result": None,
    "commodity_result": None,
}

for key, value in DEFAULT_STATES.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ============================================================
# UNIVERSAL COMPACT TABLE ENGINE
# ============================================================

def render_compact_table(
    rows,
    preferred_columns=None,
    key="results",
):

    if not rows:
        st.info("No results available.")
        return

    df = pd.DataFrame([
        {
            k: v
            for k, v in row.items()
            if not str(k).startswith("_")
        }
        for row in rows
    ])

    if df.empty:
        st.info("No displayable data.")
        return

    # Preferred columns first; retain all remaining fields.
    preferred_columns = preferred_columns or []

    first = [
        col for col in preferred_columns
        if col in df.columns
    ]

    remaining = [
        col for col in df.columns
        if col not in first
    ]

    df = df[first + remaining]

    # Dynamic signal highlighting.
    signal_columns = [
        col for col in df.columns
        if col.lower() in (
            "status", "signal", "direction"
        )
    ]

    def color_signal(value):
        value = str(value).upper()

        if value == "BUY" or value == "LONG":
            return (
                "background-color: #07351F;"
                "color: #00E676;"
                "font-weight: bold;"
            )

        if value in ("SELL", "SHORT", "AVOID"):
            return (
                "background-color: #3A1014;"
                "color: #FF4545;"
                "font-weight: bold;"
            )

        if value in (
            "WAIT", "TRIGGER", "NONE"
        ):
            return (
                "background-color: #332900;"
                "color: #D4AF37;"
                "font-weight: bold;"
            )

        if value in (
            "BLOCKED", "DATA BLOCKED"
        ):
            return (
                "background-color: #282020;"
                "color: #FF7777;"
                "font-weight: bold;"
            )

        return ""

    styled = (
        df.style
        .set_properties(**{
            "background-color": "#080D0A",
            "color": "#E8EEE9",
            "font-size": "11px",
            "white-space": "nowrap",
            "padding": "3px 5px",
            "border-bottom": "1px solid #26352C",
        })
        .set_table_styles([
            {
                "selector": "th",
                "props": [
                    ("background-color", "#211B08"),
                    ("color", "#D4AF37"),
                    ("font-size", "11px"),
                    ("font-weight", "bold"),
                    ("white-space", "nowrap"),
                    ("padding", "5px"),
                    ("border-bottom", "2px solid #A98927"),
                ],
            },
            {
                "selector": "td",
                "props": [
                    ("white-space", "nowrap"),
                    ("padding", "3px 5px"),
                ],
            },
        ])
    )

    if signal_columns:
        styled = styled.map(
            color_signal,
            subset=signal_columns,
        )

    table_height = min(
        480,
        42 + len(df) * 30,
    )

    st.dataframe(
        styled,
        use_container_width=True,
        hide_index=True,
        height=table_height,
    )

    # CSV EXPORT
    st.download_button(
        label="⬇ DOWNLOAD CSV",
        data=df.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"swift_trade_{key}.csv",
        mime="text/csv",
        key=f"download_{key}",
    )


# ============================================================
# SCANNER SELECTION
# ============================================================

scanner = st.radio(
    "SELECT SCANNER",
    ["Intraday", "Delivery", "Commodity"],
    horizontal=True,
    key="active_scanner",
)

force_refresh = st.checkbox(
    "Force Refresh",
    value=False,
    help="Request fresh data instead of using available cached data.",
)

st.divider()


# ============================================================
# COMMON SCAN STATUS
# ============================================================

def show_scan_time(timestamp):

    if timestamp:
        st.caption(
            "Last scan: "
            + time.strftime(
                "%d-%m-%Y %H:%M:%S",
                time.localtime(timestamp),
            )
        )
        
# ============================================================
# COMMODITY ENGINE COMPATIBILITY
# ============================================================

if not hasattr(commodity_engine, "COMMODITIES"):
    commodity_engine.COMMODITIES = {
        "Gold (COMEX)": "GC=F",
        "Silver (COMEX)": "SI=F",
        "Crude Oil (WTI)": "CL=F",
        "Natural Gas (NYMEX)": "NG=F",
        "Copper (COMEX)": "HG=F",
    }


# ============================================================
# INTRADAY SCANNER
# ============================================================

if scanner == "Intraday":

    st.subheader("INTRADAY | 1H • 15M • 5M")

    sectors = list(intraday_engine.SECTORS.keys())

    picked = st.multiselect(
        "SELECT SECTORS",
        sectors,
        default=sectors,
        key="intraday_sectors",
    )

    run_clicked = st.button(
        "RUN INTRADAY SCAN",
        type="primary",
        use_container_width=True,
        key="run_intraday",
    )

    if run_clicked:

        if not picked:
            st.warning("Select at least one sector.")

        else:
            try:
                with st.spinner("Scanning NSE stocks..."):

                    rows, skipped = intraday_engine.run_scan(
                        picked,
                        force=force_refresh,
                    )

                st.session_state["intraday_result"] = {
                    "rows": rows,
                    "skipped": skipped,
                    "at": time.time(),
                }

                st.success("Intraday scan completed.")

            except Exception as exc:
                st.error(f"Intraday scan failed: {exc}")

    result = st.session_state["intraday_result"]

    if result is not None:

        # =====================================================
        # TOP 3 STOCK PICKS | DYNAMIC SUMMARY
        # =====================================================

        scan_rows = result.get("rows", [])

        def safe_number(value):
            try:
                number = float(value)
                return number if pd.notna(number) else 0.0
            except (TypeError, ValueError):
                return 0.0

        eligible = [
            row for row in scan_rows
            if str(row.get("Status", "")).upper()
            in ("BUY", "WAIT")
        ]

        top_picks = sorted(
            eligible,
            key=lambda row: (
                str(row.get("Status", "")).upper() == "BUY",
                safe_number(row.get("Score")),
                safe_number(row.get("Volume x")),
            ),
            reverse=True,
        )[:3]

        if top_picks:

            st.markdown("### TOP 3 STOCK PICKS")

            for index, row in enumerate(top_picks, 1):

                status = str(row.get("Status", "")).upper()

                if status == "BUY":
                    color = "#00C853"
                    bg = "#092719"
                else:
                    color = "#E6B800"
                    bg = "#302800"

                stock = str(row.get("Stock", "N/A"))
                score = row.get("Score", "N/A")
                volume = row.get("Volume x", "N/A")
                rsi = row.get("RSI 15M", "N/A")
                ltp = row.get("LTP", "N/A")

                st.markdown(
                    f"""
                    <div style="
                        background:{bg};
                        border:1px solid {color};
                        border-radius:10px;
                        padding:12px;
                        margin-bottom:9px;
                        color:#F2F2F2;
                    ">
                        <div style="
                            display:flex;
                            justify-content:space-between;
                            font-weight:700;
                            font-size:17px;
                        ">
                            <span>{index:02d}. {stock}</span>
                            <span style="color:{color}">
                                {status}
                            </span>
                        </div>
                        <div style="
                            display:flex;
                            justify-content:space-between;
                            align-items:center;
                            gap:8px;
                            margin-top:10px;
                            font-size:13px;
                            color:#BFC5C0;
                        ">
                            <span>
                                Score {score} · Volume {volume}x · RSI {rsi}
                            </span>
                            <strong style="
                                color:white;
                                font-size:15px;
                                white-space:nowrap;
                            ">
                                ₹{ltp}
                            </strong>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                
        st.subheader("INTRADAY RESULTS")

        render_compact_table(
            result.get("rows", []),
            [
                "Stock",
                "Status",
                "Score",
                "Volume x",
                "RSI 15M",
                "LTP",
                "Change %",
                "Entry",
                "Stop Loss",
                "Target",
                "Risk %",
                "Price Time",
                "Breakout Time",
                "Sector",
            ],
            "intraday",
        )

        show_scan_time(result.get("at"))

        skipped = result.get("skipped", [])

        if skipped:

            with st.expander(
                f"SKIPPED / DATA ISSUES ({len(skipped)})"
            ):

                st.dataframe(
                    pd.DataFrame(
                        skipped,
                        columns=["Symbol", "Reason"],
                    ),
                    use_container_width=True,
                    hide_index=True,
                )


# ============================================================
# DELIVERY SCANNER
# ============================================================

elif scanner == "Delivery":

    st.subheader("DELIVERY | DAILY • WEEKLY")

    sectors = list(delivery_engine.SECTORS.keys())

    picked = st.multiselect(
        "SELECT SECTORS",
        sectors,
        default=sectors,
        key="delivery_sectors",
    )

    run_clicked = st.button(
        "RUN DELIVERY SCAN",
        type="primary",
        use_container_width=True,
        key="run_delivery",
    )

    if run_clicked:

        if not picked:
            st.warning("Select at least one sector.")

        else:
            try:
                with st.spinner("Scanning delivery stocks..."):

                    picks, skipped, all_rows = (
                        delivery_engine.scan_market(
                            picked,
                            force_refresh=force_refresh,
                        )
                    )

                st.session_state["delivery_result"] = {
                    "picks": picks,
                    "skipped": skipped,
                    "rows": all_rows,
                    "at": time.time(),
                }

                st.success("Delivery scan completed.")

            except Exception as exc:
                st.error(f"Delivery scan failed: {exc}")

    result = st.session_state["delivery_result"]

    if result is not None:

        st.subheader("DELIVERY RESULTS")

        render_compact_table(
            result.get("rows", []),
            [
                "symbol",
                "signal",
                "score",
                "volume_ratio",
                "price",
                "entry",
                "stop_loss",
                "target",
                "risk_reward",
                "rsi",
            ],
            "delivery",
        )

        show_scan_time(result.get("at"))

        skipped = result.get("skipped", [])

        if skipped:

            with st.expander(
                f"SKIPPED / DATA ISSUES ({len(skipped)})"
            ):

                st.dataframe(
                    pd.DataFrame(
                        skipped,
                        columns=["Symbol", "Reason"],
                    ),
                    use_container_width=True,
                    hide_index=True,
                )


# ============================================================
# COMMODITY SCANNER
# ============================================================

else:

    st.subheader("COMMODITY | GLOBAL FUTURES")

    st.warning(
        "Yahoo global futures reference data. "
        "This is not an MCX India contract feed."
    )

    commodities = list(
        commodity_engine.COMMODITIES.keys()
    )

    picked = st.multiselect(
        "SELECT COMMODITIES",
        commodities,
        default=commodities,
        key="commodity_selection",
    )

    run_clicked = st.button(
        "RUN COMMODITY SCAN",
        type="primary",
        use_container_width=True,
        key="run_commodity",
    )

    if run_clicked:

        if not picked:
            st.warning("Select at least one commodity.")

        else:
            try:
                with st.spinner("Scanning commodity markets..."):

                    rows, errors = (
                        commodity_engine.scan_commodities(
                            picked
                        )
                    )

                st.session_state["commodity_result"] = {
                    "rows": rows,
                    "errors": errors,
                    "at": time.time(),
                }

                st.success("Commodity scan completed.")

            except Exception as exc:
                st.error(f"Commodity scan failed: {exc}")

    result = st.session_state["commodity_result"]

    if result is not None:

        st.subheader("COMMODITY RESULTS")

        commodity_rows = []

        for row in result.get("rows", []):

            item = dict(row)

            status = str(
                item.get("status", "WAIT")
            ).upper()

            direction = str(
                item.get("direction", "NONE")
            ).upper()

            if status == "SETUP_CONFIRMED":

                if direction == "LONG":
                    signal = "BUY"

                elif direction == "SHORT":
                    signal = "SELL"

                else:
                    signal = "WAIT"

            elif status == "BLOCKED":
                signal = "AVOID"

            else:
                signal = "WAIT"

            item["Signal"] = signal

            commodity_rows.append(item)

        render_compact_table(
            commodity_rows,
            [
                "symbol",
                "Signal",
                "direction",
                "score",
                "volume_ratio",
                "price",
                "entry",
                "stop_loss",
                "target",
                "status",
                "timestamp",
            ],
            "commodity",
        )

        show_scan_time(result.get("at"))

        errors = result.get("errors", [])

        if errors:

            with st.expander(
                f"DATA ERRORS ({len(errors)})"
            ):

                st.dataframe(
                    pd.DataFrame(errors),
                    use_container_width=True,
                    hide_index=True,
                )


# ============================================================
# FOOTER
# ============================================================

st.divider()

st.caption(
    "SWIFT TRADE | DYNAMIC CLASSIC DASHBOARD | "
    "Yahoo Finance Research Data | "
    "Verify market data with your broker before trading."
)
