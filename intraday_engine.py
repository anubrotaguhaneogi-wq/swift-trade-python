"""SWIFT TRADE | Intraday signal engine | NSE | 1H + 15M + 5M."""
from __future__ import annotations
from typing import Any, Dict, Optional
import numpy as np
import pandas as pd

ENGINE_NAME = "SWIFT TRADE INTRADAY"
ENGINE_VERSION = "2.0.0"
TIMEFRAMES = {"trend": "1h", "setup": "15m", "entry": "5m"}
EMA_FAST, EMA_MID, EMA_SLOW = 9, 20, 50
RSI_PERIOD, ATR_PERIOD = 14, 14
MACD_FAST, MACD_SLOW, MACD_SIGNAL = 12, 26, 9
MIN_BARS, RESISTANCE_LOOKBACK = 60, 20
MIN_VOLUME_RATIO, RSI_MIN, RSI_MAX = 1.30, 50.0, 70.0
MIN_RISK_REWARD, MAX_ENTRY_EXTENSION_PCT, MAX_ENTRY_RISK_PCT = 2.0, 1.5, 1.5
MAX_SIGNALS = 3
REQUIRED_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]

SECTORS = {
    "Bank": ["KOTAKBANK","ICICIBANK","SBIN","HDFCBANK","AXISBANK"],
    "IT": ["TCS","HCLTECH","INFY","WIPRO","TECHM"],
    "Auto": ["M&M","MARUTI","BAJAJ-AUTO","EICHERMOT"],
    "Pharma": ["DRREDDY","DIVISLAB","SUNPHARMA","CIPLA"],
    "Energy": ["RELIANCE","ONGC","COALINDIA","NTPC"],
    "FMCG": ["ITC","HINDUNILVR","NESTLEIND","BRITANNIA"],
    "Metal": ["TATASTEEL","JSWSTEEL","HINDALCO","VEDL"],
    "PSU": ["BEL","IRFC","RVNL","BHEL"],
    "Defence": ["HAL","BEL","BHEL","MAZDOCK"],
    "Others": ["ASIANPAINT","TITAN","TRENT","ADANIENT","LT"],
}

def validate_frame(frame: Optional[pd.DataFrame], min_bars: int = MIN_BARS) -> bool:
    if not isinstance(frame, pd.DataFrame) or len(frame) < min_bars:
        return False
    if not all(c in frame.columns for c in REQUIRED_COLUMNS):
        return False
    if not isinstance(frame.index, pd.DatetimeIndex) or frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
        return False
    try:
        x = frame[REQUIRED_COLUMNS].apply(pd.to_numeric, errors="coerce")
        if not np.isfinite(x.to_numpy(dtype=float)).all():
            return False
        return bool((x["Volume"] >= 0).all() and (x["High"] >= x["Low"]).all() and (x["Low"] > 0).all())
    except Exception:
        return False

def calculate_indicators(frame: pd.DataFrame) -> pd.DataFrame:
    if not validate_frame(frame):
        return pd.DataFrame()
    d = frame.copy()
    c, h, l = d["Close"], d["High"], d["Low"]
    d["EMA9"] = c.ewm(span=EMA_FAST, adjust=False).mean()
    d["EMA20"] = c.ewm(span=EMA_MID, adjust=False).mean()
    d["EMA50"] = c.ewm(span=EMA_SLOW, adjust=False).mean()
    delta = c.diff()
    ag = delta.clip(lower=0).ewm(alpha=1/RSI_PERIOD, adjust=False, min_periods=RSI_PERIOD).mean()
    al = (-delta.clip(upper=0)).ewm(alpha=1/RSI_PERIOD, adjust=False, min_periods=RSI_PERIOD).mean()
    rs = ag / al.replace(0, np.nan)
    d["RSI"] = (100 - 100/(1+rs)).fillna(100.0)
    mf = c.ewm(span=MACD_FAST, adjust=False).mean()
    ms = c.ewm(span=MACD_SLOW, adjust=False).mean()
    d["MACD"] = mf - ms
    d["MACD_SIGNAL"] = d["MACD"].ewm(span=MACD_SIGNAL, adjust=False).mean()
    pc = c.shift(1)
    tr = pd.concat([h-l, (h-pc).abs(), (l-pc).abs()], axis=1).max(axis=1)
    d["ATR"] = tr.ewm(alpha=1/ATR_PERIOD, adjust=False, min_periods=ATR_PERIOD).mean()
    d["VOLUME_AVG"] = d["Volume"].shift(1).rolling(20, min_periods=10).mean()
    d["VOLUME_RATIO"] = d["Volume"] / d["VOLUME_AVG"].replace(0, np.nan)
    return d

def analyze_trend(hourly: pd.DataFrame) -> Dict[str, Any]:
    d = calculate_indicators(hourly)
    if d.empty or pd.isna(d.iloc[-1]["EMA50"]):
        return {"valid": False, "bullish": False, "reason": "Insufficient 1H history"}
    c, p = d.iloc[-1], d.iloc[-2]
    ok = bool(c.Close > c.EMA20 > c.EMA50 and c.EMA20 >= p.EMA20)
    return {"valid": True, "bullish": ok, "reason": "1H uptrend" if ok else "1H trend not confirmed"}

def analyze_setup(fifteen_min: pd.DataFrame) -> Dict[str, Any]:
    d = calculate_indicators(fifteen_min)
    if d.empty or pd.isna(d.iloc[-1]["VOLUME_RATIO"]):
        return {"valid": False, "bullish": False, "score": 0, "reason": "Insufficient 15M history"}
    c, p = d.iloc[-1], d.iloc[-2]
    prior = d.iloc[-(RESISTANCE_LOOKBACK+1):-1]
    if len(prior) < RESISTANCE_LOOKBACK:
        return {"valid": False, "bullish": False, "score": 0, "reason": "No resistance history"}
    resistance = float(prior.High.max())
    conditions = {
        "ema_trend": bool(c.Close > c.EMA20 > c.EMA50),
        "momentum": bool(c.Close > p.Close),
        "macd": bool(c.MACD > c.MACD_SIGNAL and c.MACD > p.MACD),
        "rsi": bool(RSI_MIN <= c.RSI <= RSI_MAX),
        "volume": bool(c.VOLUME_RATIO >= MIN_VOLUME_RATIO),
    }
    score = sum(conditions.values())
    breakout = bool(c.Close > resistance)
    macd_cross = bool(c.MACD > c.MACD_SIGNAL and p.MACD <= p.MACD_SIGNAL)
    good = bool(breakout and score >= 4)
    return {"valid": True, "bullish": good, "score": int(score), "conditions": conditions,
            "breakout": breakout, "resistance": resistance, "macd_cross": macd_cross,
            "price": float(c.Close), "rsi": float(c.RSI), "volume_ratio": float(c.VOLUME_RATIO),
            "data_time": c.name.isoformat(),
            "reason": "15M breakout confirmed" if good else "15M breakout/setup not confirmed"}

def analyze_entry(five_min: pd.DataFrame, resistance: float) -> Dict[str, Any]:
    d = calculate_indicators(five_min)
    if d.empty or pd.isna(d.iloc[-1]["ATR"]):
        return {"valid": False, "confirmed": False, "reason": "Insufficient 5M history"}
    c, p = d.iloc[-1], d.iloc[-2]
    checks = {"above_ema9": bool(c.Close > c.EMA9),
              "higher_close": bool(c.Close > p.Close),
              "holds_breakout": bool(c.Close >= resistance * 0.999)}
    return {"valid": True, "confirmed": sum(checks.values()) >= 2, "conditions": checks,
            "price": float(c.Close), "atr": float(c.ATR), "data_time": c.name.isoformat()}

def build_signal(symbol: str, sector: str, hourly: pd.DataFrame,
                 fifteen_min: pd.DataFrame, five_min: pd.DataFrame) -> Dict[str, Any]:
    trend, setup = analyze_trend(hourly), analyze_setup(fifteen_min)
    entry = analyze_entry(five_min, setup["resistance"]) if setup["valid"] else {"valid": False, "confirmed": False}
    status, note = "WAIT", "Waiting for a valid setup"
    price = float(five_min.Close.iloc[-1]) if isinstance(five_min, pd.DataFrame) and not five_min.empty else np.nan
    ep = sl = target = risk_pct = rr = np.nan
    if not trend["valid"] or not setup["valid"] or not entry["valid"]:
        note = "Required timeframe data/indicators unavailable"
    elif not trend["bullish"]:
        status, note = "AVOID", trend["reason"]
    elif not setup["bullish"]:
        status, note = "WAIT", setup["reason"]
    elif not entry["confirmed"]:
        status, note = "TRIGGER", "15M breakout found; waiting for 5M confirmation"
    else:
        ep, atr = entry["price"], entry["atr"]
        sl = min(ep - 1.5*atr, setup["resistance"] - 0.1*atr)
        risk = ep - sl
        risk_pct = risk/ep*100 if ep > 0 else np.nan
        extension = (ep-setup["resistance"])/setup["resistance"]*100
        if risk <= 0 or risk_pct > MAX_ENTRY_RISK_PCT:
            status, note = "LATE", "Risk exceeds the configured entry limit"
        elif extension > MAX_ENTRY_EXTENSION_PCT:
            status, note = "LATE", "Price is extended above breakout"
        else:
            target = ep + MIN_RISK_REWARD*risk
            rr = (target-ep)/risk
            status, note = "BUY", "1H trend + 15M breakout + 5M confirmation"
    def val(x, digits=2):
        return round(float(x), digits) if np.isfinite(x) else None
    return {"Stock": symbol, "Sector": sector, "Status": status, "Score": int(setup.get("score",0)),
            "LTP": val(price), "Entry": val(ep), "Stop Loss": val(sl), "Target": val(target),
            "Risk %": val(risk_pct), "Risk:Reward": val(rr),
            "Volume x": val(setup.get("volume_ratio",np.nan)),
            "RSI 15M": val(setup.get("rsi",np.nan),1),
            "Breakout Time": setup.get("data_time"), "Note": note, "_score": int(setup.get("score",0))}

def engine_status() -> Dict[str, str]:
    return {"name": ENGINE_NAME, "version": ENGINE_VERSION, "trend_timeframe": "1h",
            "setup_timeframe": "15m", "entry_timeframe": "5m", "status": "CORE READY"}


def run_scan(active_sectors, force=False):
    """Backward-compatible app.py entry point; data connector is loaded lazily."""
    from intraday_data import run_scan as _run_scan
    return _run_scan(active_sectors, force=force)
    """Intraday scanner data connector. Public app API: run_scan(sectors, force=False)."""
from __future__ import annotations
from typing import List, Tuple
import intraday_engine as engine
from market_data import get_market_data

def run_scan(active_sectors: List[str], force: bool = False) -> Tuple[list, list]:
    rows, skipped, universe, seen = [], [], [], set()
    for sector in active_sectors or []:
        if sector not in engine.SECTORS:
            skipped.append((str(sector), "Unknown sector"))
            continue
        for symbol in engine.SECTORS[sector]:
            if symbol not in seen:
                seen.add(symbol)
                universe.append((sector, symbol))
    for sector, symbol in universe:
        frames, errors = {}, []
        for tf in ("1h", "15m", "5m"):
            result = get_market_data(symbol, tf, force_refresh=force)
            if not result.success or result.data is None or result.data.empty:
                errors.append(f"{tf}: {result.message}")
            else:
                frames[tf] = result.data
        if errors:
            skipped.append((symbol, " | ".join(errors)))
            continue
        try:
            row = engine.build_signal(symbol, sector, frames["1h"], frames["15m"], frames["5m"])
            # Keep timestamp/freshness provenance visible in the note, not hidden.
            rows.append(row)
        except Exception as exc:
            skipped.append((symbol, f"Analysis error: {type(exc).__name__}: {exc}"))
    order = {"BUY":0, "TRIGGER":1, "WAIT":2, "LATE":3, "AVOID":4}
    rows.sort(key=lambda r: (order.get(r["Status"],9), -r.get("_score",0)))
    # Limit the number of BUY labels, never fabricate or promote signals.
    count = 0
    for row in rows:
        if row["Status"] == "BUY":
            count += 1
            if count > engine.MAX_SIGNALS:
                row["Status"] = "TRIGGER"
                row["Note"] = "BUY shortlist cap reached; monitor only"
    return rows, skipped
    
