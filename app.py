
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

/* SWIFT TRADE PREMIUM TERMINAL */

:root {
    --bg: #080B10;
    --panel: #101720;
    --panel-2: #151F29;
    --panel-3: #1A2630;
    --border: #293744;
    --gold: #D6B45C;
    --gold-light: #F2D68B;
    --green: #00D68F;
    --green-dark: #073A2B;
    --red: #FF5968;
    --yellow: #F2BE55;
    --text: #E8EEF3;
    --muted: #91A0AD;
}

/* MAIN APPLICATION */

.stApp {
    background:
        radial-gradient(
            ellipse at top center,
            #17251F 0%,
            #0B1117 42%,
            #080B10 100%
        );
    color: var(--text);
}

[data-testid="stHeader"] {
    background: rgba(8, 11, 16, 0.92);
}

.block-container {
    max-width: 1750px;
    padding: 1.4rem 1.5rem 2rem 1.5rem;
}

/* TYPOGRAPHY */

html, body, [class*="css"] {
    font-family: "Inter", "Segoe UI", sans-serif;
}

h1, h2, h3 {
    color: var(--gold-light) !important;
    font-weight: 800 !important;
}

p, label {
    color: var(--text);
}
   /* PREMIUM HEADER */

.swift-header {
    background: linear-gradient(
        115deg,
        #101C1C 0%,
        #152820 52%,
        #211B10 100%
    );
    border: 1px solid #796638;
    border-left: 5px solid var(--gold);
    border-radius: 14px;
    padding: 25px 28px;
    margin-bottom: 22px;
    box-shadow: 0 12px 32px rgba(0,0,0,0.35);
}

/* BRAND TITLE */

.swift-title {
    color: var(--gold-light);
    font-size: 34px;
    font-weight: 950;
    letter-spacing: 3px;
    line-height: 1.2;
}

.swift-subtitle {
    color: #A9B9B1;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.8px;
    margin-top: 7px;
} 

/* PREMIUM BUTTONS */

.stButton > button {
    background: linear-gradient(135deg, #E5C777, #B18B3D);
    color: #10150F !important;
    border: 1px solid #E5C777;
    border-radius: 9px;
    min-height: 43px;
    font-weight: 900;
    font-size: 13px;
    letter-spacing: 0.5px;
    transition: all 0.2s ease;
}

.stButton > button:hover {
    background: #F5DEA0;
    color: #080B10 !important;
    border-color: #F5DEA0;
    transform: translateY(-1px);
}

.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #00D68F, #07885F);
    color: #04130E !important;
    border: 1px solid #00D68F;
}

div[role="radiogroup"] {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 11px;
    padding: 11px 14px;
    gap: 13px;
}

div[role="radiogroup"] label {
    color: var(--text);
    font-weight: 700;
}
.signal-sell {
    color: var(--red);
    font-weight: 900;
}

.signal-wait {
    color: var(--gold);
    font-weight: 900;
}
/* PREMIUM SECTOR TAGS */

span[data-baseweb="tag"] {
    background: #123C30 !important;
    border: 1px solid #00A878 !important;
    border-radius: 7px !important;
}

span[data-baseweb="tag"] span {
    color: #D9FBEF !important;
    font-weight: 700 !important;
}

span[data-baseweb="tag"] svg {
    fill: #D6B45C !important;
    color: #D6B45C !important;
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

            df = df[first]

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

                # USE ENGINE FINAL TOP 3 RANKING
        
        top_picks = scan_rows[:3]

        if top_picks:
            st.markdown("### TOP 3 STOCK PICKS")

            for index, row in enumerate(top_picks, 1):

                status = str(
                    row.get("Status", "WAIT")
                ).upper()

                if status == "BUY":
                    color = "#00E676"
                    bg = "#092719"

                elif status == "NEAR":
                    color = "#29B6F6"
                    bg = "#102638"

                else:
                    color = "#D4AF37"
                    bg = "#302800"

                stock = str(row.get("Stock", "N/A"))
                score = row.get("Score", "N/A")
                volume = row.get("Volume x", "N/A")
                rsi = row.get("RSI 15M", "N/A")
                ltp = row.get("LTP", "N/A")

                st.markdown(
                    f"""<div style="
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
<span style="color:{color}">{status}</span>
</div>
<div style="
display:flex;
justify-content:space-between;
align-items:center;
margin-top:10px;
font-size:12px;
color:#C5CDCA;
">
<span>Score {score} | Volume {volume}x | RSI {rsi}</span>
<strong style="color:#FFFFFF;font-size:15px;">
₹{ltp}
</strong>
</div>
</div>""",
                    unsafe_allow_html=True,
                )
                
                
        # ----------------------------------------------------
        # INTRADAY RESULTS TABLE
        # ----------------------------------------------------

        st.subheader("INTRADAY RESULTS")

        render_compact_table(
            result.get("rows", []),
            [
                "Rank",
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

            all_rows = result.get("rows", [])
            top_delivery = all_rows[:10]
            top_3_delivery = top_delivery[:3]

            if top_3_delivery:
                st.markdown("### TOP 3 DELIVERY PICKS")

                for index, row in enumerate(top_3_delivery, 1):
                    sig = str(row.get("signal", "WAIT")).upper()
                    if sig == "BUY":
                        color, bg = "#00E676", "#092719"
                    elif sig == "NEAR BUY":
                        color, bg = "#29B6F6", "#102638"
                    else:
                        color, bg = "#D4AF37", "#302800"

                    sym = str(row.get("symbol", "N/A"))
                    score = row.get("score", "N/A")
                    vol_ratio = row.get("volume_ratio", "N/A")
                    price = row.get("price", "N/A")

                    st.markdown(
                        f"""<div style="
background:{bg};
border:1px solid {color};
border-radius:8px;
padding:13px;
margin-bottom:9px;
">
<div style="display:flex;justify-content:space-between;font-weight:800;font-size:17px;color:#FFFFFF;">
<span>{index:02d}. {sym}</span>
<span style="color:{color}">{sig}</span>
</div>
<div style="display:flex;justify-content:space-between;align-items:center;margin-top:10px;font-size:12px;color:#C5CDCA;">
<span>Score {score} | Vol {vol_ratio}x</span>
<strong style="color:#FFFFFF;font-size:15px;">₹{price}</strong>
</div>
</div>""",
                        unsafe_allow_html=True,
                    )
         if st.button("View Details", key=f"del_detail_{index}_{sym}"):
            st.session_state["selected_delivery_row"] = row
            
            st.subheader("DELIVERY RESULTS")

            render_compact_table(
                top_delivery,
            [
                "symbol",
                "signal",
                "score",
                "volume_ratio",
                "price",
                "rsi",
            ],
                
                "delivery",
            )
    selected_row = st.session_state.get("selected_delivery_row")
    if selected_row:
        with st.expander(f"Details: {selected_row.get('symbol', '')}", expanded=True):
            st.json(selected_row)
            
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
