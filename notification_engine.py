
"""
SWIFT TRADE | PROFESSIONAL NOTIFICATION ENGINE
Version: 1.0.0

Channels:
- Console
- Telegram
- Webhook
- Email SMTP
- SMS adapter interface

Features:
- BUY / SELL alerts
- Duplicate alert prevention
- Notification cooldown
- Multi-channel delivery
- Notification history
- Failure tracking

Security:
- Credentials loaded from environment variables
- Never store API secrets in source code
"""

from __future__ import annotations

import os
import json
import time
import hashlib
import logging
import smtplib

from abc import ABC, abstractmethod
from email.message import EmailMessage
from threading import RLock
from typing import Dict, List, Optional, Any
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


# ============================================================
# 01. CONFIGURATION
# ============================================================

ENGINE_NAME = "SWIFT TRADE NOTIFICATION ENGINE"
ENGINE_VERSION = "1.0.0"

DEFAULT_COOLDOWN_SECONDS = 300
MAX_HISTORY = 2000
REQUEST_TIMEOUT = 10

logger = logging.getLogger(
    "swift_trade.notifications"
)

logging.basicConfig(level=logging.INFO)


# ============================================================
# 02. ENVIRONMENT SETTINGS
# ============================================================

def env_value(
    name: str,
    default: Optional[str] = None,
) -> Optional[str]:

    value = os.getenv(name)

    if value is None or not value.strip():
        return default

    return value.strip()


# ============================================================
# 03. NOTIFICATION RESULT
# ============================================================

class NotificationResult:

    def __init__(
        self,
        success: bool,
        channel: str,
        message: str,
        external_id: Optional[str] = None,
    ):

        self.success = success
        self.channel = channel
        self.message = message
        self.external_id = external_id

    def to_dict(self) -> Dict[str, Any]:

        return {
            "success": self.success,
            "channel": self.channel,
            "message": self.message,
            "external_id": self.external_id,
        }


# ============================================================
# 04. BASE PROVIDER INTERFACE
# ============================================================

class NotificationProvider(ABC):

    @abstractmethod
    def send(
        self,
        title: str,
        message: str,
    ) -> NotificationResult:

        raise NotImplementedError


# ============================================================
# 05. CONSOLE PROVIDER
# ============================================================

class ConsoleProvider(NotificationProvider):

    def send(
        self,
        title: str,
        message: str,
    ) -> NotificationResult:

        print("\n" + "=" * 50)
        print(title)
        print("-" * 50)
        print(message)
        print("=" * 50 + "\n")

        return NotificationResult(
            True,
            "console",
            "Notification displayed",
        )


# ============================================================
# 06. TELEGRAM PROVIDER
# ============================================================

class TelegramProvider(NotificationProvider):

    def __init__(self):

        self.token = env_value(
            "SWIFT_TELEGRAM_BOT_TOKEN"
        )

        self.chat_id = env_value(
            "SWIFT_TELEGRAM_CHAT_ID"
        )

    def send(
        self,
        title: str,
        message: str,
    ) -> NotificationResult:

        if not self.token or not self.chat_id:

            return NotificationResult(
                False,
                "telegram",
                "Telegram credentials not configured",
            )

        import urllib.parse

        url = (
            f"https://api.telegram.org/"
            f"bot{self.token}/sendMessage"
        )

        payload = urllib.parse.urlencode({
            "chat_id": self.chat_id,
            "text": f"{title}\n\n{message}",
        }).encode()

        request = Request(
            url,
            data=payload,
            headers={
                "Content-Type":
                "application/x-www-form-urlencoded"
            },
            method="POST",
        )

        try:

            with urlopen(
                request,
                timeout=REQUEST_TIMEOUT,
            ) as response:

                data = json.loads(
                    response.read().decode()
                )

            if data.get("ok"):

                return NotificationResult(
                    True,
                    "telegram",
                    "Telegram message sent",
                )

            return NotificationResult(
                False,
                "telegram",
                "Telegram API rejected message",
            )

        except Exception as exc:

            logger.exception(
                "Telegram notification failed"
            )

            return NotificationResult(
                False,
                "telegram",
                str(exc),
            )


# ============================================================
# 07. WEBHOOK PROVIDER
# ============================================================

class WebhookProvider(NotificationProvider):

    def __init__(self):

        self.url = env_value(
            "SWIFT_NOTIFICATION_WEBHOOK"
        )

        self.secret = env_value(
            "SWIFT_WEBHOOK_SECRET"
        )

    def send(
        self,
        title: str,
        message: str,
    ) -> NotificationResult:

        if not self.url:

            return NotificationResult(
                False,
                "webhook",
                "Webhook URL not configured",
            )

        payload = json.dumps({
            "title": title,
            "message": message,
            "source": ENGINE_NAME,
        }).encode()

        headers = {
            "Content-Type": "application/json",
        }

        if self.secret:
            headers["X-Swift-Secret"] = self.secret

        request = Request(
            self.url,
            data=payload,
            headers=headers,
            method="POST",
        )

        try:

            with urlopen(
                request,
                timeout=REQUEST_TIMEOUT,
            ) as response:

                if not 200 <= response.status < 300:
                    raise RuntimeError(
                        "Webhook returned non-success status"
                    )

            return NotificationResult(
                True,
                "webhook",
                "Webhook delivered",
            )

        except Exception as exc:

            logger.exception(
                "Webhook delivery failed"
            )

            return NotificationResult(
                False,
                "webhook",
                str(exc),
            )


# ============================================================
# 08. EMAIL PROVIDER
# ============================================================

class EmailProvider(NotificationProvider):

    def __init__(self):

        self.host = env_value("SWIFT_SMTP_HOST")
        self.port = int(
            env_value("SWIFT_SMTP_PORT", "587")
        )

        self.username = env_value(
            "SWIFT_SMTP_USERNAME"
        )

        self.password = env_value(
            "SWIFT_SMTP_PASSWORD"
        )

        self.sender = env_value(
            "SWIFT_EMAIL_SENDER"
        )

        self.recipient = env_value(
            "SWIFT_EMAIL_RECIPIENT"
        )

    def send(
        self,
        title: str,
        message: str,
    ) -> NotificationResult:

        required = [
            self.host,
            self.username,
            self.password,
            self.sender,
            self.recipient,
        ]

        if not all(required):

            return NotificationResult(
                False,
                "email",
                "Email credentials not configured",
            )

        email = EmailMessage()

        email["Subject"] = title
        email["From"] = self.sender
        email["To"] = self.recipient

        email.set_content(message)

        try:

            with smtplib.SMTP(
                self.host,
                self.port,
                timeout=REQUEST_TIMEOUT,
            ) as server:

                server.starttls()

                server.login(
                    self.username,
                    self.password,
                )

                server.send_message(email)

            return NotificationResult(
                True,
                "email",
                "Email sent",
            )

        except Exception as exc:

            logger.exception(
                "Email delivery failed"
            )

            return NotificationResult(
                False,
                "email",
                str(exc),
            )


# ============================================================
# 09. SMS PROVIDER INTERFACE
# ============================================================

class SMSProvider(NotificationProvider):

    def __init__(
        self,
        adapter: Any = None,
    ):

        self.adapter = adapter

    def send(
        self,
        title: str,
        message: str,
    ) -> NotificationResult:

        if self.adapter is None:

            return NotificationResult(
                False,
                "sms",
                "SMS provider adapter not configured",
            )

        if not hasattr(self.adapter, "send_sms"):

            return NotificationResult(
                False,
                "sms",
                "Adapter must implement send_sms",
            )

        try:

            response = self.adapter.send_sms(
                message=f"{title}\n{message}"
            )

            return NotificationResult(
                True,
                "sms",
                "SMS provider accepted request",
                str(response),
            )

        except Exception as exc:

            logger.exception(
                "SMS delivery failed"
            )

            return NotificationResult(
                False,
                "sms",
                str(exc),
            )


# ============================================================
# 10. SIGNAL MESSAGE FORMATTER
# ============================================================

def format_signal_message(
    signal: Dict[str, Any],
) -> tuple[str, str]:

    symbol = str(
        signal.get("symbol", "UNKNOWN")
    )

    direction = str(
        signal.get("direction", "UNKNOWN")
    ).upper()

    market = str(
        signal.get("market", "NSE")
    )

    title = (
        f"SWIFT TRADE | {direction} | {symbol}"
    )

    fields = [
        f"Market: {market}",
        f"Symbol: {symbol}",
        f"Direction: {direction}",
        f"Entry: {signal.get('entry', 'N/A')}",
        f"Stop Loss: {signal.get('stop_loss', 'N/A')}",
        f"Target 1: {signal.get('target_1', 'N/A')}",
        f"Target 2: {signal.get('target_2', 'N/A')}",
        f"Timeframe: {signal.get('timeframe', 'N/A')}",
        f"Strength: {signal.get('strength', 'N/A')}",
        f"Reason: {signal.get('reason', 'N/A')}",
    ]

    return title, "\n".join(fields)


# ============================================================
# 11. NOTIFICATION MANAGER
# ============================================================

class NotificationManager:

    def __init__(
        self,
        cooldown_seconds: int = DEFAULT_COOLDOWN_SECONDS,
    ):

        self.cooldown_seconds = cooldown_seconds

        self.providers: Dict[
            str, NotificationProvider
        ] = {}

        self.last_sent: Dict[str, float] = {}

        self.history: List[Dict] = []

        self.lock = RLock()

    # --------------------------------------------------------
    # REGISTER PROVIDER
    # --------------------------------------------------------

    def register_provider(
        self,
        name: str,
        provider: NotificationProvider,
    ):

        if not isinstance(
            provider,
            NotificationProvider,
        ):
            raise TypeError(
                "Provider must implement NotificationProvider"
            )

        with self.lock:
            self.providers[name.lower()] = provider

    # --------------------------------------------------------
    # DUPLICATE PROTECTION
    # --------------------------------------------------------

    @staticmethod
    def make_alert_key(
        signal: Dict[str, Any],
    ) -> str:

        identity = "|".join([
            str(signal.get("market", "NSE")),
            str(signal.get("symbol", "")),
            str(signal.get("direction", "")),
            str(signal.get("timeframe", "")),
            str(signal.get("setup_id", "")),
        ])

        return hashlib.sha256(
            identity.encode()
        ).hexdigest()

    # --------------------------------------------------------
    # SEND NOTIFICATION
    # --------------------------------------------------------

    def send(
        self,
        title: str,
        message: str,
        channels: Optional[List[str]] = None,
        alert_key: Optional[str] = None,
        force: bool = False,
    ) -> Dict[str, Any]:

        channels = channels or ["console"]

        now = time.time()

        with self.lock:

            if alert_key:

                last = self.last_sent.get(
                    alert_key
                )

                if (
                    last is not None
                    and now - last < self.cooldown_seconds
                    and not force
                ):

                    return {
                        "success": False,
                        "duplicate": True,
                        "message": "Notification cooldown active",
                    }

                self.last_sent[alert_key] = now

        results = []

        for channel in channels:

            provider = self.providers.get(
                channel.lower()
            )

            if provider is None:

                result = NotificationResult(
                    False,
                    channel,
                    "Provider not registered",
                )

            else:

                try:

                    result = provider.send(
                        title,
                        message,
                    )

                except Exception as exc:

                    logger.exception(
                        "Provider execution failed"
                    )

                    result = NotificationResult(
                        False,
                        channel,
                        str(exc),
                    )

            results.append(result.to_dict())

            with self.lock:

                self.history.append({
                    "timestamp": time.time(),
                    "title": title,
                    "channel": channel,
                    **result.to_dict(),
                })

                self.history = self.history[
                    -MAX_HISTORY:
                ]

        return {
            "success": any(
                item["success"]
                for item in results
            ),
            "results": results,
        }

    # --------------------------------------------------------
    # SEND TRADING SIGNAL
    # --------------------------------------------------------

    def send_signal(
        self,
        signal: Dict[str, Any],
        channels: Optional[List[str]] = None,
    ) -> Dict[str, Any]:

        if not isinstance(signal, dict):
            return {
                "success": False,
                "message": "Invalid signal",
            }

        direction = str(
            signal.get("direction", "")
        ).upper()

        if direction not in {"BUY", "SELL"}:
            return {
                "success": False,
                "message": "Invalid signal direction",
            }

        required = [
            "symbol",
            "entry",
            "stop_loss",
            "target_1",
            "target_2",
            "setup_id",
        ]

        if not all(
            field in signal
            for field in required
        ):

            return {
                "success": False,
                "message": "Incomplete signal information",
            }

        title, message = format_signal_message(
            signal
        )

        alert_key = self.make_alert_key(
            signal
        )

        return self.send(
            title=title,
            message=message,
            channels=channels,
            alert_key=alert_key,
        )

    # --------------------------------------------------------
    # HISTORY
    # --------------------------------------------------------

    def get_history(
        self,
        limit: int = 100,
    ) -> List[Dict]:

        with self.lock:
            return self.history[-limit:]

    # --------------------------------------------------------
    # STATUS
    # --------------------------------------------------------

    def status(self) -> Dict[str, Any]:

        with self.lock:

            return {
                "engine": ENGINE_NAME,
                "version": ENGINE_VERSION,
                "registered_channels": list(
                    self.providers.keys()
                ),
                "history_count": len(self.history),
                "status": "READY",
            }


# ============================================================
# 12. DEFAULT MANAGER
# ============================================================

notification_manager = NotificationManager()

notification_manager.register_provider(
    "console",
    ConsoleProvider(),
)

notification_manager.register_provider(
    "telegram",
    TelegramProvider(),
)

notification_manager.register_provider(
    "webhook",
    WebhookProvider(),
)

notification_manager.register_provider(
    "email",
    EmailProvider(),
)

notification_manager.register_provider(
    "sms",
    SMSProvider(),
)


# ============================================================
# 13. PUBLIC FUNCTIONS
# ============================================================

def send_signal_alert(
    signal: Dict[str, Any],
    channels: Optional[List[str]] = None,
) -> Dict[str, Any]:

    return notification_manager.send_signal(
        signal,
        channels,
    )


def get_notification_history(
    limit: int = 100,
) -> List[Dict]:

    return notification_manager.get_history(
        limit
    )


def notification_engine_status() -> Dict[str, Any]:

    return notification_manager.status()
  
