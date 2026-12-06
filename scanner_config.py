
# ============================================================
# Swift Trade - Central Scanner Configuration
# File: scanner_config.py
# ============================================================

from dataclasses import dataclass
from datetime import time
from typing import Tuple


# ------------------------------------------------------------
# APPLICATION SETTINGS
# ------------------------------------------------------------

APP_NAME = "Swift Trade"
APP_VERSION = "1.0.0"

TIMEZONE = "Asia/Kolkata"

DEFAULT_TOP_N = 6

PRICE_TICK_SIZE = 0.05


# ------------------------------------------------------------
# MARKET SESSION SETTINGS
# ------------------------------------------------------------

NSE_MARKET_OPEN = time(9, 15)
NSE_MARKET_CLOSE = time(15, 30)

NSE_ENTRY_START = time(9, 30)
NSE_ENTRY_CUTOFF = time(14, 30)


# ------------------------------------------------------------
# SHARED TECHNICAL INDICATORS
# ------------------------------------------------------------

EMA_FAST = 9
EMA_MID = 20
EMA_SLOW = 50

RSI_PERIOD = 14
ATR_PERIOD = 14

VOLUME_LOOKBACK = 10
RESISTANCE_LOOKBACK = 20


# ------------------------------------------------------------
# RISK MANAGEMENT
# ------------------------------------------------------------

MAX_ENTRY_RISK_PCT = 2.5

ATR_STOP_MULTIPLIER = 1.5

DEFAULT_REWARD_RISK = 2.0

MAX_EXTENSION_PCT = 2.0


# ------------------------------------------------------------
# DELIVERY SWING SCANNER
# ------------------------------------------------------------

@dataclass(frozen=True)
class DeliveryConfig:

    name: str = "Delivery Swing Scanner"

    top_n: int = 6

    min_hold_days: int = 15
    max_hold_days: int = 30

    min_rsi: float = 50.0
    max_rsi: float = 68.0

    min_volume_ratio: float = 1.20

    breakout_lookback: int = 20

    atr_period: int = 14

    min_candles: int = 250


# ------------------------------------------------------------
# INTRADAY SCANNER
# ------------------------------------------------------------

@dataclass(frozen=True)
class IntradayConfig:

    name: str = "Intraday Scanner"

    top_n: int = 6

    min_rsi: float = 50.0
    max_rsi: float = 70.0

    min_volume_ratio: float = 1.30

    ema_fast: int = 9
    ema_mid: int = 20

    max_entry_risk_pct: float = 1.5

    reward_risk: float = 2.0


# ------------------------------------------------------------
# COMMODITY SCANNER
# ------------------------------------------------------------

@dataclass(frozen=True)
class CommodityConfig:

    name: str = "Commodity Scanner"

    top_n: int = 6

    min_rsi: float = 50.0
    max_rsi: float = 70.0

    min_volume_ratio: float = 1.20

    ema_fast: int = 9
    ema_mid: int = 20
    ema_slow: int = 50

    atr_period: int = 14

    max_entry_risk_pct: float = 2.0

    reward_risk: float = 2.0


# ------------------------------------------------------------
# CONFIGURATION INSTANCES
# ------------------------------------------------------------

DELIVERY_CONFIG = DeliveryConfig()

INTRADAY_CONFIG = IntradayConfig()

COMMODITY_CONFIG = CommodityConfig()


# ------------------------------------------------------------
# DATA VALIDATION SETTINGS
# ------------------------------------------------------------

MAX_LIVE_AGE_MINUTES = 7

MAX_SIGNAL_AGE_MINUTES = 22

MAX_PRICE_DEVIATION_PCT = 5.0

MIN_DATA_RETRY_COUNT = 2


# ------------------------------------------------------------
# STATUS DEFINITIONS
# ------------------------------------------------------------

STATUS_ORDER = {
    "BUY": 0,
    "TRIGGER": 1,
    "NEAR": 2,
    "CAUTION": 3,
    "LATE": 4,
    "WAIT": 5,
    "AVOID": 6,
}


# ------------------------------------------------------------
# DATA SOURCE SETTINGS
# ------------------------------------------------------------

DEFAULT_DATA_SOURCE = "Yahoo Finance"

YAHOO_PERIODS = {
    "1m": "2d",
    "5m": "5d",
    "15m": "1mo",
    "1h": "3mo",
    "1d": "6mo",
}


# ------------------------------------------------------------
# END OF CONFIGURATION
# ------------------------------------------------------------
