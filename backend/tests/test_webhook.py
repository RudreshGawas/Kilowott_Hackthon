import base64
import hashlib
import hmac

import httpx
import pytest

from app.gemini import CommunicationDraft
from app.woocommerce import (
    WooCommerceConnectionError,
    check_woocommerce_connection,
    map_woo_status,
    verify_webhook,
)


def test_status_mapping():
    assert map_woo_status("on-hold") == "on_hold"
    assert map_woo_status("completed") == "delivered"


def test_webhook_signature(monkeypatch):
    monkeypatch.setattr("app.woocommerce.settings.woo_webhook_secret", "test-secret")
    body = b'{"id":123}'
    signature = base64.b64encode(
        hmac.new(b"test-secret", body, hashlib.sha256).digest()
    ).decode("ascii")
    assert verify_webhook(body, signature)
    assert not verify_webhook(body, "invalid")


def test_gemini_draft_schema():
    draft = CommunicationDraft.model_validate({
        "subject": "Order update",
        "body": "Hi Maya,\n\nYour order is processing.",
        "tone": "friendly",
    })
    assert draft.subject == "Order update"


@pytest.mark.asyncio
async def test_woocommerce_connection_uses_https_and_basic_auth(monkeypatch):
    class MockAsyncClient:
        def __init__(self, *, timeout, follow_redirects):
            assert timeout == 10.0
            assert not follow_redirects

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def get(self, url, *, auth, headers):
            assert url == "https://shop.example/wp-json/wc/v3/system_status"
            assert auth == ("ck_test", "cs_test")
            assert headers is None
            return httpx.Response(
                200,
                json={"environment": {"site_url": "https://shop.example"}},
                request=httpx.Request("GET", url),
            )

    monkeypatch.setattr("app.woocommerce.httpx.AsyncClient", MockAsyncClient)

    await check_woocommerce_connection(
        "https://shop.example/",
        "ck_test",
        "cs_test",
    )


@pytest.mark.asyncio
async def test_woocommerce_connection_rejects_non_https_url():
    with pytest.raises(WooCommerceConnectionError, match="HTTPS"):
        await check_woocommerce_connection(
            "http://shop.example",
            "ck_test",
            "cs_test",
        )


@pytest.mark.asyncio
async def test_local_http_is_allowed_only_for_the_local_docker_gateway(monkeypatch):
    class MockAsyncClient:
        def __init__(self, *, timeout, follow_redirects):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def get(self, url, *, auth, headers, params):
            assert url == "http://host.docker.internal:8080/wp-json/wc/v3/system_status"
            assert auth is None
            assert headers == {"Host": "localhost:8080"}
            assert params["oauth_consumer_key"] == "ck_test"
            assert params["oauth_signature_method"] == "HMAC-SHA256"
            assert params["oauth_timestamp"] == "1700000000"
            assert params["oauth_nonce"] == "0123456789abcdef0123456789abcdef"
            assert params["oauth_version"] == "1.0"
            assert params["oauth_signature"] == (
                "signature-will-be-filled-after-validation"
            )
            return httpx.Response(
                200,
                request=httpx.Request("GET", url),
            )

    monkeypatch.setattr("app.woocommerce.settings.woo_allow_insecure_http", True)
    monkeypatch.setattr(
        "app.woocommerce.secrets.token_hex",
        lambda _: "0123456789abcdef0123456789abcdef",
    )
    monkeypatch.setattr("app.woocommerce.time.time", lambda: 1700000000)
    monkeypatch.setattr("app.woocommerce.httpx.AsyncClient", MockAsyncClient)

    await check_woocommerce_connection(
        "http://host.docker.internal:8080",
        "ck_test",
        "cs_test",
    )

    with pytest.raises(WooCommerceConnectionError, match="HTTPS"):
        await check_woocommerce_connection(
            "http://untrusted.example",
            "ck_test",
            "cs_test",
        )
