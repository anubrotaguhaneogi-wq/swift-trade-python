
"""
SWIFT TRADE | PROFESSIONAL DATABASE MANAGER
Version: 1.0.0

Storage:
- SQLite
- Signal history
- Trade records
- Notification history
- Database backup
- Search and filtering
- Duplicate protection
- Transaction safety
"""

from __future__ import annotations

import sqlite3
import json
import shutil

from pathlib import Path
from datetime import datetime, timezone
from threading import RLock
from typing import Dict, List, Optional, Any


# ============================================================
# 01. CONFIGURATION
# ============================================================

ENGINE_NAME = "SWIFT TRADE DATABASE MANAGER"
ENGINE_VERSION = "1.0.0"

DATABASE_DIR = Path("data")
DATABASE_FILE = DATABASE_DIR / "swift_trade.db"
BACKUP_DIR = DATABASE_DIR / "backups"

TIMEOUT_SECONDS = 30


# ============================================================
# 02. DATABASE MANAGER
# ============================================================

class DatabaseManager:

    def __init__(
        self,
        database_path: Optional[str] = None,
    ):

        self.database_path = Path(
            database_path or DATABASE_FILE
        )

        self.database_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.lock = RLock()

        self.initialize_database()

    # --------------------------------------------------------
    # CONNECTION
    # --------------------------------------------------------

    def connect(self):

        connection = sqlite3.connect(
            str(self.database_path),
            timeout=TIMEOUT_SECONDS,
        )

        connection.row_factory = sqlite3.Row

        connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        return connection

    # --------------------------------------------------------
    # INITIALIZE DATABASE
    # --------------------------------------------------------

    def initialize_database(self):

        with self.lock:

            with self.connect() as connection:

                connection.execute(
                    "PRAGMA journal_mode = WAL"
                )

                connection.executescript("""

                    CREATE TABLE IF NOT EXISTS signals (

                        id INTEGER PRIMARY KEY AUTOINCREMENT,

                        signal_id TEXT NOT NULL UNIQUE,

                        symbol TEXT NOT NULL,

                        market TEXT NOT NULL,

                        direction TEXT NOT NULL,

                        timeframe TEXT,

                        entry REAL,

                        stop_loss REAL,

                        target_1 REAL,

                        target_2 REAL,

                        status TEXT NOT NULL,

                        signal_data TEXT,

                        created_at TEXT NOT NULL

                    );


                    CREATE TABLE IF NOT EXISTS trades (

                        id INTEGER PRIMARY KEY AUTOINCREMENT,

                        trade_id TEXT NOT NULL UNIQUE,

                        signal_id TEXT,

                        symbol TEXT NOT NULL,

                        market TEXT NOT NULL,

                        direction TEXT NOT NULL,

                        entry_price REAL,

                        exit_price REAL,

                        quantity INTEGER,

                        stop_loss REAL,

                        target REAL,

                        pnl REAL DEFAULT 0,

                        status TEXT NOT NULL,

                        trade_data TEXT,

                        opened_at TEXT,

                        closed_at TEXT,

                        FOREIGN KEY(signal_id)
                            REFERENCES signals(signal_id)

                    );


                    CREATE TABLE IF NOT EXISTS notifications (

                        id INTEGER PRIMARY KEY AUTOINCREMENT,

                        alert_id TEXT NOT NULL,

                        channel TEXT NOT NULL,

                        title TEXT,

                        message TEXT,

                        success INTEGER NOT NULL,

                        response TEXT,

                        created_at TEXT NOT NULL,

                        UNIQUE(alert_id, channel)

                    );


                    CREATE INDEX IF NOT EXISTS
                    idx_signals_symbol
                    ON signals(symbol);


                    CREATE INDEX IF NOT EXISTS
                    idx_signals_created
                    ON signals(created_at);


                    CREATE INDEX IF NOT EXISTS
                    idx_trades_symbol
                    ON trades(symbol);


                    CREATE INDEX IF NOT EXISTS
                    idx_notifications_created
                    ON notifications(created_at);

                """)

    # ========================================================
    # 03. SERIALIZATION
    # ========================================================

    @staticmethod
    def serialize(data: Any) -> str:

        return json.dumps(
            data,
            default=str,
            ensure_ascii=False,
        )

    @staticmethod
    def timestamp() -> str:

        return datetime.now(
            timezone.utc
        ).isoformat()

    # ========================================================
    # 04. SAVE SIGNAL
    # ========================================================

    def save_signal(
        self,
        signal: Dict[str, Any],
    ) -> Dict[str, Any]:

        required = [
            "signal_id",
            "symbol",
            "market",
            "direction",
            "status",
        ]

        if not all(key in signal for key in required):

            return {
                "success": False,
                "message": "Missing signal fields",
            }

        try:

            with self.lock:

                with self.connect() as connection:

                    connection.execute("""

                        INSERT INTO signals (
                            signal_id,
                            symbol,
                            market,
                            direction,
                            timeframe,
                            entry,
                            stop_loss,
                            target_1,
                            target_2,
                            status,
                            signal_data,
                            created_at
                        )

                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

                    """, (

                        str(signal["signal_id"]),
                        str(signal["symbol"]).upper(),
                        str(signal["market"]).upper(),
                        str(signal["direction"]).upper(),
                        signal.get("timeframe"),
                        signal.get("entry"),
                        signal.get("stop_loss"),
                        signal.get("target_1"),
                        signal.get("target_2"),
                        str(signal["status"]),
                        self.serialize(signal),
                        self.timestamp(),

                    ))

            return {
                "success": True,
                "message": "Signal saved",
            }

        except sqlite3.IntegrityError:

            return {
                "success": False,
                "duplicate": True,
                "message": "Signal already exists",
            }

        except Exception as exc:

            return {
                "success": False,
                "message": str(exc),
            }

    # ========================================================
    # 05. UPDATE SIGNAL STATUS
    # ========================================================

    def update_signal_status(
        self,
        signal_id: str,
        status: str,
    ) -> Dict[str, Any]:

        try:

            with self.lock:

                with self.connect() as connection:

                    cursor = connection.execute("""

                        UPDATE signals

                        SET status = ?

                        WHERE signal_id = ?

                    """, (
                        status.upper(),
                        signal_id,
                    ))

                    if cursor.rowcount == 0:

                        return {
                            "success": False,
                            "message": "Signal not found",
                        }

            return {
                "success": True,
                "message": "Signal status updated",
            }

        except Exception as exc:

            return {
                "success": False,
                "message": str(exc),
            }

    # ========================================================
    # 06. SAVE TRADE
    # ========================================================

    def save_trade(
        self,
        trade: Dict[str, Any],
    ) -> Dict[str, Any]:

        required = [
            "trade_id",
            "symbol",
            "market",
            "direction",
            "status",
        ]

        if not all(key in trade for key in required):

            return {
                "success": False,
                "message": "Missing trade fields",
            }

        try:

            with self.lock:

                with self.connect() as connection:

                    connection.execute("""

                        INSERT INTO trades (

                            trade_id,
                            signal_id,
                            symbol,
                            market,
                            direction,
                            entry_price,
                            exit_price,
                            quantity,
                            stop_loss,
                            target,
                            pnl,
                            status,
                            trade_data,
                            opened_at,
                            closed_at

                        )

                        VALUES (
                            ?, ?, ?, ?, ?, ?, ?, ?,
                            ?, ?, ?, ?, ?, ?, ?
                        )

                    """, (

                        str(trade["trade_id"]),
                        trade.get("signal_id"),
                        str(trade["symbol"]).upper(),
                        str(trade["market"]).upper(),
                        str(trade["direction"]).upper(),
                        trade.get("entry_price"),
                        trade.get("exit_price"),
                        trade.get("quantity"),
                        trade.get("stop_loss"),
                        trade.get("target"),
                        trade.get("pnl", 0),
                        str(trade["status"]),
                        self.serialize(trade),
                        trade.get("opened_at"),
                        trade.get("closed_at"),

                    ))

            return {
                "success": True,
                "message": "Trade saved",
            }

        except sqlite3.IntegrityError:

            return {
                "success": False,
                "duplicate": True,
                "message": "Trade already exists or linked signal missing",
            }

        except Exception as exc:

            return {
                "success": False,
                "message": str(exc),
            }

    # ========================================================
    # 07. SAVE NOTIFICATION
    # ========================================================

    def save_notification(
        self,
        notification: Dict[str, Any],
    ) -> Dict[str, Any]:

        required = [
            "alert_id",
            "channel",
            "success",
        ]

        if not all(key in notification for key in required):

            return {
                "success": False,
                "message": "Missing notification fields",
            }

        try:

            with self.lock:

                with self.connect() as connection:

                    connection.execute("""

                        INSERT INTO notifications (

                            alert_id,
                            channel,
                            title,
                            message,
                            success,
                            response,
                            created_at

                        )

                        VALUES (?, ?, ?, ?, ?, ?, ?)

                        ON CONFLICT(alert_id, channel)
                        DO UPDATE SET
                            success = excluded.success,
                            response = excluded.response,
                            created_at = excluded.created_at

                    """, (

                        str(notification["alert_id"]),
                        str(notification["channel"]),
                        notification.get("title"),
                        notification.get("message"),
                        int(bool(notification["success"])),
                        self.serialize(
                            notification.get("response")
                        ),
                        self.timestamp(),

                    ))

            return {
                "success": True,
                "message": "Notification saved",
            }

        except Exception as exc:

            return {
                "success": False,
                "message": str(exc),
            }

    # ========================================================
    # 08. GENERIC READ HELPER
    # ========================================================

    def _fetch(
        self,
        query: str,
        parameters: tuple = (),
    ) -> List[Dict]:

        with self.lock:

            with self.connect() as connection:

                rows = connection.execute(
                    query,
                    parameters,
                ).fetchall()

                return [
                    dict(row)
                    for row in rows
                ]

    # ========================================================
    # 09. GET SIGNAL HISTORY
    # ========================================================

    def get_signals(
        self,
        symbol: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict]:

        limit = max(1, min(int(limit), 5000))

        if symbol:

            return self._fetch("""

                SELECT *
                FROM signals
                WHERE symbol = ?
                ORDER BY id DESC
                LIMIT ?

            """, (
                symbol.upper(),
                limit,
            ))

        return self._fetch("""

            SELECT *
            FROM signals
            ORDER BY id DESC
            LIMIT ?

        """, (limit,))

    # ========================================================
    # 10. GET TRADE HISTORY
    # ========================================================

    def get_trades(
        self,
        symbol: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict]:

        limit = max(1, min(int(limit), 5000))

        if symbol:

            return self._fetch("""

                SELECT *
                FROM trades
                WHERE symbol = ?
                ORDER BY id DESC
                LIMIT ?

            """, (
                symbol.upper(),
                limit,
            ))

        return self._fetch("""

            SELECT *
            FROM trades
            ORDER BY id DESC
            LIMIT ?

        """, (limit,))

    # ========================================================
    # 11. GET NOTIFICATION HISTORY
    # ========================================================

    def get_notifications(
        self,
        limit: int = 100,
    ) -> List[Dict]:

        limit = max(1, min(int(limit), 5000))

        return self._fetch("""

            SELECT *
            FROM notifications
            ORDER BY id DESC
            LIMIT ?

        """, (limit,))

    # ========================================================
    # 12. DATABASE BACKUP
    # ========================================================

    def backup_database(
        self,
        backup_path: Optional[str] = None,
    ) -> Dict[str, Any]:

        try:

            BACKUP_DIR.mkdir(
                parents=True,
                exist_ok=True,
            )

            if backup_path:

                destination = Path(backup_path)

            else:

                filename = (
                    "swift_trade_"
                    + datetime.now().strftime(
                        "%Y%m%d_%H%M%S"
                    )
                    + ".db"
                )

                destination = BACKUP_DIR / filename

            destination.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            with self.lock:

                source = self.connect()

                try:

                    target = sqlite3.connect(
                        str(destination)
                    )

                    try:
                        source.backup(target)
                    finally:
                        target.close()

                finally:
                    source.close()

            return {
                "success": True,
                "backup_file": str(destination),
            }

        except Exception as exc:

            return {
                "success": False,
                "message": str(exc),
            }

    # ========================================================
    # 13. DATABASE STATISTICS
    # ========================================================

    def statistics(self) -> Dict[str, Any]:

        try:

            with self.lock:

                with self.connect() as connection:

                    signals = connection.execute(
                        "SELECT COUNT(*) FROM signals"
                    ).fetchone()[0]

                    trades = connection.execute(
                        "SELECT COUNT(*) FROM trades"
                    ).fetchone()[0]

                    notifications = connection.execute(
                        "SELECT COUNT(*) FROM notifications"
                    ).fetchone()[0]

            return {
                "engine": ENGINE_NAME,
                "version": ENGINE_VERSION,
                "signals": signals,
                "trades": trades,
                "notifications": notifications,
                "database": str(self.database_path),
                "status": "READY",
            }

        except Exception as exc:

            return {
                "status": "ERROR",
                "message": str(exc),
            }


# ============================================================
# 14. DEFAULT DATABASE INSTANCE
# ============================================================

database_manager = DatabaseManager()


# ============================================================
# 15. PUBLIC FUNCTIONS
# ============================================================

def save_signal(signal: Dict[str, Any]):

    return database_manager.save_signal(signal)


def save_trade(trade: Dict[str, Any]):

    return database_manager.save_trade(trade)


def save_notification(notification: Dict[str, Any]):

    return database_manager.save_notification(
        notification
    )


def get_database_statistics():

    return database_manager.statistics()


def backup_database():

    return database_manager.backup_database()
              
