import base64
import hashlib
import hmac
import json

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database import Base, get_db
from app.main import app, process_webhook_event
from app.models import AgentRun, Communication, Customer, Order, Store


@pytest.mark.asyncio
async def test_order_webhook_creates_one_draft_and_ignores_stale_updates(
    tmp_path,
    monkeypatch,
):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'webhook.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def no_gemini(**_):
        return None

    monkeypatch.setattr("app.main.draft_with_gemini", no_gemini)
    try:
        async with sessions() as db:
            db.add(Store(id=1, name="Test store", base_url=""))
            await db.commit()

            first_payload = {
                "id": 501,
                "customer_id": 41,
                "status": "processing",
                "total": "125.00",
                "currency": "USD",
                "date_modified_gmt": "2026-11-28T12:00:00",
                "billing": {
                    "first_name": "Ravi",
                    "last_name": "Patel",
                    "email": "ravi@example.test",
                    "phone": "555-0100",
                },
            }
            first_hash = hashlib.sha256(
                json.dumps(first_payload, sort_keys=True).encode()
            ).hexdigest()
            result = await process_webhook_event(
                db,
                store_id=1,
                delivery_id="delivery-1",
                event_type="order.created",
                payload_hash=first_hash,
                payload=first_payload,
            )
            assert result == "processed"

            order = await db.scalar(select(Order).where(Order.woo_order_id == 501))
            customer = await db.scalar(
                select(Customer).where(Customer.woo_customer_id == 41)
            )
            communications = list(
                (await db.scalars(select(Communication))).all()
            )
            runs = list((await db.scalars(select(AgentRun))).all())
            assert order is not None
            assert order.crm_status == "confirmed"
            assert customer is not None
            assert order.customer_id == customer.id
            assert len(communications) == 1
            assert communications[0].status == "draft"
            assert communications[0].order_id == order.id
            assert "501" in communications[0].subject
            assert len(runs) == 1

            duplicate = await process_webhook_event(
                db,
                store_id=1,
                delivery_id="delivery-1",
                event_type="order.created",
                payload_hash=first_hash,
                payload=first_payload,
            )
            assert duplicate == "duplicate"
            assert len(list((await db.scalars(select(Communication))).all())) == 1

            unchanged_payload = {
                **first_payload,
                "date_modified_gmt": "2026-11-28T12:05:00",
            }
            unchanged_hash = hashlib.sha256(
                json.dumps(unchanged_payload, sort_keys=True).encode()
            ).hexdigest()
            unchanged = await process_webhook_event(
                db,
                store_id=1,
                delivery_id="delivery-2",
                event_type="order.updated",
                payload_hash=unchanged_hash,
                payload=unchanged_payload,
            )
            assert unchanged == "processed"
            assert len(list((await db.scalars(select(Communication))).all())) == 1

            updated_payload = {
                **first_payload,
                "status": "on-hold",
                "date_modified_gmt": "2026-11-28T12:10:00",
            }
            updated_hash = hashlib.sha256(
                json.dumps(updated_payload, sort_keys=True).encode()
            ).hexdigest()
            updated = await process_webhook_event(
                db,
                store_id=1,
                delivery_id="delivery-3",
                event_type="order.updated",
                payload_hash=updated_hash,
                payload=updated_payload,
            )
            assert updated == "processed"
            messages = list((await db.scalars(select(Communication))).all())
            assert len(messages) == 2
            assert {message.status for message in messages} == {"draft"}

            stale_payload = {
                **first_payload,
                "status": "completed",
                "date_modified_gmt": "2026-11-28T12:01:00",
            }
            stale_hash = hashlib.sha256(
                json.dumps(stale_payload, sort_keys=True).encode()
            ).hexdigest()
            stale = await process_webhook_event(
                db,
                store_id=1,
                delivery_id="delivery-4",
                event_type="order.updated",
                payload_hash=stale_hash,
                payload=stale_payload,
            )
            assert stale == "stale"
            await db.refresh(order)
            assert order.woo_status == "on-hold"
            assert len(list((await db.scalars(select(Communication))).all())) == 2
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_woocommerce_route_verifies_signature_and_queues_order(
    tmp_path,
    monkeypatch,
):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'route.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db():
        async with sessions() as db:
            yield db

    enqueued = []

    async def fake_enqueue(redis, **event):
        assert redis is app.state.redis
        enqueued.append(event)
        return "1720000000000-0"

    monkeypatch.setattr("app.woocommerce.settings.woo_webhook_secret", "test-secret")
    monkeypatch.setattr("app.main.enqueue_webhook_event", fake_enqueue)
    app.dependency_overrides[get_db] = override_get_db
    app.state.redis = object()
    try:
        async with sessions() as db:
            db.add(Store(id=1, name="Test store", base_url=""))
            await db.commit()

        payload = {
            "id": 502,
            "customer_id": 42,
            "status": "processing",
            "total": "49.99",
            "currency": "USD",
            "billing": {
                "first_name": "Ari",
                "email": "ari@example.test",
            },
        }
        body = json.dumps(payload).encode()
        signature = base64.b64encode(
            hmac.new(b"test-secret", body, hashlib.sha256).digest()
        ).decode("ascii")
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/webhooks/woocommerce",
                content=body,
                headers={
                    "X-WC-Webhook-Resource": "order",
                    "X-WC-Webhook-Event": "created",
                    "X-WC-Webhook-Delivery-ID": "route-delivery-1",
                    "X-WC-Webhook-Signature": signature,
                },
            )
            assert response.status_code == 200
            assert response.json() == {
                "status": "queued",
                "queue_id": "1720000000000-0",
            }
            assert len(enqueued) == 1
            assert enqueued[0]["store_id"] == 1
            assert enqueued[0]["event_type"] == "order.created"

            invalid_signature = await client.post(
                "/api/webhooks/woocommerce",
                content=body,
                headers={
                    "X-WC-Webhook-Resource": "order",
                    "X-WC-Webhook-Event": "created",
                    "X-WC-Webhook-Signature": "invalid",
                },
            )
            assert invalid_signature.status_code == 401

    finally:
        app.dependency_overrides.pop(get_db, None)
        del app.state.redis
        await engine.dispose()
