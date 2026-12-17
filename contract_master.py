
"""
SWIFT TRADE | CONTRACT MASTER
Version: 1.0.0

NSE and MCX instrument metadata management.
Imports verified instrument data from broker master files.
Never invents contract specifications.
"""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd


# ============================================================
# 01. CONFIGURATION
# ============================================================

ENGINE_NAME = "SWIFT TRADE CONTRACT MASTER"
ENGINE_VERSION = "1.0.0"

SUPPORTED_EXCHANGES = {"NSE", "MCX"}

REQUIRED_FIELDS = {
    "symbol",
    "exchange",
    "instrument_type",
    "tick_size",
    "lot_size",
}

# ============================================================
# 02. CONTRACT MODEL
# ============================================================

@dataclass
class Instrument:

    symbol: str
    exchange: str
    instrument_type: str

    tick_size: float
    lot_size: int

    expiry: Optional[str] = None
    broker_symbol: Optional[str] = None
    token: Optional[str] = None

    underlying: Optional[str] = None
    source: str = "UNVERIFIED"

    def to_dict(self):
        return asdict(self)


# ============================================================
# 03. CONTRACT MASTER
# ============================================================

class ContractMaster:

    def __init__(self):

        self.instruments: Dict[str, Instrument] = {}

    @staticmethod
    def make_key(
        exchange: str,
        symbol: str,
    ) -> str:

        return (
            f"{exchange.upper().strip()}:"
            f"{symbol.upper().strip()}"
        )

    # --------------------------------------------------------
    # VALIDATE INSTRUMENT
    # --------------------------------------------------------

    def validate(
        self,
        data: dict,
    ) -> tuple[bool, str]:

        if not isinstance(data, dict):
            return False, "Invalid instrument record"

        missing = REQUIRED_FIELDS - set(data.keys())

        if missing:
            return False, (
                f"Missing fields: {sorted(missing)}"
            )

        exchange = str(
            data["exchange"]
        ).upper().strip()

        if exchange not in SUPPORTED_EXCHANGES:
            return False, "Unsupported exchange"

        symbol = str(
            data["symbol"]
        ).strip().upper()

        if not symbol:
            return False, "Empty symbol"

        try:
            tick = float(data["tick_size"])
            lot = int(data["lot_size"])
        except (ValueError, TypeError):
            return False, "Invalid tick or lot size"

        if tick <= 0 or lot <= 0:
            return False, "Tick and lot must be positive"

        expiry = data.get("expiry")

        if expiry:
            try:
                pd.Timestamp(expiry)
            except (ValueError, TypeError):
                return False, "Invalid expiry date"

        return True, "Instrument valid"

    # --------------------------------------------------------
    # REGISTER INSTRUMENT
    # --------------------------------------------------------

    # --------------------------------------------------------
    # IMPORT ANGEL ONE MASTER JSON
    # --------------------------------------------------------

    def import_angelone_json(
        self,
        file_path: str,
    ) -> dict:

        path = Path(file_path)

        if not path.is_file():
            return {
                "success": False,
                "message": "Angel One master file not found",
            }

        try:
            with path.open("r", encoding="utf-8") as file:
                records = json.load(file)

        except Exception as exc:
            return {
                "success": False,
                "message": str(exc),
            }

        if not isinstance(records, list):
            return {
                "success": False,
                "message": "Invalid Angel One master format",
            }

        imported = 0
        rejected = []

        exchange_map = {
            "nse_cm": "NSE",
            "nse": "NSE",
            "mcx_fo": "MCX",
            "mcx": "MCX",
        }

        for index, item in enumerate(records):

            if not isinstance(item, dict):
                continue

            exchange = exchange_map.get(
                str(item.get("exch_seg", "")).lower()
            )

            if exchange is None:
                continue

            expiry = item.get("expiry") or None

            if expiry:
                try:
                    expiry = pd.to_datetime(
                        expiry,
                        format="%d%b%Y",
                    ).strftime("%Y-%m-%d")
                except (ValueError, TypeError):
                    rejected.append({
                        "row": index,
                        "reason": "Invalid expiry",
                    })
                    continue

            data = {
                "symbol": item.get("symbol"),
                "exchange": exchange,
                "instrument_type": (
                    item.get("instrumenttype") or "UNKNOWN"
                ),
                "tick_size": item.get("tick_size"),
                "lot_size": item.get("lotsize"),
                "expiry": expiry,
                "broker_symbol": item.get("symbol"),
                "token": item.get("token"),
                "underlying": item.get("name"),
                "source": "ANGEL_ONE_MASTER",
            }

            if not data["token"]:
                rejected.append({
                    "row": index,
                    "reason": "Missing token",
                })
                continue

            result = self.register(data)

            if result["success"]:
                imported += 1
            else:
                rejected.append({
                    "row": index,
                    "reason": result["message"],
                })

        return {
            "success": imported > 0,
            "imported": imported,
            "rejected": len(rejected),
            "errors": rejected[:100],
            }
    
    # --------------------------------------------------------
    # DOWNLOAD ANGEL ONE MASTER
    # --------------------------------------------------------

    def download_angelone_master(
        self,
        file_path: str = "data/angelone_master.json",
    ) -> dict:

        url = (
            "https://margincalculator.angelbroking.com/"
            "OpenAPI_File/files/OpenAPIScripMaster.json"
        )

        path = Path(file_path)

        try:
            path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            request = urllib.request.Request(
                url,
                headers={"User-Agent": "Mozilla/5.0"},
            )

            with urllib.request.urlopen(
                request,
                timeout=30,
            ) as response:
                content = response.read()

            records = json.loads(content)

            if not isinstance(records, list):
                raise ValueError(
                    "Invalid master JSON format"
                )

            with path.open("wb") as file:
                file.write(content)

            return {
                "success": True,
                "message": "Angel One master downloaded",
                "count": len(records),
                "file": str(path),
            }

        except Exception as exc:
            return {
                "success": False,
                "message": str(exc),
        }
    
    # --------------------------------------------------------
    # REFRESH ANGEL ONE CONTRACT MASTER
    # --------------------------------------------------------

    def refresh_angelone_master(self) -> dict:

        download_result = self.download_angelone_master()

        if not download_result["success"]:
            return download_result

        import_result = self.import_angelone_json(
            download_result["file"]
        )

        return {
            "success": import_result["success"],
            "message": "Angel One master refresh completed",
            "downloaded_records": download_result["count"],
            "imported": import_result["imported"],
            "rejected": import_result["rejected"],
            "errors": import_result["errors"],
            }
        
    def register(
        self,
        data: dict,
    ) -> dict:

        valid, message = self.validate(data)

        if not valid:
            return {
                "success": False,
                "message": message,
            }

        record = Instrument(
            symbol=str(data["symbol"]).upper().strip(),
            exchange=str(data["exchange"]).upper().strip(),
            instrument_type=str(
                data["instrument_type"]
            ).upper().strip(),
            tick_size=float(data["tick_size"]),
            lot_size=int(data["lot_size"]),
            expiry=data.get("expiry"),
            broker_symbol=data.get("broker_symbol"),
            token=(
                str(data["token"])
                if data.get("token") is not None
                else None
            ),
            underlying=data.get("underlying"),
            source=str(data.get("source", "UNVERIFIED")),
        )

        key = self.make_key(
            record.exchange,
            record.symbol,
        )

        self.instruments[key] = record

        return {
            "success": True,
            "message": "Instrument registered",
            "instrument": record.to_dict(),
        }

    # --------------------------------------------------------
    # IMPORT CSV
    # --------------------------------------------------------

    def import_csv(
        self,
        file_path: str,
        column_mapping: Optional[dict] = None,
    ) -> dict:

        path = Path(file_path)

        if not path.is_file():
            return {
                "success": False,
                "message": "Instrument file not found",
            }

        try:
            frame = pd.read_csv(path)
        except Exception as exc:
            return {
                "success": False,
                "message": str(exc),
            }

        if column_mapping:
            frame = frame.rename(
                columns=column_mapping
            )

        imported = 0
        rejected = []

        for index, row in frame.iterrows():

            result = self.register(
                row.to_dict()
            )

            if result["success"]:
                imported += 1
            else:
                rejected.append({
                    "row": int(index),
                    "reason": result["message"],
                })

        return {
            "success": True,
            "imported": imported,
            "rejected": len(rejected),
            "errors": rejected[:100],
        }

    # --------------------------------------------------------
    # LOOKUP
    # --------------------------------------------------------

    def get(
        self,
        exchange: str,
        symbol: str,
    ) -> Optional[dict]:

        key = self.make_key(
            exchange,
            symbol,
        )

        instrument = self.instruments.get(key)

        return (
            instrument.to_dict()
            if instrument
            else None
        )

    # --------------------------------------------------------
    # EXPIRY VALIDATION
    # --------------------------------------------------------

    def is_expired(
        self,
        exchange: str,
        symbol: str,
        current_date=None,
    ) -> Optional[bool]:

        instrument = self.get(
            exchange,
            symbol,
        )

        if instrument is None:
            return None

        if not instrument.expiry:
            return None

        today = pd.Timestamp(
            current_date or pd.Timestamp.now(tz="Asia/Kolkata")
        ).date()

        expiry = pd.Timestamp(
            instrument.expiry
        ).date()

        return expiry < today

    # --------------------------------------------------------
    # FILTER BY EXCHANGE
    # --------------------------------------------------------

    def list_instruments(
        self,
        exchange: Optional[str] = None,
    ) -> List[dict]:

        records = []

        for item in self.instruments.values():

            if (
                exchange
                and item.exchange != exchange.upper()
            ):
                continue

            records.append(item.to_dict())

        return records

    # --------------------------------------------------------
    # EXPORT JSON
    # --------------------------------------------------------

    def export_json(
        self,
        file_path: str,
    ) -> dict:

        path = Path(file_path)

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        payload = [
            item.to_dict()
            for item in self.instruments.values()
        ]

        with path.open("w", encoding="utf-8") as file:
            json.dump(
                payload,
                file,
                indent=2,
                ensure_ascii=False,
            )

        return {
            "success": True,
            "count": len(payload),
            "file": str(path),
        }

    # --------------------------------------------------------
    # ENGINE STATUS
    # --------------------------------------------------------

    def status(self) -> dict:

        nse_count = sum(
            item.exchange == "NSE"
            for item in self.instruments.values()
        )

        mcx_count = sum(
            item.exchange == "MCX"
            for item in self.instruments.values()
        )

        return {
            "engine": ENGINE_NAME,
            "version": ENGINE_VERSION,
            "total_instruments": len(self.instruments),
            "nse_instruments": nse_count,
            "mcx_instruments": mcx_count,
            "status": "READY",
        }


# ============================================================
# 04. DEFAULT INSTANCE
# ============================================================

contract_master = ContractMaster()


def get_instrument(
    exchange: str,
    symbol: str,
):
    return contract_master.get(
        exchange,
        symbol,
    )


def get_contract_status():
    return contract_master.status()
          
