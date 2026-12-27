from __future__ import annotations

import pandas as pd
import streamlit as st

import intraday_engine
import delivery_engine
import commodity_engine
# Commodity engine compatibility fallback
if not hasattr(commodity_engine, "COMMODITIES"):
    commodity_engine.COMMODITIES = {
        "Gold (COMEX)": "GC=F",
        "Silver (COMEX)": "SI=F",
        "Crude Oil (WTI)": "CL=F",
        "Natural Gas (NYMEX)": "NG=F",
        "Copper (COMEX)": "HG=F",
    }
st.set_page_config(
    page_title="Swift Trade | Multi Scanner",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>

.stApp {
    background:
        radial-gradient(circle at top left, #10233d 0%, #07111f 35%, #030912 100%);
    color: #f5f7fa;
}

.block-container {
    max-width: 1500px;
    padding-top: 1.2rem;
}

h1, h2, h3 {
    color: #ffffff !important;
}

[data-testid="stMetric"] {
    background: rgba(8, 25, 45, 0.85);
    border: 1px solid #164d7a;
    border-radius: 14px;
    padding: 14px;
}

[data-testid="stMetricValue"] {
    color: #00e676 !important;
}

.stButton > button {
    border-radius: 10px;
    font-weight: 700;
    border: 1px solid #1769aa;
    background: #092544;
    color: white;
}

.stButton > button:hover {
    border-color: #00e676;
    color: #00e676;
}

div[data-baseweb="select"] > div {
    background-color: #0b1728;
    border-color: #1d527d;
}

div[data-baseweb="input"] > div {
    background-color: #0b1728;
    border-color: #1d527d;
}

.swift-card {
    background: linear-gradient(145deg, #0a1d33, #06111f);
    border: 1px solid #174d78;
    border-radius: 16px;
    padding: 18px;
    margin-bottom: 15px;
    box-shadow: 0 8px 25px rgba(0,0,0,0.25);
}

.buy {
    color: #00e676;
    font-weight: 800;
    font-size: 20px;
}

.wait {
    color: #ffca28;
    font-weight: 800;
    font-size: 20px;
}

.sell {
    color: #ff5252;
    font-weight: 800;
    font-size: 20px;
}

.small-muted {
    color: #9fb0c0;
    font-size: 13px;
}

</style>
""", unsafe_allow_html=True)

# ------------------------------------------------------------
# SWIFT TRADE — ONE SELECTED ENGINE PER RUN
# ------------------------------------------------------------

st.markdown("""
    # 📈 Swift Trade
    ### তিনটি আলাদা Scanner • একটি Dashboard
""")
st.caption("শুধু নির্বাচিত Scanner চলবে। Intraday, Delivery ও Commodity ফলাফল আলাদা রাখা হয়।")

# Independent result stores: changing scanner never overwrites another scanner's result.
for _key in ("intraday_result", "delivery_result", "commodity_result"):
    if _key not in st.session_state:
        st.session_state[_key] = None

c1, c2, c3 = st.columns(3)
with c1:
    st.metric("Intraday Engine", "READY")
with c2:
    st.metric("Delivery Engine", "READY")
with c3:
    st.metric("Commodity Engine", "REFERENCE")

st.subheader("Scanner নির্বাচন করুন")
scanner = st.radio(
    "কোন Scanner চালাবেন?",
    ["Intraday", "Delivery", "Commodity"],
    horizontal=True,
    key="active_scanner",
)

force_refresh = st.checkbox("Force refresh (cached data এড়িয়ে নতুন ডেটা আনুন)", value=False)

if scanner == "Intraday":
    st.subheader("Intraday Scanner — 1H / 15M / 5M")
    sectors = list(intraday_engine.SECTORS.keys())
    picked = st.multiselect("Sector নির্বাচন করুন", sectors, default=sectors, key="intraday_sectors")
    run_clicked = st.button("🔍 RUN INTRADAY SCAN", type="primary", use_container_width=True, key="run_intraday")
    if run_clicked:
        if not picked:
            st.warning("কমপক্ষে একটি Sector নির্বাচন করুন।")
        else:
            with st.spinner("Intraday market data সংগ্রহ ও বিশ্লেষণ চলছে..."):
                rows, skipped = intraday_engine.run_scan(picked, force=force_refresh)
            st.session_state["intraday_result"] = {"rows": rows, "skipped": skipped}
    
    result = st.session_state["intraday_result"]
    if result is not None:
        rows = result["rows"]
        st.subheader("Intraday Results")

        if rows:
            for index, row in enumerate(rows, start=1):
                st.markdown("---")

                col1, col2 = st.columns([2, 1])

                with col1:
                    st.markdown(f"### {row.get('Stock', 'Unknown')}")

                with col2:
                    status = str(row.get("Status", "UNKNOWN"))

                    if status == "BUY":
                        st.success(status)
                    elif status in ("WAIT", "TRIGGER"):
                        st.warning(status)
                    else:
                        st.error(status)

                score_col, volume_col = st.columns(2)

                score_col.metric(
                    "Score",
                    row.get("Score", "N/A")
                )

                volume = row.get("Volume x")
                volume_label = (
                    f"{float(volume):.2f}x"
                    if pd.notna(volume)
                    else "N/A"
                )

                volume_col.metric(
                    "Volume Ratio",
                    volume_label
                )

                with st.expander("VIEW DETAILS"):
                    details = pd.DataFrame([
                        {"Field": key, "Value": value}
                        for key, value in row.items()
                        if not str(key).startswith("_")
                    ])

                    st.dataframe(
                        details,
                        use_container_width=True,
                        hide_index=True
                    )

        else:
            st.info("এই স্ক্যানে কোনো উপযুক্ত সেটআপ পাওয়া যায়নি।")

        if result["skipped"]:
            with st.expander(
                f"Skipped / Data issues ({len(result['skipped'])})"
            ):
                st.dataframe(
                    pd.DataFrame(
                        result["skipped"],
                        columns=["Symbol", "Reason"]
                    ),
                    use_container_width=True,
                    hide_index=True
                )
                

elif scanner == "Delivery":
    st.subheader("Delivery Scanner — Daily / Weekly • 15–30 trading days")
    sectors = list(delivery_engine.SECTORS.keys())
    picked = st.multiselect("Sector নির্বাচন করুন", sectors, default=sectors, key="delivery_sectors")
    run_clicked = st.button("🔍 RUN DELIVERY SCAN", type="primary", use_container_width=True, key="run_delivery")
    if run_clicked:
        if not picked:
            st.warning("কমপক্ষে একটি Sector নির্বাচন করুন।")
        else:
            with st.spinner("Delivery daily data সংগ্রহ ও বিশ্লেষণ চলছে..."):
                picks, skipped, all_rows = delivery_engine.scan_market(picked, force_refresh=force_refresh)
            st.session_state["delivery_result"] = {"picks": picks, "skipped": skipped, "rows": all_rows}

    result = st.session_state["delivery_result"]
    if result is not None:
        rows = result["rows"]
        st.subheader("Delivery Results")

        if rows:
            for index, row in enumerate(rows, start=1):
                st.markdown("---")

                col1, col2 = st.columns([2, 1])

                with col1:
                    st.markdown(
                        f"### {row.get('symbol', 'Unknown')}"
                    )

                with col2:
                    signal = str(row.get("signal", "UNKNOWN"))

                    if signal == "BUY":
                        st.success(signal)
                    elif signal == "WAIT":
                        st.warning(signal)
                    else:
                        st.info(signal)

                
    result = st.session_state["commodity_result"]

    if result is not None:
        st.subheader("Commodity Results")

        if result["rows"]:
            for row in result["rows"]:
                with st.container(border=True):

                    symbol = row.get("symbol", "UNKNOWN")
                    direction = row.get("direction", "NONE")
                    status = row.get("status", "WAIT")
                    score = int(row.get("score") or 0)
                    volume = row.get("volume_ratio")

                    if status == "SETUP_CONFIRMED":
                        signal = (
                            "BUY" if direction == "LONG"
                            else "SELL" if direction == "SHORT"
                            else "WAIT"
                        )
                    elif status == "BLOCKED":
                        signal = "DATA BLOCKED"
                    else:
                        signal = "WAIT"

                    col1, col2 = st.columns([2, 1])

                    with col1:
                        st.markdown(f"### {symbol}")

                    with col2:
                        if signal == "BUY":
                            st.success(signal)
                        elif signal == "SELL":
                            st.error(signal)
                        elif signal == "WAIT":
                            st.warning(signal)
                        else:
                            st.info(signal)

                    score_col, volume_col = st.columns(2)

                    with score_col:
                        st.metric("SCORE", f"{score}/3")
                        st.progress(max(0.0, min(score / 3, 1.0)))

                    with volume_col:
                        volume_text = (
                            f"{float(volume):.2f}x"
                            if volume is not None and pd.notna(volume)
                            else "N/A"
                        )
                        st.metric("VOLUME RATIO", volume_text)

                    if status == "BLOCKED":
                        st.caption("Data Status: Blocked")
                    elif row.get("timestamp"):
                        st.caption("Data Status: Timestamp available")
                    else:
                        st.caption("Data Status: Check required")

                    with st.expander("VIEW DETAILS"):
                        details = pd.DataFrame([
                            {"Field": key, "Value": value}
                            for key, value in row.items()
                        ])
                        st.dataframe(
                            details,
                            use_container_width=True,
                            hide_index=True
                        )

        else:
            st.info("No Commodity results available.")

        if result["errors"]:
            with st.expander(
                f"Data Errors ({len(result['errors'])})"
            ):
                st.dataframe(
                    pd.DataFrame(result["errors"]),
                    use_container_width=True,
                    hide_index=True
                )
                
                with st.expander("VIEW DETAILS"):
                    details = pd.DataFrame([
                        {"Field": key, "Value": value}
                        for key, value in row.items()
                    ])

                    st.dataframe(
                        details,
                        use_container_width=True,
                        hide_index=True
                    )

        else:
            st.info("এই স্ক্যানে কোনো উপযুক্ত সেটআপ পাওয়া যায়নি।")

        if result["skipped"]:
            with st.expander(
                f"Skipped / Data issues ({len(result['skipped'])})"
            ):
                st.dataframe(
                    pd.DataFrame(
                        result["skipped"],
                        columns=["Symbol", "Reason"]
                    ),
                    use_container_width=True,
                    hide_index=True
                )
                
else:
    st.subheader("Commodity Scanner — Global Futures Reference")
    st.warning("এটি Yahoo global futures reference data; MCX India contract feed নয়। এই ফলাফল দেখে MCX trade execute করবেন না।")
    commodities = list(commodity_engine.COMMODITIES.keys())
    picked = st.multiselect("Commodity নির্বাচন করুন", commodities, default=commodities, key="commodity_selection")
    run_clicked = st.button("🔍 RUN COMMODITY SCAN", type="primary", use_container_width=True, key="run_commodity")
    if run_clicked:
        if not picked:
            st.warning("কমপক্ষে একটি Commodity নির্বাচন করুন।")
        else:
            with st.spinner("Commodity reference data সংগ্রহ ও বিশ্লেষণ চলছে..."):
                rows, errors = commodity_engine.scan_commodities(picked)
            st.session_state["commodity_result"] = {"rows": rows, "errors": errors}
    result = st.session_state["commodity_result"]
    if result is not None:
        st.subheader("Commodity ফলাফল")
        if result["rows"]:
            st.dataframe(pd.DataFrame(result["rows"]), use_container_width=True, hide_index=True)
        else:
            st.info("কোনো Commodity result পাওয়া যায়নি।")
        if result["errors"]:
            with st.expander(f"Data errors ({len(result['errors'])})"):
                st.dataframe(pd.DataFrame(result["errors"]), use_container_width=True, hide_index=True)

st.divider()
st.caption("ডেটা সোর্স: Yahoo Finance • এটি research/scanning tool, broker execution নয়। Live trading-এর আগে broker data মিলিয়ে paper-trading validation আবশ্যক।")
