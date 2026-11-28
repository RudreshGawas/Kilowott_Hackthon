import hashlib
import hmac
from decimal import Decimal
from datetime import datetime

from app.config import settings


def verify_webhook(raw_body: bytes, signature: str | None) -> bool:
    if not settings.woo_webhook_secret:
        return False
    if not signature:
        return False
    expected = "sha256=" + hmac.new(
        settings.woo_webhook_secret.encode(),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def map_woo_status(status: str) -> str:
    return {
        "pending": "awaiting_payment",
        "processing": "confirmed",
        "on-hold": "on_hold",
        "completed": "delivered",
        "cancelled": "cancelled",
        "refunded": "refunded",
        "failed": "payment_failed",
    }.get(status, status)


def first_tracking(order: dict) -> str | None:
    meta = order.get("meta_data") or []
    for item in meta:
        key = str(item.get("key", "")).lower()
        if "track" in key or "shipment" in key:
            value = item.get("value")
            if value:
                return str(value)
    return None


def money(value: str | int | float | None) -> Decimal:
    try:
        return Decimal(str(value or "0"))
    except Exception:
        return Decimal("0")
