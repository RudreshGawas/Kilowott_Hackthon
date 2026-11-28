import hashlib
import hmac
import pytest

from app.gemini import CommunicationDraft
from app.woocommerce import map_woo_status, verify_webhook


def test_status_mapping():
    assert map_woo_status("on-hold") == "on_hold"
    assert map_woo_status("completed") == "delivered"


def test_webhook_signature(monkeypatch):
    monkeypatch.setattr("app.woocommerce.settings.woo_webhook_secret", "test-secret")
    body = b'{"id":123}'
    signature = "sha256=" + hmac.new(b"test-secret", body, hashlib.sha256).hexdigest()
    assert verify_webhook(body, signature)
    assert not verify_webhook(body, "sha256=invalid")


def test_gemini_draft_schema():
    draft = CommunicationDraft.model_validate({
        "subject": "Order update",
        "body": "Hi Maya,\n\nYour order is processing.",
        "tone": "friendly",
    })
    assert draft.subject == "Order update"
