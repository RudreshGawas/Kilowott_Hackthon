import json

import pytest
from sqlalchemy.exc import OperationalError

from app.webhook_queue import WEBHOOK_STREAM, enqueue_webhook_event
from app.worker import process_message, read_messages


@pytest.mark.asyncio
async def test_enqueue_stores_event_in_redis_stream():
    class FakeRedis:
        async def xadd(self, stream, fields):
            assert stream == WEBHOOK_STREAM
            assert fields["store_id"] == "1"
            assert fields["event_type"] == "order.updated"
            assert json.loads(fields["payload"]) == {"id": 42}
            return "1-0"

    message_id = await enqueue_webhook_event(
        FakeRedis(),
        store_id=1,
        delivery_id="delivery-1",
        event_type="order.updated",
        payload_hash="hash",
        payload={"id": 42},
    )

    assert message_id == "1-0"


@pytest.mark.asyncio
async def test_read_messages_reclaims_pending_before_reading_new_messages():
    class FakeRedis:
        async def xautoclaim(self, *args, **kwargs):
            assert kwargs["start_id"] == "0-0"
            return "0-0", [("1-0", {"payload": "{}"})], []

        async def xreadgroup(self, *args, **kwargs):
            pytest.fail("New messages should not be read before pending messages")

    messages, cursor = await read_messages(FakeRedis(), "worker-1", "0-0")

    assert messages == [("1-0", {"payload": "{}"})]
    assert cursor == "0-0"


@pytest.mark.asyncio
async def test_worker_acknowledges_and_deletes_successful_messages(monkeypatch):
    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

    class FakeRedis:
        def __init__(self):
            self.acked = []
            self.deleted = []

        async def xack(self, stream, group, message_id):
            self.acked.append((stream, group, message_id))

        async def xdel(self, stream, message_id):
            self.deleted.append((stream, message_id))

    processed = []

    async def fake_process(db, **event):
        processed.append(event)

    monkeypatch.setattr("app.worker.SessionLocal", FakeSession)
    monkeypatch.setattr("app.worker.process_webhook_event", fake_process)
    redis = FakeRedis()
    fields = {
        "store_id": "1",
        "delivery_id": "delivery-1",
        "event_type": "order.created",
        "payload_hash": "hash",
        "payload": '{"id":42}',
    }

    success = await process_message(redis, "1-0", fields)

    assert success
    assert processed[0]["payload"] == {"id": 42}
    assert redis.acked == [(WEBHOOK_STREAM, "webhook-processors", "1-0")]
    assert redis.deleted == [(WEBHOOK_STREAM, "1-0")]


@pytest.mark.asyncio
async def test_worker_leaves_failed_messages_pending(monkeypatch):
    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

    class FakeRedis:
        def __init__(self):
            self.acked = []
            self.deleted = []

        async def xack(self, *args):
            self.acked.append(args)

        async def xdel(self, *args):
            self.deleted.append(args)

    async def fail_process(*_, **__):
        raise OperationalError("process", {}, Exception("database unavailable"))

    monkeypatch.setattr("app.worker.SessionLocal", FakeSession)
    monkeypatch.setattr("app.worker.process_webhook_event", fail_process)
    redis = FakeRedis()

    success = await process_message(
        redis,
        "1-0",
        {
            "store_id": "1",
            "delivery_id": "delivery-1",
            "event_type": "order.created",
            "payload_hash": "hash",
            "payload": '{"id":42}',
        },
    )

    assert not success
    assert redis.acked == []
    assert redis.deleted == []
