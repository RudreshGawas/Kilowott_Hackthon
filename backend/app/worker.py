import asyncio
import json
import logging
import socket
import uuid
from datetime import datetime, time, timezone, timedelta

from redis.asyncio import Redis
from redis.exceptions import ResponseError
from sqlalchemy.exc import SQLAlchemyError

from app.database import SessionLocal
from app.main import process_webhook_event
from app.webhook_queue import WEBHOOK_GROUP, WEBHOOK_STREAM, create_redis_client
from app.analytics import run_daily_orchestrator
from app.models import Store
from sqlalchemy import select


logger = logging.getLogger("woo_webhook_worker")
CLAIM_IDLE_MS = 120_000
BATCH_SIZE = 10

# Daily orchestrator runs at 2 AM UTC by default
DAILY_ORCHESTRATOR_HOUR = 2
DAILY_ORCHESTRATOR_MINUTE = 0


async def ensure_consumer_group(redis: Redis) -> None:
    try:
        await redis.xgroup_create(
            WEBHOOK_STREAM,
            WEBHOOK_GROUP,
            id="0-0",
            mkstream=True,
        )
    except ResponseError as error:
        if "BUSYGROUP" not in str(error):
            raise


async def read_messages(
    redis: Redis,
    consumer: str,
    claim_cursor: str,
) -> tuple[list[tuple[str, dict[str, str]]], str]:
    reclaimed = await redis.xautoclaim(
        WEBHOOK_STREAM,
        WEBHOOK_GROUP,
        consumer,
        min_idle_time=CLAIM_IDLE_MS,
        start_id=claim_cursor,
        count=BATCH_SIZE,
    )
    next_cursor, pending_messages = reclaimed[0], reclaimed[1]
    if pending_messages:
        return pending_messages, next_cursor

    batches = await redis.xreadgroup(
        WEBHOOK_GROUP,
        consumer,
        {WEBHOOK_STREAM: ">"},
        count=BATCH_SIZE,
        block=5_000,
    )
    if not batches:
        return [], next_cursor
    return batches[0][1], next_cursor


async def process_message(
    redis: Redis,
    message_id: str,
    fields: dict[str, str],
) -> bool:
    try:
        payload = json.loads(fields["payload"])
        async with SessionLocal() as db:
            try:
                await process_webhook_event(
                    db,
                    store_id=int(fields["store_id"]),
                    delivery_id=fields["delivery_id"],
                    event_type=fields["event_type"],
                    payload_hash=fields["payload_hash"],
                    payload=payload,
                )
            except Exception:
                if hasattr(db, "rollback"):
                    await db.rollback()
                raise
    except (
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
        SQLAlchemyError,
    ):
        logger.exception("Webhook event %s failed; leaving it pending for retry", message_id)
        return False

    await redis.xack(WEBHOOK_STREAM, WEBHOOK_GROUP, message_id)
    await redis.xdel(WEBHOOK_STREAM, message_id)
    return True


async def run_daily_orchestrator_job() -> None:
    """Run daily orchestrator for all stores."""
    async with SessionLocal() as db:
        from app.models import Store
        result = await db.execute(select(Store))
        stores = list(result.scalars())
        
        for store in stores:
            try:
                logger.info("Running daily orchestrator for store %d", store.id)
                await run_daily_orchestrator(db, store.id)
                logger.info("Daily orchestrator completed for store %d", store.id)
            except Exception as e:
                logger.exception("Daily orchestrator failed for store %d: %s", store.id, e)


async def schedule_daily_orchestrator() -> None:
    """Schedule daily orchestrator to run at configured time."""
    while True:
        now = datetime.now(timezone.utc)
        # Calculate next run time
        next_run = now.replace(
            hour=DAILY_ORCHESTRATOR_HOUR,
            minute=DAILY_ORCHESTRATOR_MINUTE,
            second=0,
            microsecond=0,
        )
        if next_run <= now:
            next_run += timedelta(days=1)
        
        wait_seconds = (next_run - now).total_seconds()
        logger.info("Daily orchestrator scheduled for %s (in %.0f seconds)", next_run.isoformat(), wait_seconds)
        
        await asyncio.sleep(wait_seconds)
        
        # Run the orchestrator
        await run_daily_orchestrator_job()


async def run_worker() -> None:
    redis = create_redis_client()
    consumer = f"{socket.gethostname()}-{uuid.uuid4().hex}"
    claim_cursor = "0-0"
    
    # Start daily orchestrator scheduler as background task
    orchestrator_task = asyncio.create_task(schedule_daily_orchestrator())
    
    try:
        await ensure_consumer_group(redis)
        logger.info("Webhook worker %s is ready", consumer)
        while True:
            messages, claim_cursor = await read_messages(
                redis,
                consumer,
                claim_cursor,
            )
            for message_id, fields in messages:
                await process_message(redis, message_id, fields)
    finally:
        orchestrator_task.cancel()
        try:
            await orchestrator_task
        except asyncio.CancelledError:
            pass
        await redis.aclose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_worker())
