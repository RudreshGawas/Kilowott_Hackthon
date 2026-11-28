import hashlib
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db, init_db, SessionLocal
from app.gemini import draft_with_gemini
from app.models import AgentRun, Communication, Customer, Order, Store, SyncEvent, User
from app.schemas import CommunicationOut, CustomerOut, LoginIn, OrderOut, TokenOut, UserOut
from app.security import create_access_token, verify_password, JWT_ALGORITHM
from app.woocommerce import first_tracking, map_woo_status, parse_datetime, verify_webhook


oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    async with SessionLocal() as db:
        store = await db.scalar(select(Store).where(Store.id == 1))
        if not store:
            db.add(Store(id=1, name="Demo Store", base_url=""))
            await db.commit()
    yield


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
async def ready(db: AsyncSession = Depends(get_db)):
    await db.execute(select(Store.id).limit(1))
    return {"status": "ready", "database": "ok", "queue": "degraded"}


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
    x_wc_webhook_id: str | None = Header(default=None),
    x_wc_webhook_resource: str | None = Header(default=None),
    x_wc_webhook_event: str | None = Header(default=None),
    x_wc_webhook_signature: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
):
    raw = await request.body()
    if not verify_webhook(raw, x_wc_webhook_signature):
        raise HTTPException(401, "Invalid webhook signature")

    payload = await request.json()
    delivery_id = x_wc_webhook_id or payload.get("id") and str(payload["id"]) or "unknown"
    event_type = f"{x_wc_webhook_resource}.{x_wc_webhook_event}"
    payload_hash = hashlib.sha256(raw).hexdigest()

    existing = await db.scalar(
        select(SyncEvent).where(
            SyncEvent.store_id == 1,
            SyncEvent.delivery_id == delivery_id,
            SyncEvent.payload_hash == payload_hash,
        )
    )
    if existing:
        return {"status": "duplicate"}

    sync_event = SyncEvent(
        store_id=1,
        delivery_id=delivery_id,
        event_type=event_type,
        payload_hash=payload_hash,
        status="processing",
        attempts=1,
    )
    db.add(sync_event)
    await db.flush()

    try:
        if x_wc_webhook_resource == "order" or "order" in event_type:
            await upsert_order(db, payload)
        elif x_wc_webhook_resource == "customer" or "customer" in event_type:
            await upsert_customer(db, payload)
        sync_event.status = "processed"
        sync_event.processed_at = datetime.utcnow()
    except Exception as exc:
        sync_event.status = "failed"
        sync_event.error = str(exc)
    await db.commit()
    return {"status": sync_event.status}


async def upsert_customer(db: AsyncSession, payload: dict) -> Customer:
    woo_id = int(payload["id"])
    modified = parse_datetime(payload.get("date_modified"))
    record = await db.scalar(
        select(Customer).where(Customer.store_id == 1, Customer.woo_customer_id == woo_id)
    )
    if record and record.woo_modified_at and modified and modified < record.woo_modified_at:
        return record
    billing = payload.get("billing") or {}
    if not record:
        record = Customer(store_id=1, woo_customer_id=woo_id)
        db.add(record)
    record.email = payload.get("email") or billing.get("email")
    record.name = f"{payload.get('first_name') or billing.get('first_name', '')} {payload.get('last_name') or billing.get('last_name', '')}".strip()
    record.phone = billing.get("phone")
    record.woo_modified_at = modified
    record.deleted_at = None
    return record


async def upsert_order(db: AsyncSession, payload: dict) -> Order:
    woo_id = int(payload["id"])
    modified = parse_datetime(payload.get("date_modified"))
    record = await db.scalar(select(Order).where(Order.store_id == 1, Order.woo_order_id == woo_id))
    if record and record.woo_modified_at and modified and modified < record.woo_modified_at:
        return record
    woo_status = payload.get("status", "")
    customer_payload_id = int(payload.get("customer_id") or 0)
    customer = None
    if customer_payload_id:
        customer = await db.scalar(
            select(Customer).where(Customer.store_id == 1, Customer.woo_customer_id == customer_payload_id)
        )
    if not record:
        record = Order(store_id=1, woo_order_id=woo_id)
        db.add(record)
    record.customer_id = customer.id if customer else None
    record.woo_status = woo_status
    record.crm_status = map_woo_status(woo_status)
    record.total = __import__("app.woocommerce", fromlist=["money"]).money(payload.get("total"))
    record.currency = payload.get("currency", "USD")
    record.tracking_info = first_tracking(payload)
    record.woo_modified_at = modified
    record.deleted_at = None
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
    record.approved_content_hash = hashlib.sha256((record.subject + "\n" + record.body).encode()).hexdigest()
    await db.commit()
    await db.refresh(record)
    return record


@app.post("/api/communications/draft", response_model=CommunicationOut)
async def draft_communication(
    customer_id: int,
    order_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(current_user),
):
    customer = await db.scalar(
        select(Customer).where(
            Customer.store_id == user.store_id,
            Customer.id == customer_id,
        )
    )
    if not customer:
        raise HTTPException(404, "Customer not found")

    order = None
    if order_id:
        order = await db.scalar(
            select(Order).where(
                Order.store_id == user.store_id,
                Order.id == order_id,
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
