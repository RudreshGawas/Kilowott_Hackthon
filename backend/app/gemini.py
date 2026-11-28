import json
from typing import Literal

import httpx
from pydantic import BaseModel, Field

from app.config import settings


class CommunicationDraft(BaseModel):
    subject: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=5000)
    tone: Literal["professional", "friendly", "apologetic"] = "friendly"


async def draft_with_gemini(
    *,
    customer_name: str,
    order_id: int | None,
    woo_order_id: int | None,
    woo_status: str | None,
    crm_status: str | None,
) -> CommunicationDraft | None:
    if not settings.gemini_api_key:
        return None

    order_context = (
        {
            "woo_order_id": woo_order_id,
            "woo_status": woo_status,
            "crm_status": crm_status,
        }
        if order_id
        else None
    )
    prompt = (
        "Draft a customer email for this WooCommerce CRM update. "
        "Use only the supplied facts. Do not invent delivery dates, refunds, "
        "discounts, tracking numbers, or actions that have not been stated.\n"
        f"Customer name: {customer_name or 'there'}\n"
        f"Order context: {json.dumps(order_context, ensure_ascii=False)}\n"
        "Return only a JSON object with subject, body, and tone."
    )
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
            "responseJsonSchema": {
                "type": "object",
                "properties": {
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                    "tone": {
                        "type": "string",
                        "enum": ["professional", "friendly", "apologetic"],
                    },
                },
                "required": ["subject", "body", "tone"],
            },
        },
    }

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                url,
                params={"key": settings.gemini_api_key},
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return CommunicationDraft.model_validate_json(text)
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        return None
