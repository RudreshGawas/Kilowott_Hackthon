import hashlib
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer
from redis.exceptions import RedisError
from jose import JWTError, jwt
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db, init_db, SessionLocal
from app.email_provider import EmailProviderError, send_with_resend
from app.gemini import draft_with_gemini
from app.models import AgentRun, Communication, Customer, CustomerEmail, DeadLetter, Order, OrderItem, Segment, Store, SyncEvent, SyncState, User
from app.schemas import (
    CommunicationOut,
    CommunicationSendOut,
    CustomerOut,
    LoginIn,
    OrderOut,
    TokenOut,
    UserOut,
    DraftIn,
    OrderSupportIn,
    NlQueryIn,
)
from app.security import create_access_token, verify_password, JWT_ALGORITHM
from app.woocommerce import (
    WooCommerceClient,
    WooCommerceConnectionError,
    check_woocommerce_connection,
    first_tracking,
    get_order_line_items,
    map_woo_status,
    money,
    parse_datetime,
    sync_customers,
    sync_incremental,
    sync_orders,
    upsert_order_items_from_woocommerce,
    verify_webhook,
)
from app.webhook_queue import create_redis_client, enqueue_webhook_event
from app.analytics import run_segmentation, run_churn_scoring, run_daily_orchestrator
from app.agents import run_order_support_agent, run_nl_query_agent


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


@asynccontextmanager
async def lifespan(application: FastAPI):
    application.state.redis = create_redis_client()
    try:
        await init_db()
        async with SessionLocal() as db:
            store = await db.scalar(select(Store).where(Store.id == 1))
            if not store:
                db.add(Store(id=1, name="Demo Store", base_url=""))
                await db.commit()
        yield
    finally:
        await application.state.redis.aclose()


app = FastAPI(title="WooCommerce CRM", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/ready")
async def ready(request: Request, db: AsyncSession = Depends(get_db)):
    await db.execute(select(Store.id).limit(1))
    try:
        await request.app.state.redis.ping()
    except RedisError as error:
        raise HTTPException(503, "Redis webhook queue is unavailable") from error
    return {"status": "ready", "database": "ok", "queue": "ok"}


async def current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired access token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not settings.jwt_secret_key:
        raise HTTPException(503, "JWT_SECRET_KEY is not configured")
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[JWT_ALGORITHM])
        user_id = int(payload["sub"])
    except (JWTError, KeyError, TypeError, ValueError):
        raise credentials_error

    user = await db.scalar(select(User).where(User.id == user_id))
    if not user or user.role != "admin":
        raise credentials_error
    return user


@app.post("/api/auth/login", response_model=TokenOut)
async def login(credentials: LoginIn, db: AsyncSession = Depends(get_db)):
    if not settings.jwt_secret_key:
        raise HTTPException(503, "JWT_SECRET_KEY is not configured")
    email = credentials.email.strip().lower()
    user = await db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenOut(access_token=create_access_token(user.id))


@app.get("/api/auth/me", response_model=UserOut)
async def me(user: User = Depends(current_user)):
    return user


@app.post("/api/woocommerce/test-connection")
async def test_woocommerce_connection(user: User = Depends(current_user)):
    if not all(
        (
            settings.woo_base_url,
            settings.woo_consumer_key,
            settings.woo_consumer_secret,
        )
    ):
        raise HTTPException(
            503,
            "WooCommerce is not configured. Set WOO_BASE_URL and API credentials.",
        )
    try:
        await check_woocommerce_connection(
            settings.woo_base_url,
            settings.woo_consumer_key,
            settings.woo_consumer_secret,
        )
    except WooCommerceConnectionError as error:
        raise HTTPException(502, str(error)) from error
    return {"connected": True}


@app.post("/api/woocommerce/sync")
async def sync_woocommerce(user: User = Depends(current_user)):
    if not all(
        (
            settings.woo_base_url,
            settings.woo_consumer_key,
            settings.woo_consumer_secret,
        )
    ):
        raise HTTPException(
            503,
            "WooCommerce is not configured. Set WOO_BASE_URL and API credentials.",
        )
    client = WooCommerceClient(
        settings.woo_base_url,
        settings.woo_consumer_key,
        settings.woo_consumer_secret,
        settings.woo_allow_insecure_http,
    )
    try:
        async with SessionLocal() as db:
            store = await db.scalar(select(Store).where(Store.id == user.store_id))
            if not store:
                raise HTTPException(404, "Store not found")
            result = await sync_incremental(db, user.store_id, client)
        return result
    except WooCommerceConnectionError as error:
        raise HTTPException(502, str(error)) from error
    except httpx.HTTPStatusError as error:
        if error.response.status_code in {401, 403}:
            raise HTTPException(
                502, "WooCommerce rejected the API credentials or permissions."
            ) from error
        raise HTTPException(
            502, f"WooCommerce returned HTTP {error.response.status_code}."
        ) from error
    except httpx.RequestError as error:
        raise HTTPException(502, "Could not reach the WooCommerce API.") from error


@app.get("/api/woocommerce/sync-status")
async def sync_status(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    store_id = user.store_id
    sync_states = await db.execute(
        select(SyncState).where(SyncState.store_id == store_id)
    )
    sync_states_list = list(sync_states.scalars())

    recent_sync_events = await db.execute(
        select(SyncEvent)
        .where(SyncEvent.store_id == store_id)
        .order_by(SyncEvent.created_at.desc())
        .limit(50)
    )
    recent_events = list(recent_sync_events.scalars())

    failed_events = [e for e in recent_events if e.status in {"failed", "processing"}]
    dead_letters_query = await db.execute(
        select(DeadLetter).where(DeadLetter.store_id == store_id).order_by(DeadLetter.created_at.desc()).limit(50)
    )
    dead_letters = list(dead_letters_query.scalars())

    return {
        "sync_state": [
            {"resource": s.resource, "last_modified_cursor": s.last_modified_cursor, "last_run_at": s.last_run_at}
            for s in sync_states_list
        ],
        "recent_events": [
            {
                "id": e.id,
                "delivery_id": e.delivery_id,
                "event_type": e.event_type,
                "status": e.status,
                "attempts": e.attempts,
                "error": e.error,
                "created_at": e.created_at,
                "processed_at": e.processed_at,
            }
            for e in recent_events
        ],
        "failed_events": [
            {
                "id": e.id,
                "delivery_id": e.delivery_id,
                "event_type": e.event_type,
                "status": e.status,
                "attempts": e.attempts,
                "error": e.error,
                "created_at": e.created_at,
            }
            for e in failed_events
        ],
        "dead_letters": [
            {
                "id": d.id,
                "event_id": d.event_id,
                "error": d.error,
                "created_at": d.created_at,
            }
            for d in dead_letters
        ],
    }


@app.get("/api/customers", response_model=list[CustomerOut])
async def customers(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    result = await db.execute(
        select(Customer).where(
            Customer.store_id == user.store_id,
            Customer.deleted_at.is_(None),
        ).order_by(Customer.id)
    )
    return list(result.scalars())


@app.get("/api/customers/{customer_id}", response_model=CustomerOut)
async def customer(
    customer_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    record = await db.scalar(
        select(Customer).where(
            Customer.store_id == user.store_id,
            Customer.id == customer_id,
            Customer.deleted_at.is_(None),
        )
    )
    if not record:
        raise HTTPException(404, "Customer not found")
    return record


@app.get("/api/customers/{customer_id}/intelligence")
async def customer_intelligence(
    customer_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    record = await db.scalar(
        select(Customer).where(
            Customer.store_id == user.store_id,
            Customer.id == customer_id,
            Customer.deleted_at.is_(None),
        )
    )
    if not record:
        raise HTTPException(404, "Customer not found")

    ltv = float(record.total_spent or 0)
    order_count = record.order_count or 0
    aov = (ltv / order_count) if order_count > 0 else 0.0

    now = datetime.now(timezone.utc)
    days_since_last = None
    if record.last_order_at:
        dt = record.last_order_at if record.last_order_at.tzinfo else record.last_order_at.replace(tzinfo=timezone.utc)
        days_since_last = (now - dt).days

    evidence = [
        f"{order_count} completed orders recorded",
        f"₹{aov:,.2f} average order value (AOV)",
        f"₹{ltv:,.2f} total lifetime customer spend",
    ]
    if days_since_last is not None:
        evidence.append(f"Last purchase was {days_since_last} days ago")
    else:
        evidence.append("No recent purchase date recorded")

    churn_factors = []
    churn_score = 15
    if days_since_last is not None:
        if days_since_last > 120:
            churn_factors.append(f"{days_since_last} days since last purchase (Critical inactivity threshold)")
            churn_score += 45
        elif days_since_last > 60:
            churn_factors.append(f"{days_since_last} days since last purchase (High inactivity threshold)")
            churn_score += 30
        elif days_since_last > 30:
            churn_factors.append(f"{days_since_last} days since last purchase (Moderate gap)")
            churn_score += 15
    if order_count >= 3 and days_since_last and days_since_last > 45:
        churn_factors.append("Previously frequent purchaser with declining purchase frequency")
        churn_score += 20
    if ltv > 1000 and days_since_last and days_since_last > 60:
        churn_factors.append("High-value lifetime customer with prolonged dormancy")
        churn_score += 25
    churn_score = min(100, churn_score)

    risk_level = record.churn_risk or ("critical" if churn_score >= 70 else "high" if churn_score >= 50 else "medium" if churn_score >= 30 else "low")
    segment = record.segment or "Valued Customer"

    first_name = record.name.split(" ")[0] if record.name else "The customer"
    recency_text = f"They haven't made a purchase in {days_since_last} days." if days_since_last is not None else "No recent purchases recorded."
    summary = (
        f"{first_name} has completed {order_count} order{'s' if order_count != 1 else ''} "
        f"with an average order value of ₹{aov:,.2f}. {recency_text} "
        f"Currently classified in the '{segment}' segment with {risk_level} churn risk ({churn_score}/100)."
    )

    if risk_level in {"critical", "high"}:
        recommendation = "Prepare a personalised win-back campaign highlighting new arrivals in their previously purchased categories."
        recommended_action_type = "winback"
    elif segment in {"Champions", "Loyal Customers"}:
        recommendation = "Send a VIP loyalty appreciation message offering early access to upcoming product drops."
        recommended_action_type = "vip_loyalty"
    elif segment == "New Customers" or order_count <= 1:
        recommendation = "Send a warm welcome series check-in with product care instructions and a second-order perk."
        recommended_action_type = "welcome"
    else:
        recommendation = "Keep engaged with periodic relevant product recommendations and seasonal promotions."
        recommended_action_type = "nurture"

    return {
        "customer_id": record.id,
        "name": record.name,
        "email": record.email,
        "phone": record.phone,
        "lifetime_value": ltv,
        "order_count": order_count,
        "average_order_value": round(aov, 2),
        "days_since_last_order": days_since_last,
        "segment": segment,
        "churn_risk": risk_level,
        "churn_score": churn_score,
        "churn_factors": churn_factors,
        "summary": summary,
        "recommended_action": recommendation,
        "recommended_action_type": recommended_action_type,
        "evidence": evidence,
    }


@app.get("/api/orders", response_model=list[OrderOut])
async def orders(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    result = await db.execute(
        select(Order).where(
            Order.store_id == user.store_id,
            Order.deleted_at.is_(None),
        ).order_by(Order.id.desc())
    )
    return list(result.scalars())


@app.get("/api/orders/{order_id}", response_model=OrderOut)
async def order(
    order_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    record = await db.scalar(
        select(Order).where(Order.store_id == user.store_id, Order.id == order_id)
    )
    if not record:
        raise HTTPException(404, "Order not found")
    return record


@app.post("/api/webhooks/woocommerce", status_code=200)
async def woo_webhook(
    request: Request,
    x_wc_webhook_resource: str | None = Header(default=None),
    x_wc_webhook_event: str | None = Header(default=None),
    x_wc_webhook_delivery_id: str | None = Header(default=None),
    x_wc_webhook_signature: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    raw = await request.body()
    if not verify_webhook(raw, x_wc_webhook_signature):
        raise HTTPException(401, "Invalid webhook signature")

    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        text = raw.decode("utf-8", errors="replace").strip()
        if "=" in text:
            # WooCommerce webhook ping/handshake may be form-encoded; acknowledge and ignore.
            return {"status": "ignored", "reason": "non-json delivery"}
        raise HTTPException(400, "Webhook body must be valid JSON")

    resource = (x_wc_webhook_resource or "").lower()
    event = (x_wc_webhook_event or "").lower()
    if resource not in {"order", "customer"} or event not in {
        "created",
        "updated",
        "deleted",
    }:
        raise HTTPException(400, "Unsupported WooCommerce webhook resource or event")
    if not isinstance(payload, dict) or not payload.get("id"):
        raise HTTPException(400, "Webhook payload must contain an entity id")
    try:
        entity_id = int(payload["id"])
    except (TypeError, ValueError):
        raise HTTPException(400, "Webhook entity id must be an integer")
    if entity_id <= 0:
        raise HTTPException(400, "Webhook entity id must be positive")

    payload_hash = hashlib.sha256(raw).hexdigest()
    delivery_id = x_wc_webhook_delivery_id or payload_hash
    if len(delivery_id) > 200:
        raise HTTPException(400, "Webhook delivery ID is too long")
    event_type = f"{resource}.{event}"

    try:
        queue_id = await enqueue_webhook_event(
            request.app.state.redis,
            store_id=1,
            delivery_id=delivery_id,
            event_type=event_type,
            payload_hash=payload_hash,
            payload=payload,
        )
    except RedisError as error:
        raise HTTPException(
            503,
            "Webhook queue is unavailable; WooCommerce should retry delivery.",
        ) from error
    return {"status": "queued", "queue_id": queue_id}


async def process_webhook_event(
    db: AsyncSession,
    *,
    store_id: int,
    delivery_id: str,
    event_type: str,
    payload_hash: str,
    payload: dict,
) -> str:
    existing = await db.scalar(
        select(SyncEvent).where(
            SyncEvent.store_id == store_id,
            SyncEvent.delivery_id == delivery_id,
            SyncEvent.payload_hash == payload_hash,
        )
    )
    if existing:
        # Allow retry of previously failed events
        if existing.status in {"failed", "processing"}:
            existing.status = "processing"
            existing.attempts += 1
            await db.flush()
        else:
            return "duplicate"

    sync_event = SyncEvent(
        store_id=store_id,
        delivery_id=delivery_id,
        event_type=event_type,
        payload_hash=payload_hash,
        status="processing",
        attempts=(existing.attempts + 1) if existing else 1,
    )
    if not existing:
        db.add(sync_event)
    await db.flush()

    try:
        resource, event = event_type.split(".", 1)
        stale = False
        if event == "deleted":
            if resource == "order":
                stale = await soft_delete_order(db, store_id, payload)
            else:
                stale = await soft_delete_customer(db, store_id, payload)
        elif resource == "order":
            order, customer, status_changed, stale = await upsert_order(
                db, store_id, payload
            )
            if not stale and status_changed and customer and customer.email:
                await create_order_status_draft(
                    db,
                    store_id=store_id,
                    order=order,
                    customer=customer,
                    payload_hash=payload_hash,
                )
        else:
            _, stale = await upsert_customer(db, store_id, payload)

        sync_event.status = "stale" if stale else "processed"
        sync_event.processed_at = datetime.now(timezone.utc)
        await db.commit()
        return sync_event.status
    except Exception as error:
        sync_event.status = "failed"
        sync_event.error = str(error)
        sync_event.processed_at = datetime.now(timezone.utc)
        await db.commit()

        import json
        dead_letter = DeadLetter(
            store_id=store_id,
            event_id=delivery_id,
            error=str(error),
            payload=json.dumps(payload),
        )
        db.add(dead_letter)
        await db.commit()
        raise


async def upsert_customer(
    db: AsyncSession,
    store_id: int,
    payload: dict,
) -> tuple[Customer, bool]:
    woo_id = int(payload["id"])
    modified = parse_datetime(
        payload.get("date_modified_gmt") or payload.get("date_modified")
    )
    record = await db.scalar(
        select(Customer).where(
            Customer.store_id == store_id,
            Customer.woo_customer_id == woo_id,
        )
    )
    if record and is_stale_update(modified, record.woo_modified_at):
        return record, True
    billing = payload.get("billing") or {}
    if not record:
        record = Customer(store_id=store_id, woo_customer_id=woo_id)
        db.add(record)
    record.email = payload.get("email") or billing.get("email")
    record.name = f"{payload.get('first_name') or billing.get('first_name', '')} {payload.get('last_name') or billing.get('last_name', '')}".strip()
    record.phone = billing.get("phone")
    record.woo_modified_at = modified or record.woo_modified_at
    record.deleted_at = None
    return record, False


async def upsert_order(
    db: AsyncSession,
    store_id: int,
    payload: dict,
) -> tuple[Order, Customer | None, bool, bool]:
    woo_id = int(payload["id"])
    modified = parse_datetime(
        payload.get("date_modified_gmt") or payload.get("date_modified")
    )
    record = await db.scalar(
        select(Order).where(
            Order.store_id == store_id,
            Order.woo_order_id == woo_id,
        )
    )
    if record and is_stale_update(modified, record.woo_modified_at):
        return record, None, False, True

    is_new_order = record is None
    previous_status = record.woo_status if record else None
    woo_status = payload.get("status", "")
    customer_payload_id = int(payload.get("customer_id") or 0)
    customer = None
    if customer_payload_id:
        customer = await db.scalar(
            select(Customer).where(
                Customer.store_id == store_id,
                Customer.woo_customer_id == customer_payload_id,
            )
        )
        if not customer:
            billing = payload.get("billing") or {}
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
    elif record and record.customer_id:
        customer = await db.scalar(
            select(Customer).where(
                Customer.store_id == store_id,
                Customer.id == record.customer_id,
            )
        )

    if not record:
        record = Order(store_id=store_id, woo_order_id=woo_id)
        db.add(record)
    record.customer_id = customer.id if customer else None
    record.woo_status = woo_status
    record.crm_status = map_woo_status(woo_status)
    record.total = money(payload.get("total"))
    record.currency = payload.get("currency", "USD")
    record.tracking_info = first_tracking(payload)
    record.woo_modified_at = modified or record.woo_modified_at
    record.deleted_at = None
    record.updated_at = datetime.now(timezone.utc)
    await db.flush()

    line_items = payload.get("line_items") or []
    if line_items:
        await upsert_order_items_from_woocommerce(db, store_id, record.id, line_items)

    return record, customer, is_new_order or previous_status != woo_status, False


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


async def soft_delete_order(
    db: AsyncSession,
    store_id: int,
    payload: dict,
) -> bool:
    woo_id = int(payload["id"])
    record = await db.scalar(
        select(Order).where(
            Order.store_id == store_id,
            Order.woo_order_id == woo_id,
        )
    )
    if not record:
        return False
    modified = parse_datetime(
        payload.get("date_modified_gmt") or payload.get("date_modified")
    )
    if is_stale_update(modified, record.woo_modified_at):
        return True
    record.deleted_at = datetime.now(timezone.utc)
    record.woo_modified_at = modified or record.woo_modified_at
    return False


async def soft_delete_customer(
    db: AsyncSession,
    store_id: int,
    payload: dict,
) -> bool:
    woo_id = int(payload["id"])
    record = await db.scalar(
        select(Customer).where(
            Customer.store_id == store_id,
            Customer.woo_customer_id == woo_id,
        )
    )
    if not record:
        return False
    modified = parse_datetime(
        payload.get("date_modified_gmt") or payload.get("date_modified")
    )
    if is_stale_update(modified, record.woo_modified_at):
        return True
    record.deleted_at = datetime.now(timezone.utc)
    record.woo_modified_at = modified or record.woo_modified_at
    return False


ORDER_DRAFT_COPY = {
    "pending": (
        "Your order #{order_id} is confirmed",
        "Hi {first_name},\n\nThank you for your order #{order_id}! We've received it and will begin processing shortly.\n\nOrder total: {order_total} {currency}\n\nWe'll notify you when your order ships.\n\nThanks,\nDemo Store",
    ),
    "processing": (
        "Order #{order_id} is being processed",
        "Hi {first_name},\n\nYour order #{order_id} is currently being processed and prepared for shipment.\n\nOrder total: {order_total} {currency}\n\nWe'll send tracking information as soon as it ships.\n\nThanks,\nDemo Store",
    ),
    "on-hold": (
        "Update on order #{order_id}",
        "Hi {first_name},\n\nYour order #{order_id} is currently on hold. This may be due to payment verification or inventory availability.\n\nOrder total: {order_total} {currency}\n\nWe'll share an update as soon as we have more information.\n\nThanks,\nDemo Store",
    ),
    "completed": (
        "Order #{order_id} has been delivered",
        "Hi {first_name},\n\nGreat news! Your order #{order_id} has been marked as delivered.\n\nOrder total: {order_total} {currency}\n{tracking_info}\n\nWe hope you love your purchase! If you have any questions or need assistance, please don't hesitate to reach out.\n\nThanks,\nDemo Store",
    ),
    "cancelled": (
        "Order #{order_id} has been cancelled",
        "Hi {first_name},\n\nYour order #{order_id} has been cancelled.\n\nOrder total: {order_total} {currency}\n\nIf this was a mistake or you'd like to place a new order, we're here to help.\n\nThanks,\nDemo Store",
    ),
    "refunded": (
        "Refund confirmation for order #{order_id}",
        "Hi {first_name},\n\nYour refund for order #{order_id} has been processed.\n\nRefund amount: {order_total} {currency}\n\nThe refund should appear in your original payment method within 5-10 business days.\n\nThanks,\nDemo Store",
    ),
    "failed": (
        "Payment update for order #{order_id}",
        "Hi {first_name},\n\nThe payment for your order #{order_id} was not successful.\n\nOrder total: {order_total} {currency}\n\nPlease check your payment details and try again, or contact us if you need assistance.\n\nThanks,\nDemo Store",
    ),
}


async def create_order_status_draft(
    db: AsyncSession,
    *,
    store_id: int,
    order: Order,
    customer: Customer,
    payload_hash: str,
) -> Communication | None:
    copy = ORDER_DRAFT_COPY.get(order.woo_status)
    if not copy or not customer.email:
        return None

    idempotency_key = hashlib.sha256(
        f"{store_id}:order-status:{order.woo_order_id}:{payload_hash}".encode()
    ).hexdigest()
    existing = await db.scalar(
        select(Communication).where(
            Communication.store_id == store_id,
            Communication.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return existing

    first_name = customer.name.split(" ")[0] if customer.name else "there"
    tracking_info = ""
    if order.tracking_info:
        tracking_info = f"\nTracking: {order.tracking_info}"

    generated = await draft_with_gemini(
        customer_name=first_name,
        order_id=order.id,
        woo_order_id=order.woo_order_id,
        woo_status=order.woo_status,
        crm_status=order.crm_status,
    )
    if generated:
        subject, body = generated.subject, generated.body
        model = settings.gemini_model
    else:
        subject_template, body_template = copy
        subject = subject_template.format(
            order_id=order.woo_order_id,
            first_name=first_name,
            order_total=order.total,
            currency=order.currency,
            tracking_info=tracking_info,
        )
        body = body_template.format(
            order_id=order.woo_order_id,
            first_name=first_name,
            order_total=order.total,
            currency=order.currency,
            tracking_info=tracking_info,
        )
        model = "deterministic-template"

    record = Communication(
        store_id=store_id,
        customer_id=customer.id,
        order_id=order.id,
        channel="email",
        subject=subject,
        body=body,
        status="draft",
        created_by="agent",
        idempotency_key=idempotency_key,
    )
    db.add(record)
    db.add(
        AgentRun(
            store_id=store_id,
            agent_name="communication",
            prompt_version="order-status-v1",
            model=model,
            input=json.dumps(
                {
                    "customer_first_name": first_name,
                    "woo_order_id": order.woo_order_id,
                    "woo_status": order.woo_status,
                    "crm_status": order.crm_status,
                }
            ),
            tool_calls="[]",
            output=json.dumps({"subject": subject, "body": body}),
            status="completed",
        )
    )
    return record


@app.get("/api/communications", response_model=list[CommunicationOut])
async def communications(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    result = await db.execute(
        select(Communication).where(
            Communication.store_id == user.store_id
        ).order_by(Communication.created_at.desc())
    )
    return list(result.scalars())


@app.post("/api/communications/{communication_id}/approve", response_model=CommunicationOut)
async def approve(
    communication_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    record = await db.scalar(
        select(Communication).where(
            Communication.store_id == user.store_id,
            Communication.id == communication_id,
        )
    )
    if not record:
        raise HTTPException(404, "Communication not found")
    if record.status not in {"draft", "failed"}:
        raise HTTPException(409, f"Cannot approve message in {record.status} state")
    record.status = "approved"
    record.approved_by = user.email
    record.approved_content_hash = communication_content_hash(record)
    await db.commit()
    await db.refresh(record)
    return record


def communication_content_hash(record: Communication) -> str:
    return hashlib.sha256(
        (record.subject + "\n" + record.body).encode()
    ).hexdigest()


@app.post(
    "/api/communications/{communication_id}/send",
    response_model=CommunicationSendOut,
)
async def send_approved_communication(
    communication_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    if not settings.resend_api_key or not settings.email_from:
        raise HTTPException(
            503,
            "Email delivery is not configured. Set RESEND_API_KEY and EMAIL_FROM.",
        )

    record = await db.scalar(
        select(Communication).where(
            Communication.store_id == user.store_id,
            Communication.id == communication_id,
        )
    )
    if not record:
        raise HTTPException(404, "Communication not found")
    if record.status != "approved" or not record.approved_content_hash:
        raise HTTPException(409, "Only approved communications can be sent")
    if record.channel != "email":
        raise HTTPException(409, "Only email communications can be sent")
    content_hash = communication_content_hash(record)
    if record.approved_content_hash != content_hash:
        record.status = "draft"
        record.approved_by = None
        record.approved_content_hash = None
        await db.commit()
        raise HTTPException(
            409,
            "Message content changed after approval. Review and approve it again.",
        )

    customer = await db.scalar(
        select(Customer).where(
            Customer.store_id == user.store_id,
            Customer.id == record.customer_id,
            Customer.deleted_at.is_(None),
        )
    )
    if not customer or not customer.email:
        raise HTTPException(422, "Customer does not have an email address")
    if settings.resend_test_mode and not settings.resend_test_recipient.strip():
        raise HTTPException(
            503,
            "Set RESEND_TEST_RECIPIENT to the email address on your Resend account.",
        )
    recipient = (
        settings.resend_test_recipient.strip()
        if settings.resend_test_mode
        else customer.email
    )

    claim = await db.execute(
        update(Communication)
        .where(
            Communication.store_id == user.store_id,
            Communication.id == communication_id,
            Communication.status == "approved",
            Communication.approved_content_hash == content_hash,
            Communication.subject == record.subject,
            Communication.body == record.body,
        )
        .values(status="sending")
    )
    if claim.rowcount != 1:
        await db.rollback()
        raise HTTPException(409, "Communication is already being sent or is no longer approved")
    await db.commit()

    idempotency_key = (
        f"crm-{user.store_id}-{communication_id}-{content_hash}"
    )
    try:
        provider_message_id = await send_with_resend(
            api_key=settings.resend_api_key,
            from_email=settings.email_from,
            to_email=recipient,
            subject=record.subject,
            body=record.body,
            idempotency_key=idempotency_key,
        )
    except EmailProviderError as error:
        record.status = "failed"
        db.add(
            AgentRun(
                store_id=user.store_id,
                agent_name="communication_delivery",
                prompt_version="resend-v1",
                model="resend",
                input=json.dumps({"communication_id": record.id}),
                tool_calls="[]",
                output=json.dumps({"error": str(error)}),
                status="failed",
            )
        )
        await db.commit()
        raise HTTPException(502, str(error)) from error

    record.status = "sent"
    record.sent_at = datetime.now(timezone.utc)
    db.add(
        AgentRun(
            store_id=user.store_id,
            agent_name="communication_delivery",
            prompt_version="resend-v1",
            model="resend",
            input=json.dumps({"communication_id": record.id}),
            tool_calls="[]",
            output=json.dumps({"provider_message_id": provider_message_id}),
            status="completed",
        )
    )
    await db.commit()
    await db.refresh(record)
    return CommunicationSendOut(
        **CommunicationOut.model_validate(record).model_dump(),
        delivered_to=recipient,
        test_mode=settings.resend_test_mode,
    )


@app.post("/api/communications/draft", response_model=CommunicationOut)
async def draft_communication(
    customer_id: int | None = None,
    order_id: int | None = None,
    body: DraftIn | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    target_customer_id = (body.customer_id if body else None) or customer_id
    if target_customer_id is None:
        raise HTTPException(422, "customer_id is required")
    target_order_id = (body.order_id if body else None) or order_id
    customer = await db.scalar(
        select(Customer).where(
            Customer.store_id == user.store_id,
            Customer.id == target_customer_id,
        )
    )
    if not customer:
        raise HTTPException(404, "Customer not found")

    order = None
    if target_order_id:
        order = await db.scalar(
            select(Order).where(
                Order.store_id == user.store_id,
                Order.id == target_order_id,
            )
        )

    first_name = customer.name.split(" ")[0] if customer.name else "there"
    order_ref = f" order #{order.woo_order_id}" if order else ""
    generated = await draft_with_gemini(
        customer_name=customer.name,
        order_id=order.id if order else None,
        woo_order_id=order.woo_order_id if order else None,
        woo_status=order.woo_status if order else None,
        crm_status=order.crm_status if order else None,
    )
    if generated:
        subject = generated.subject
        body = generated.body
    else:
        subject = f"Update on{order_ref}" if order else "A personal update"
        body = (
            f"Hi {first_name},\n\n"
            f"We wanted to share an update on{order_ref}.\n\n"
            "Thanks,\nDemo Store"
        )
    import hashlib
    idempotency_key = hashlib.sha256(
        f"demo:{customer_id}:{order_id}:draft".encode()
    ).hexdigest()
    existing = await db.scalar(
        select(Communication).where(
            Communication.store_id == user.store_id,
            Communication.idempotency_key == idempotency_key,
        )
    )
    if existing:
        return existing

    record = Communication(
        store_id=user.store_id,
        customer_id=customer.id,
        order_id=order.id if order else None,
        subject=subject,
        body=body,
        status="draft",
        created_by="agent",
        idempotency_key=idempotency_key,
    )
    db.add(record)
    db.add(AgentRun(
        store_id=user.store_id,
        agent_name="communication",
        model="deterministic-template",
        input=f'{{"customer_id":{customer_id},"order_id":{order_id}}}',
        tool_calls="[]",
        output=body,
        status="completed",
    ))
    await db.commit()
    await db.refresh(record)
    return record


@app.post("/api/analytics/segment")
async def trigger_segmentation(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    result = await run_segmentation(db, user.store_id)
    return result


@app.post("/api/analytics/churn")
async def trigger_churn_scoring(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    result = await run_churn_scoring(db, user.store_id)
    return result


@app.post("/api/analytics/daily-orchestrator")
async def trigger_daily_orchestrator(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    result = await run_daily_orchestrator(db, user.store_id)
    return result


@app.get("/api/analytics/daily-digest")
async def get_daily_digest(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Customer).where(
            Customer.store_id == user.store_id,
            Customer.deleted_at.is_(None),
            Customer.churn_risk.in_(["high", "critical"]),
            Customer.total_spent > 200,
        ).order_by(Customer.total_spent.desc()).limit(5)
    )
    winback_candidates = list(result.scalars())
    
    result = await db.execute(
        select(Customer).where(
            Customer.store_id == user.store_id,
            Customer.deleted_at.is_(None),
            Customer.segment == "New Customers",
        ).order_by(Customer.last_order_at.desc()).limit(5)
    )
    welcome_candidates = list(result.scalars())

    segments_res = await db.execute(
        select(Segment).where(Segment.store_id == user.store_id)
    )
    segments_list = list(segments_res.scalars())

    return {
        "winback": [
            {
                "id": c.id,
                "name": c.name,
                "email": c.email,
                "total_spent": float(c.total_spent or 0),
                "order_count": c.order_count or 0,
                "churn_risk": c.churn_risk or "high",
                "segment": c.segment or "At Risk",
                "reason": "High lifetime value with declining purchase frequency and prolonged inactivity."
            }
            for c in winback_candidates
        ],
        "welcome": [
            {
                "id": c.id,
                "name": c.name,
                "email": c.email,
                "total_spent": float(c.total_spent or 0),
                "order_count": c.order_count or 1,
                "segment": "New Customer",
                "reason": "Recently made their first store purchase; high conversion potential with welcome sequence."
            }
            for c in welcome_candidates
        ],
        "segments_summary": [
            {"id": s.id, "name": s.name, "description": s.description}
            for s in segments_list
        ]
    }


@app.get("/api/analytics/segments")
async def get_segments(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Segment).where(Segment.store_id == user.store_id)
    )
    return list(result.scalars())


@app.get("/api/analytics/customers-by-segment/{segment_name}")
async def get_customers_by_segment(
    segment_name: str,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Customer).where(
            Customer.store_id == user.store_id,
            Customer.deleted_at.is_(None),
            Customer.segment == segment_name,
        ).order_by(Customer.total_spent.desc())
    )
    return list(result.scalars())


@app.post("/api/agents/order-support")
async def order_support_agent(
    query: str | None = None,
    customer_id: int | None = None,
    order_id: int | None = None,
    body: OrderSupportIn | None = None,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    final_query = (body.query if body else None) or query or ""
    final_customer_id = (body.customer_id if body else None) or customer_id
    final_order_id = (body.order_id if body else None) or order_id
    result = await run_order_support_agent(db, user.store_id, final_query, final_customer_id, final_order_id)
    return result


@app.post("/api/agents/nl-query")
async def nl_query_agent(
    query: str | None = None,
    body: NlQueryIn | None = None,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    final_query = (body.query if body else None) or query or ""
    result = await run_nl_query_agent(db, user.store_id, final_query)
    return result
