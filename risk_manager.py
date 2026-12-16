
"""
SWIFT TRADE | PROFESSIONAL RISK MANAGER
Version: 1.0.0

Features:
- Entry and Stop Loss validation
- ATR-based stop calculation
- Risk / Reward calculation
- Position sizing
- Maximum capital risk control
- Target 1 and Target 2 calculation

This module does not place broker orders.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Dict, Optional


# ============================================================
# 01. RISK CONFIGURATION
# ============================================================

ENGINE_NAME = "SWIFT TRADE RISK MANAGER"
ENGINE_VERSION = "1.0.0"

DEFAULT_RISK_PERCENT = 0.5
MAX_RISK_PERCENT = 1.0

DEFAULT_REWARD_RATIO = 2.0
SECOND_TARGET_RATIO = 3.0

MIN_STOP_PERCENT = 0.20
MAX_STOP_PERCENT = 3.0

DEFAULT_CAPITAL = 100000.0


# ============================================================
# 02. RISK RESULT MODEL
# ============================================================

@dataclass
class RiskResult:

    valid: bool
    reason: str

    entry: Optional[float] = None
    stop_loss: Optional[float] = None

    target_1: Optional[float] = None
    target_2: Optional[float] = None

    risk_per_share: Optional[float] = None
    reward_ratio: Optional[float] = None

    quantity: int = 0
    capital_required: float = 0.0
    maximum_loss: float = 0.0

    def to_dict(self) -> Dict:
        return asdict(self)


# ============================================================
# 03. INPUT VALIDATION
# ============================================================

def validate_risk_inputs(
    entry: float,
    stop_loss: float,
    capital: float,
    risk_percent: float,
) -> tuple[bool, str]:

    values = [entry, stop_loss, capital, risk_percent]

    if any(
        not isinstance(value, (int, float))
        for value in values
    ):
        return False, "Invalid numeric input"

    if any(
        not __import__("math").isfinite(value)
        for value in values
    ):
        return False, "Non-finite input"

    if entry <= 0 or stop_loss <= 0:
        return False, "Price must be positive"

    if capital <= 0:
        return False, "Capital must be positive"

    if not 0 < risk_percent <= MAX_RISK_PERCENT:
        return False, "Risk percentage exceeds limit"

    if stop_loss >= entry:
        return False, "Stop Loss must be below Entry for BUY"

    return True, "Inputs valid"


# ============================================================
# 04. ATR STOP LOSS
# ============================================================

def calculate_atr_stop(
    entry: float,
    atr: float,
    multiplier: float = 1.5,
) -> Optional[float]:

    if entry <= 0 or atr <= 0 or multiplier <= 0:
        return None

    stop = entry - (atr * multiplier)

    stop_percent = ((entry - stop) / entry) * 100

    if not MIN_STOP_PERCENT <= stop_percent <= MAX_STOP_PERCENT:
        return None

    return round(stop, 2)


# ============================================================
# 05. COMPLETE BUY RISK PLAN
# ============================================================

def build_buy_risk_plan(
    entry: float,
    stop_loss: float,
    capital: float = DEFAULT_CAPITAL,
    risk_percent: float = DEFAULT_RISK_PERCENT,
    reward_ratio: float = DEFAULT_REWARD_RATIO,
) -> RiskResult:

    valid, message = validate_risk_inputs(
        entry,
        stop_loss,
        capital,
        risk_percent,
    )

    if not valid:
        return RiskResult(
            valid=False,
            reason=message,
        )

    if reward_ratio < 1:
        return RiskResult(
            valid=False,
            reason="Reward ratio must be at least 1",
        )

    risk_per_share = entry - stop_loss

    stop_percent = (
        risk_per_share / entry
    ) * 100

    if not MIN_STOP_PERCENT <= stop_percent <= MAX_STOP_PERCENT:
        return RiskResult(
            valid=False,
            reason="Stop distance outside allowed range",
        )

    allowed_loss = capital * risk_percent / 100

    quantity_by_risk = int(
        allowed_loss // risk_per_share
    )

    quantity_by_capital = int(
        capital // entry
    )

    quantity = min(
        quantity_by_risk,
        quantity_by_capital,
    )

    if quantity < 1:
        return RiskResult(
            valid=False,
            reason="Capital insufficient for minimum quantity",
        )

    target_1 = entry + (
        risk_per_share * reward_ratio
    )

    target_2 = entry + (
        risk_per_share * SECOND_TARGET_RATIO
    )

    maximum_loss = quantity * risk_per_share

    return RiskResult(
        valid=True,
        reason="Risk plan calculated",
        entry=round(entry, 2),
        stop_loss=round(stop_loss, 2),
        target_1=round(target_1, 2),
        target_2=round(target_2, 2),
        risk_per_share=round(risk_per_share, 2),
        reward_ratio=reward_ratio,
        quantity=quantity,
        capital_required=round(quantity * entry, 2),
        maximum_loss=round(maximum_loss, 2),
    )


# ============================================================
# 06. ENGINE STATUS
# ============================================================

def risk_engine_status() -> Dict[str, str]:

    return {
        "name": ENGINE_NAME,
        "version": ENGINE_VERSION,
        "status": "READY",
        "default_risk": f"{DEFAULT_RISK_PERCENT}%",
        "maximum_risk": f"{MAX_RISK_PERCENT}%",
}
