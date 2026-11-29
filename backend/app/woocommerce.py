import base64
import hashlib
import hmac
import secrets
import time
from decimal import Decimal
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit, urlunsplit

import httpx
from sqlalchemy import select

from app.config import settings
from app.models import Customer, Order, OrderItem, CustomerEmail, SyncState


def is_stale_update(
    incoming: datetime | None,
    current: datetime | None,
) -> bool:
    if incoming is None or current is None:
        return False
    if incoming.tzinfo is None:
        incoming = incoming.replace(tzinfo=timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return incoming < current


class WooCommerceConnectionError(Exception):
    pass


class WooCommerceClient:
    def __init__(
        self,
        base_url: str,
        consumer_key: str,
        consumer_secret: str,
        allow_insecure_http: bool = False,
    ):
        self.base_url = base_url.rstrip("/")
        self.consumer_key = consumer_key
        self.consumer_secret = consumer_secret
        self.allow_insecure_http = allow_insecure_http

    def _request_options(self, url: str) -> dict:
        parsed_url = urlsplit(url)
        headers = (
            {"Host": "localhost:8080"}
            if parsed_url.hostname == "host.docker.internal"
            else None
        )
        if parsed_url.scheme == "http":
            local_allowed = (
                self.allow_insecure_http
                and parsed_url.hostname
                in {"wordpress", "localhost", "127.0.0.1", "host.docker.internal"}
            )
            if not local_allowed:
                raise WooCommerceConnectionError(
                    "WOO_BASE_URL must use HTTPS for non-local stores."
                )
            params = _oauth_query_params(
                url,
                headers["Host"] if headers else parsed_url.netloc,
                self.consumer_key,
                self.consumer_secret,
            )
            return {"auth": None, "params": params, "headers": headers}
        return {"auth": (self.consumer_key, self.consumer_secret), "headers": headers}

    async def get_paginated(self, path: str, params: dict | None = None) -> list[dict]:
        results: list[dict] = []
        page = 1
        while True:
            request_params = dict(params or {})
            request_params["per_page"] = 100
            request_params["page"] = page
            url = f"{self.base_url}/wp-json/wc/v3/{path.lstrip('/')}"
            options = self._request_options(url)
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=False) as client:
                response = await client.get(url, **options)
                response.raise_for_status()
                data = response.json()
            if not isinstance(data, list) or not data:
                break
            results.extend(data)
            total_pages = response.headers.get("X-WP-TotalPages")
            if total_pages:
                if page >= int(total_pages):
                    break
            elif len(data) < 100:
                break
            page += 1
        return results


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


async def upsert_customer_from_woocommerce(
    db, store_id: int, woo_customer: dict
) -> Customer:
    woo_id = int(woo_customer["id"])
    modified = parse_datetime(
        woo_customer.get("date_modified_gmt") or woo_customer.get("date_modified")
    )
    record = await db.scalar(
        select(Customer).where(
            Customer.store_id == store_id,
            Customer.woo_customer_id == woo_id,
        )
    )
    if record and is_stale_update(modified, record.woo_modified_at):
        return record
    if not record:
        record = Customer(store_id=store_id, woo_customer_id=woo_id)
        db.add(record)
    record.email = woo_customer.get("email")
    first_name = woo_customer.get("first_name") or ""
    last_name = woo_customer.get("last_name") or ""
    record.name = f"{first_name} {last_name}".strip() or woo_customer.get("username", "")
    record.phone = woo_customer.get("phone")
    record.woo_modified_at = modified or record.woo_modified_at
    record.deleted_at = None
    return record


async def upsert_order_from_woocommerce(
    db, store_id: int, woo_order: dict
) -> tuple[Order, Customer | None, bool]:
    woo_id = int(woo_order["id"])
    modified = parse_datetime(
        woo_order.get("date_modified_gmt") or woo_order.get("date_modified")
    )
    record = await db.scalar(
        select(Order).where(
            Order.store_id == store_id,
            Order.woo_order_id == woo_id,
        )
    )
    if record and is_stale_update(modified, record.woo_modified_at):
        return record, None, False

    is_new_order = record is None
    previous_status = record.woo_status if record else None
    woo_status = woo_order.get("status", "")
    customer_payload_id = int(woo_order.get("customer_id") or 0)
    customer = None
    if customer_payload_id:
        customer = await db.scalar(
            select(Customer).where(
                Customer.store_id == store_id,
                Customer.woo_customer_id == customer_payload_id,
            )
        )
        if not customer:
            billing = woo_order.get("billing") or {}
            customer_name = (
                f"{billing.get('first_name', '')} {billing.get('last_name', '')}"
            ).strip()
            customer = Customer(
                store_id=store_id,
                woo_customer_id=customer_payload_id,
                email=billing.get("email"),
                name=customer_name,
                phone=billing.get("phone"),
                woo_modified_at=modified,
            )
            db.add(customer)
            await db.flush()

    if not record:
        record = Order(store_id=store_id, woo_order_id=woo_id)
        db.add(record)
    record.customer_id = customer.id if customer else None
    record.woo_status = woo_status
    record.crm_status = map_woo_status(woo_status)
    record.total = money(woo_order.get("total"))
    record.currency = woo_order.get("currency", "USD")
    record.tracking_info = first_tracking(woo_order)
    record.woo_modified_at = modified or record.woo_modified_at
    record.deleted_at = None
    record.updated_at = datetime.now(timezone.utc)
    await db.flush()
    return record, customer, is_new_order or previous_status != woo_status


async def sync_customers(db, store_id: int, client: WooCommerceClient, modified_after: str | None = None) -> int:
    params = {}
    if modified_after:
        params["modified_after"] = modified_after
    customers = await client.get_paginated("customers", params)
    for woo_customer in customers:
        await upsert_customer_from_woocommerce(db, store_id, woo_customer)
    await db.commit()
    return len(customers)


async def get_order_line_items(client: WooCommerceClient, order_id: int) -> list[dict]:
    return await client.get_paginated(f"orders/{order_id}/line_items")


async def upsert_order_items_from_woocommerce(db, store_id: int, order_id: int, line_items: list[dict]) -> int:
    for item in line_items:
        woo_item_id = int(item["id"])
        record = await db.scalar(
            select(OrderItem).where(
                OrderItem.store_id == store_id,
                OrderItem.woo_order_item_id == woo_item_id,
            )
        )
        if not record:
            record = OrderItem(
                store_id=store_id,
                order_id=order_id,
                woo_order_item_id=woo_item_id,
            )
            db.add(record)
        record.product_name = item.get("name", "")
        record.sku = item.get("sku")
        record.quantity = int(item.get("quantity", 1))
        record.price = money(item.get("total") or item.get("price"))
    await db.flush()
    return len(line_items)


async def sync_orders(db, store_id: int, client: WooCommerceClient, modified_after: str | None = None) -> int:
    params = {}
    if modified_after:
        params["modified_after"] = modified_after
    orders = await client.get_paginated("orders", params)
    for woo_order in orders:
        order, _, _ = await upsert_order_from_woocommerce(db, store_id, woo_order)
        if order:
            line_items = await get_order_line_items(client, woo_order["id"])
            await upsert_order_items_from_woocommerce(db, store_id, order.id, line_items)
    await update_customer_aggregates(db, store_id)
    await db.commit()
    return len(orders)


async def get_sync_state(db, store_id: int, resource: str) -> str | None:
    record = await db.scalar(
        select(SyncState).where(
            SyncState.store_id == store_id,
            SyncState.resource == resource,
        )
    )
    return record.last_modified_cursor if record else None


async def update_sync_state(db, store_id: int, resource: str, cursor: str) -> None:
    record = await db.scalar(
        select(SyncState).where(
            SyncState.store_id == store_id,
            SyncState.resource == resource,
        )
    )
    if not record:
        record = SyncState(store_id=store_id, resource=resource)
        db.add(record)
    record.last_modified_cursor = cursor
    record.last_run_at = datetime.now(timezone.utc)
    record.updated_at = datetime.now(timezone.utc)
    await db.commit()


async def sync_incremental(db, store_id: int, client: WooCommerceClient) -> dict:
    customer_cursor = await get_sync_state(db, store_id, "customers")
    order_cursor = await get_sync_state(db, store_id, "orders")

    customer_count = await sync_customers(db, store_id, client, customer_cursor)
    order_count = await sync_orders(db, store_id, client, order_cursor)

    if customer_count > 0:
        await update_sync_state(db, store_id, "customers", datetime.now(timezone.utc).isoformat())
    if order_count > 0:
        await update_sync_state(db, store_id, "orders", datetime.now(timezone.utc).isoformat())

    return {"customers_synced": customer_count, "orders_synced": order_count}


async def update_customer_aggregates(db, store_id: int) -> None:
    result = await db.execute(
        select(Customer).where(
            Customer.store_id == store_id,
            Customer.deleted_at.is_(None),
        )
    )
    customers = list(result.scalars())
    for customer in customers:
        result = await db.execute(
            select(Order).where(
                Order.store_id == store_id,
                Order.customer_id == customer.id,
                Order.deleted_at.is_(None),
            )
        )
        customer_orders = list(result.scalars())
        customer.order_count = len(customer_orders)
        customer.total_spent = sum(
            (o.total for o in customer_orders), Decimal("0")
        )
        datetimes = [o.created_at for o in customer_orders if o.created_at]
        customer.last_order_at = max(datetimes) if datetimes else None
