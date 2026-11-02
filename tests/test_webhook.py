import base64
import json
import logging
from dataclasses import dataclass
from typing import Any

import pytest
import requests
import responses

from voice_transcript import webhook

DO_API_URL = "https://api.host/api/v1/namespaces/ns-1/actions/bot/transcribe?blocking=false"
SECRET = "webhook-secret"


@dataclass
class FakeContext:
    namespace: str = "ns-1"
    api_host: str = "api.host"


def raw_event(
    body: str | None = json.dumps({"update_id": 1}),
    secret: str | None = SECRET,
    method: str = "POST",
    base64_encoded: bool = False,
) -> dict[str, Any]:
    http: dict[str, Any] = {"method": method, "headers": {}}
    if body is not None:
        if base64_encoded:
            http["body"] = base64.b64encode(body.encode("utf-8")).decode("ascii")
            http["isBase64Encoded"] = True
        else:
            http["body"] = body
            http["isBase64Encoded"] = False
    if secret is not None:
        http["headers"]["X-Telegram-Bot-Api-Secret-Token"] = secret
    return {"http": http}


def set_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", SECRET)
    monkeypatch.setenv("DO_API_KEY_ID", "key-id")
    monkeypatch.setenv("DO_API_SECRET", "key-secret")


@responses.activate
def test_accepts_valid_webhook(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)
    responses.post(DO_API_URL, json={"activationId": "act-1"})

    response = webhook.handle_webhook(raw_event(), FakeContext())

    assert response == {"statusCode": 200, "body": "Accepted"}
    request = responses.calls[0].request
    assert request.headers["Authorization"].startswith("Basic ")
    assert json.loads(request.body) == {"update": {"update_id": 1}}


@responses.activate
def test_accepts_api_host_with_scheme(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)
    responses.post(DO_API_URL, json={"activationId": "act-1"})

    context = FakeContext(api_host="https://api.host")
    response = webhook.handle_webhook(raw_event(), context)

    assert response["statusCode"] == 200


@responses.activate
def test_accepts_base64_body(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)
    responses.post(DO_API_URL, json={"activationId": "act-1"})

    response = webhook.handle_webhook(raw_event(base64_encoded=True), FakeContext())

    assert response["statusCode"] == 200
    assert json.loads(responses.calls[0].request.body) == {"update": {"update_id": 1}}


def test_rejects_wrong_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)

    response = webhook.handle_webhook(raw_event(secret="wrong"), FakeContext())

    assert response == {"statusCode": 401, "body": "Unauthorized"}


def test_rejects_missing_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)

    response = webhook.handle_webhook(raw_event(secret=None), FakeContext())

    assert response["statusCode"] == 401


def test_rejects_missing_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TELEGRAM_WEBHOOK_SECRET", raising=False)
    monkeypatch.setenv("DO_API_KEY_ID", "key-id")
    monkeypatch.setenv("DO_API_SECRET", "key-secret")

    response = webhook.handle_webhook(raw_event(), FakeContext())

    assert response["statusCode"] == 500


def test_rejects_get_method(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)

    response = webhook.handle_webhook(raw_event(method="GET"), FakeContext())

    assert response["statusCode"] == 405


def test_rejects_missing_http_block(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)

    response = webhook.handle_webhook({}, FakeContext())

    assert response["statusCode"] == 400


def test_rejects_invalid_json(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)

    response = webhook.handle_webhook(raw_event(body="not json"), FakeContext())

    assert response["statusCode"] == 400


def test_rejects_non_object_body(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)

    response = webhook.handle_webhook(raw_event(body="[1, 2]"), FakeContext())

    assert response["statusCode"] == 400


def test_rejects_missing_body(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)

    response = webhook.handle_webhook(raw_event(body=None), FakeContext())

    assert response["statusCode"] == 400


@responses.activate
def test_worker_invocation_failure_returns_500(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    set_env(monkeypatch)
    responses.post(DO_API_URL, status=403)

    with caplog.at_level(logging.ERROR):
        response = webhook.handle_webhook(raw_event(), FakeContext())

    assert response["statusCode"] == 500
    assert "transcribe worker" in caplog.text


@responses.activate
def test_worker_invocation_network_failure_returns_500(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)
    responses.post(DO_API_URL, body=requests.ConnectionError("boom"))

    response = webhook.handle_webhook(raw_event(), FakeContext())

    assert response["statusCode"] == 500


@responses.activate
def test_invocation_error_does_not_leak_credentials(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    set_env(monkeypatch)
    responses.post(DO_API_URL, status=403)

    with caplog.at_level(logging.DEBUG):
        webhook.handle_webhook(raw_event(), FakeContext())

    assert "key-secret" not in caplog.text
    assert "key-id" not in caplog.text


def test_missing_do_api_key_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", SECRET)
    monkeypatch.delenv("DO_API_KEY_ID", raising=False)
    monkeypatch.setenv("DO_API_SECRET", "key-secret")

    response = webhook.handle_webhook(raw_event(), FakeContext())

    assert response["statusCode"] == 500


def test_non_ascii_secret_header_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    set_env(monkeypatch)

    response = webhook.handle_webhook(raw_event(secret="секрет"), FakeContext())

    assert response == {"statusCode": 401, "body": "Unauthorized"}
