import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings
from app.database import Base, get_db
from app.email_provider import EmailProviderError, send_with_resend
from app.main import app, communication_content_hash, current_user
from app.models import AgentRun, Communication, Customer, Store, User


@pytest.mark.asyncio
async def test_resend_request_includes_text_and_idempotency_key(monkeypatch):
    class MockAsyncClient:
        def __init__(self, timeout):
            assert timeout == 20.0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def post(self, url, *, headers, json):
            assert url == "https://api.resend.com/emails"
            assert headers == {
                "Authorization": "Bearer test-key",
                "Idempotency-Key": "crm-1-2-hash",
            }
            assert json == {
                "from": "CRM <sender@example.test>",
                "to": ["customer@example.test"],
                "subject": "Order update",
                "text": "Your order is on its way.",
            }
            return httpx.Response(
                200,
                json={"id": "re_test_123"},
                request=httpx.Request("POST", url),
            )

    monkeypatch.setattr("app.email_provider.httpx.AsyncClient", MockAsyncClient)

    message_id = await send_with_resend(
        api_key="test-key",
        from_email="CRM <sender@example.test>",
        to_email="customer@example.test",
        subject="Order update",
        body="Your order is on its way.",
        idempotency_key="crm-1-2-hash",
    )

    assert message_id == "re_test_123"


@pytest.mark.asyncio
async def test_send_endpoint_requires_approval_and_marks_success_sent(
    tmp_path,
    monkeypatch,
):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'send.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db():
        async with sessions() as db:
            yield db

    async def override_user():
        return User(
            id=1,
            email="admin@example.test",
            role="admin",
            store_id=1,
        )

    send_calls = []

    async def fake_send(**kwargs):
        send_calls.append(kwargs)
        return "re_order_123"

    monkeypatch.setattr(settings, "resend_api_key", "test-key")
    monkeypatch.setattr(settings, "resend_test_mode", True)
    monkeypatch.setattr(settings, "resend_test_recipient", "resend-account@example.test")
    monkeypatch.setattr(settings, "email_from", "CRM <sender@example.test>")
    monkeypatch.setattr("app.main.send_with_resend", fake_send)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_user] = override_user
    try:
        async with sessions() as db:
            db.add(Store(id=1, name="Test store", base_url=""))
            customer = Customer(
                store_id=1,
                woo_customer_id=91,
                email="customer@example.test",
                name="Test Customer",
            )
            db.add(customer)
            await db.flush()
            draft = Communication(
                store_id=1,
                customer_id=customer.id,
                channel="email",
                subject="Order update",
                body="Your order is on its way.",
                status="approved",
                created_by="agent",
                approved_by="admin@example.test",
                idempotency_key="a" * 64,
            )
            draft.approved_content_hash = communication_content_hash(draft)
            db.add(draft)
            pending = Communication(
                store_id=1,
                customer_id=customer.id,
                channel="email",
                subject="Needs approval",
                body="Not ready to send.",
                status="draft",
                created_by="agent",
                idempotency_key="d" * 64,
            )
            db.add(pending)
            await db.commit()
            draft_id = draft.id
            pending_id = pending.id

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            unapproved = await client.post(
                f"/api/communications/{pending_id}/send"
            )
            assert unapproved.status_code == 409

            response = await client.post(
                f"/api/communications/{draft_id}/send"
            )
            assert response.status_code == 200
            assert response.json()["status"] == "sent"
            assert response.json()["sent_at"] is not None
            assert response.json()["test_mode"] is True
            assert response.json()["delivered_to"] == "resend-account@example.test"

            duplicate = await client.post(
                f"/api/communications/{draft_id}/send"
            )
            assert duplicate.status_code == 409

        assert len(send_calls) == 1
        assert send_calls[0]["to_email"] == "resend-account@example.test"
        assert send_calls[0]["idempotency_key"].startswith("crm-1-")
        async with sessions() as db:
            stored = await db.get(Communication, draft_id)
            assert stored is not None
            assert stored.status == "sent"
            runs = list((await db.scalars(select(AgentRun))).all())
            assert len(runs) == 1
            assert runs[0].status == "completed"
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_user, None)
        await engine.dispose()


@pytest.mark.asyncio
async def test_send_endpoint_clears_approval_if_content_changed(
    tmp_path,
    monkeypatch,
):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'tamper.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db():
        async with sessions() as db:
            yield db

    async def override_user():
        return User(id=1, email="admin@example.test", role="admin", store_id=1)

    async def should_not_send(**_):
        pytest.fail("Changed content must not be sent")

    monkeypatch.setattr(settings, "resend_api_key", "test-key")
    monkeypatch.setattr(settings, "resend_test_mode", True)
    monkeypatch.setattr(settings, "resend_test_recipient", "customer@example.test")
    monkeypatch.setattr(settings, "email_from", "CRM <sender@example.test>")
    monkeypatch.setattr("app.main.send_with_resend", should_not_send)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_user] = override_user
    try:
        async with sessions() as db:
            db.add(Store(id=1, name="Test store", base_url=""))
            customer = Customer(
                store_id=1,
                woo_customer_id=92,
                email="customer@example.test",
                name="Test Customer",
            )
            db.add(customer)
            await db.flush()
            draft = Communication(
                store_id=1,
                customer_id=customer.id,
                channel="email",
                subject="Changed after approval",
                body="Updated copy.",
                status="approved",
                created_by="agent",
                approved_by="admin@example.test",
                approved_content_hash="0" * 64,
                idempotency_key="b" * 64,
            )
            db.add(draft)
            await db.commit()
            draft_id = draft.id

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                f"/api/communications/{draft_id}/send"
            )
        assert response.status_code == 409
        assert "approve it again" in response.json()["detail"]

        async with sessions() as db:
            stored = await db.get(Communication, draft_id)
            assert stored is not None
            assert stored.status == "draft"
            assert stored.approved_content_hash is None
            assert stored.approved_by is None
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_user, None)
        await engine.dispose()


@pytest.mark.asyncio
async def test_send_failure_is_recorded_and_reported(tmp_path, monkeypatch):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'failure.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db():
        async with sessions() as db:
            yield db

    async def override_user():
        return User(id=1, email="admin@example.test", role="admin", store_id=1)

    async def fail_send(**_):
        raise EmailProviderError("Resend rejected the email (HTTP 400).")

    monkeypatch.setattr(settings, "resend_api_key", "test-key")
    monkeypatch.setattr(settings, "resend_test_mode", True)
    monkeypatch.setattr(settings, "resend_test_recipient", "customer@example.test")
    monkeypatch.setattr(settings, "email_from", "CRM <sender@example.test>")
    monkeypatch.setattr("app.main.send_with_resend", fail_send)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[current_user] = override_user
    try:
        async with sessions() as db:
            db.add(Store(id=1, name="Test store", base_url=""))
            customer = Customer(
                store_id=1,
                woo_customer_id=93,
                email="customer@example.test",
                name="Test Customer",
            )
            db.add(customer)
            await db.flush()
            draft = Communication(
                store_id=1,
                customer_id=customer.id,
                channel="email",
                subject="Order update",
                body="Test message.",
                status="approved",
                created_by="agent",
                approved_by="admin@example.test",
                idempotency_key="c" * 64,
            )
            draft.approved_content_hash = communication_content_hash(draft)
            db.add(draft)
            await db.commit()
            draft_id = draft.id

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                f"/api/communications/{draft_id}/send"
            )
        assert response.status_code == 502

        async with sessions() as db:
            stored = await db.get(Communication, draft_id)
            assert stored is not None
            assert stored.status == "failed"
            runs = list((await db.scalars(select(AgentRun))).all())
            assert len(runs) == 1
            assert runs[0].status == "failed"
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(current_user, None)
        await engine.dispose()
