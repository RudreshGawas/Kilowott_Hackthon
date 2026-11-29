import json

from redis.asyncio import Redis

from app.config import settings


WEBHOOK_STREAM = "woocommerce:webhooks"
WEBHOOK_GROUP = "webhook-processors"


def create_redis_client() -> Redis:
    return Redis.from_url(settings.redis_url, decode_responses=True)


async def enqueue_webhook_event(
    redis: Redis,
    *,
    store_id: int,
    delivery_id: str,
    event_type: str,
    payload_hash: str,
    payload: dict,
) -> str:
    message_id = await redis.xadd(
        WEBHOOK_STREAM,
        {
            "store_id": str(store_id),
            "delivery_id": delivery_id,
            "event_type": event_type,
            "payload_hash": payload_hash,
            "payload": json.dumps(payload, separators=(",", ":")),
        },
    )
    return str(message_id)
