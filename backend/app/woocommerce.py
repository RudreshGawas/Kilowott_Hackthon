import base64
import hashlib
import hmac
import secrets
import time
from decimal import Decimal
from datetime import datetime
from urllib.parse import quote, urlsplit, urlunsplit

import httpx

from app.config import settings


class WooCommerceConnectionError(Exception):
    pass


def _oauth_query_params(
    request_url: str,
    canonical_host: str,
    consumer_key: str,
    consumer_secret: str,
) -> dict[str, str]:
    parsed_url = urlsplit(request_url)
    signature_url = urlunsplit(
        (parsed_url.scheme, canonical_host, parsed_url.path, "", "")
    )
    params = {
        "oauth_consumer_key": consumer_key,
        "oauth_nonce": secrets.token_hex(16),
        "oauth_signature_method": "HMAC-SHA256",
        "oauth_timestamp": str(int(time.time())),
        "oauth_version": "1.0",
    }
    normalized_params = "%26".join(
        quote(
            f"{quote(key, safe='~')}={quote(value, safe='~')}",
            safe="~",
        )
        for key, value in sorted(params.items())
    )
    signature_base = (
        f"GET&{quote(signature_url, safe='~')}&{normalized_params}"
    )
    params["oauth_signature"] = base64.b64encode(
        hmac.new(
            f"{consumer_secret}&".encode(),
            signature_base.encode(),
            hashlib.sha256,
        ).digest()
    ).decode("ascii")
    return params


async def check_woocommerce_connection(
    base_url: str,
    consumer_key: str,
    consumer_secret: str,
) -> None:
    parsed_url = urlsplit(base_url)
    local_http_allowed = (
        settings.woo_allow_insecure_http
        and parsed_url.scheme == "http"
        and parsed_url.hostname
        in {"wordpress", "localhost", "127.0.0.1", "host.docker.internal"}
    )
    if (
        (parsed_url.scheme != "https" and not local_http_allowed)
        or not parsed_url.netloc
        or parsed_url.username
        or parsed_url.password
        or parsed_url.query
        or parsed_url.fragment
    ):
        raise WooCommerceConnectionError(
            "WOO_BASE_URL must use HTTPS, except for the explicitly enabled local WordPress service."
        )

    url = f"{base_url.rstrip('/')}/wp-json/wc/v3/system_status"
    headers = (
        {"Host": "localhost:8080"}
        if parsed_url.hostname == "host.docker.internal"
        else None
    )
    request_options = (
        {
            "auth": None,
            "params": _oauth_query_params(
                url,
                headers["Host"] if headers else parsed_url.netloc,
                consumer_key,
                consumer_secret,
            ),
        }
        if parsed_url.scheme == "http"
        else {"auth": (consumer_key, consumer_secret)}
    )
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
            response = await client.get(
                url,
                headers=headers,
                **request_options,
            )
            response.raise_for_status()
    except httpx.HTTPStatusError as error:
        if error.response.status_code in {401, 403}:
            raise WooCommerceConnectionError(
                "WooCommerce rejected the API credentials or permissions."
            ) from error
        raise WooCommerceConnectionError(
            f"WooCommerce returned HTTP {error.response.status_code}."
        ) from error
    except httpx.RequestError as error:
        raise WooCommerceConnectionError(
            "Could not reach the WooCommerce API over HTTPS."
        ) from error


def verify_webhook(raw_body: bytes, signature: str | None) -> bool:
    if not settings.woo_webhook_secret:
        return False
    if not signature:
        return False
    expected = base64.b64encode(hmac.new(
        settings.woo_webhook_secret.encode(),
        raw_body,
        hashlib.sha256,
    ).digest()).decode("ascii")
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
