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

            elif not result.is_fresh:
                errors.append(
                    f"{tf}: Stale data rejected ({result.message})"
                )

            elif not engine.validate_frame(result.data):
                errors.append(f"{tf}: Invalid OHLCV data")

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
    # FINAL TOP 3 STOCK RANKING
    # Select the best candidate for each status.

    selected_rows = []

    for status in ("BUY", "NEAR", "WAIT"):

        candidates = [
            row for row in rows
            if row.get("Status") == status
        ]

        if candidates:
            best_stock = max(
                candidates,
                key=lambda r: r.get("_score", 0)
            )

            selected_rows.append(best_stock)

    # Assign ranking positions.
    for rank, row in enumerate(selected_rows, start=1):
        row["Rank"] = rank

    rows = selected_rows

    return rows, skipped
    return rows, skipped
    
