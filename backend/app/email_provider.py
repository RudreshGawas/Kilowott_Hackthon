import httpx


class EmailProviderError(Exception):
    pass


async def send_with_resend(
    *,
    api_key: str,
    from_email: str,
    to_email: str,
    subject: str,
    body: str,
    idempotency_key: str,
) -> str:
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Idempotency-Key": idempotency_key,
                },
                json={
                    "from": from_email,
                    "to": [to_email],
                    "subject": subject,
                    "text": body,
                },
            )
            response.raise_for_status()
            result = response.json()
    except httpx.HTTPStatusError as error:
        raise EmailProviderError(
            f"Resend rejected the email (HTTP {error.response.status_code})."
        ) from error
    except httpx.RequestError as error:
        raise EmailProviderError("Could not reach the Resend email service.") from error
    except ValueError as error:
        raise EmailProviderError("Resend returned an invalid response.") from error

    message_id = result.get("id") if isinstance(result, dict) else None
    if not isinstance(message_id, str) or not message_id:
        raise EmailProviderError("Resend response did not contain a message ID.")
    return message_id
