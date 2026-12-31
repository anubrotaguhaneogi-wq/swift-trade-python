
from __future__ import annotations

import time
import pandas as pd
import streamlit as st

import intraday_engine
import delivery_engine
import commodity_engine


# ============================================================
# SWIFT TRADE | MINIMALIST DARK DASHBOARD
# VERSION: 4.0.0
# ============================================================

st.set_page_config(
    page_title="SWIFT TRADE | Smart Scanner",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ============================================================
# THEME | DARK HIGH CONTRAST
# ============================================================

st.markdown("""
<style>

:root {
    --bg: #050607;
    --panel: #101315;
    --panel2: #171B1E;
    --border: #30383B;
    --text: #F2F5F4;
    --muted: #929C9A;
    --green: #00E676;
    --red: #FF4545;
    --gold: #D4AF37;
}

.stApp {
    background: var(--bg);
    color: var(--text);
}

.block-container {
    max-width: 1800px;
    padding: 1rem 1rem 2rem 1rem;
}

h1, h2, h3 {
    color: var(--text) !important;
    font-weight: 800 !important;
}

p, label, span {
    color: var(--text);
}

header[data-testid="stHeader"] {
    background: var(--bg);
}

#MainMenu {
    visibility: hidden;
}

footer {
    visibility: hidden;
}

.stButton > button {
    background: var(--panel2);
    color: var(--green);
    border: 1px solid var(--green);
    border-radius: 6px;
    min-height: 40px;
    font-weight: 800;
    transition: 0.2s;
}

.stButton > button:hover {
    background: var(--green);
    color: #000000;
    border-color: var(--green);
}

div[data-baseweb="select"] > div {
    background: var(--panel);
    border: 1px solid var(--border);
}

[data-testid="stMetric"] {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 12px;
}

[data-testid="stDataFrame"] {
    border: 1px solid var(--border);
    border-radius: 8px;
}

[data-testid="stExpander"] {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 8px;
}

[data-testid="stCaptionContainer"] {
    color: var(--muted);
}

hr {
    border-color: var(--border);
}

.swift-header {
    background: #0D1113;
    border: 1px solid var(--border);
    border-left: 4px solid var(--green);
    border-radius: 8px;
    padding: 18px;
    margin-bottom: 18px;
}

.swift-title {
    color: var(--green);
    font-size: 30px;
    font-weight: 900;
    letter-spacing: 2px;
}

.swift-subtitle {
    color: var(--muted);
    font-size: 11px;
    letter-spacing: 1px;
    margin-top: 5px;
}

.section-label {
    color: var(--muted);
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 1.5px;
}

.signal-buy {
    color: var(--green);
    font-weight: 900;
}

.signal-sell {
    color: var(--red);
    font-weight: 900;
}

.signal-wait {
    color: var(--gold);
    font-weight: 900;
}

</style>
""", unsafe_allow_html=True)


# ============================================================
# DASHBOARD HEADER
# ============================================================

st.markdown("""
<div class="swift-header">
    <div class="swift-title">SWIFT TRADE</div>
    <div class="swift-subtitle">
        SMART MARKET SCANNER
        &nbsp; | &nbsp;
        INTRADAY
        &nbsp; | &nbsp;
        DELIVERY
        &nbsp; | &nbsp;
        COMMODITY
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
# COMMON HELPER FUNCTIONS
# ============================================================

def safe_number(value, default=0.0):
    try:
        number = float(value)

        if pd.notna(number):
            return number

        return default

    except (TypeError, ValueError):
        return default


def show_scan_time(timestamp):

    if timestamp:
        st.caption(
            "LAST SCAN: "
            + time.strftime(
                "%d-%m-%Y %H:%M:%S",
                time.localtime(timestamp),
            )
        )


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

    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        height=min(480, 42 + len(df) * 35),
    )

    st.download_button(
        label="DOWNLOAD CSV",
        data=df.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"swift_trade_{key}.csv",
        mime="text/csv",
        key=f"download_{key}",
    )


# ============================================================
# END OF PART 1
# NEXT: PART 2
# ============================================================

# ============================================================
# SCANNER SELECTION
# ============================================================

st.markdown(
    '<div class="section-label">MARKET SCANNER CONTROL</div>',
    unsafe_allow_html=True,
)

scanner = st.radio(
    "SELECT SCANNER",
    ["Intraday", "Delivery", "Commodity"],
    horizontal=True,
    key="active_scanner",
)

force_refresh = st.checkbox(
    "Force Refresh",
    value=False,
    help="Request fresh market data.",
)

st.divider()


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

    st.subheader("INTRADAY SCANNER")
    st.caption("1H TREND  |  15M SETUP  |  5M ENTRY")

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
                st.error(
                    f"Intraday scan failed: {exc}"
                )

    result = st.session_state["intraday_result"]

    if result is not None:

        scan_rows = result.get("rows", [])

        # ----------------------------------------------------
        # TOP 3 STOCK PICKS
        # ----------------------------------------------------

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

                status = str(
                    row.get("Status", "WAIT")
                ).upper()

                if status == "BUY":
                    color = "#00E676"
                    bg = "#092719"
                else:
                    color = "#D4AF37"
                    bg = "#29230B"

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
                        border-radius:8px;
                        padding:13px;
                        margin-bottom:9px;
                    ">
                        <div style="
                            display:flex;
                            justify-content:space-between;
                            font-weight:800;
                            font-size:17px;
                            color:#FFFFFF;
                        ">
                            <span>{index:02d}. {stock}</span>
                            <span style="color:{color}">
                                {status}
                            </span>
                        </div>

                        <div style="
                            display:flex;
                            justify-content:space-between;
                            margin-top:10px;
                            font-size:12px;
                            color:#C5CDCA;
                        ">
                            <span>
                                Score {score}
                                | Volume {volume}x
                                | RSI {rsi}
                            </span>

                            <strong style="
                                color:#FFFFFF;
                                font-size:15px;
                            ">
                                ₹{ltp}
                            </strong>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        # ----------------------------------------------------
        # INTRADAY RESULTS TABLE
        # ----------------------------------------------------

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
# END OF PART 2
# NEXT: PART 3
# ============================================================

# ============================================================
# DELIVERY SCANNER
# ============================================================

elif scanner == "Delivery":

    st.subheader("DELIVERY SCANNER")
    st.caption("DAILY TREND  |  WEEKLY CONFIRMATION")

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
                st.error(
                    f"Delivery scan failed: {exc}"
                )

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
                    pd.DataFrame(skipped),
                    use_container_width=True,
                    hide_index=True,
                )


# ============================================================
# COMMODITY SCANNER
# ============================================================

else:

    st.subheader("COMMODITY SCANNER")

    st.caption(
        "GLOBAL FUTURES REFERENCE DATA"
    )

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
            st.warning(
                "Select at least one commodity."
            )

        else:
            try:
                with st.spinner(
                    "Scanning commodity markets..."
                ):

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

                st.success(
                    "Commodity scan completed."
                )

            except Exception as exc:
                st.error(
                    f"Commodity scan failed: {exc}"
                )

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

st.markdown("""
<div style="
    text-align:center;
    padding:12px;
    color:#929C9A;
    font-size:11px;
    letter-spacing:1px;
">
    SWIFT TRADE | SMART MARKET SCANNER
    <br>
    MARKET DATA MUST BE VERIFIED BEFORE TRADING
    <br>
    VERSION 4.0.0
</div>
""", unsafe_allow_html=True)

# ============================================================
# END OF SWIFT TRADE DASHBOARD
# ============================================================
