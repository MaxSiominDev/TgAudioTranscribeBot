import base64
import hmac
import json
import logging
from typing import Any

from voice_transcript.config import WebhookConfig
from voice_transcript.errors import ConfigError
from voice_transcript.invoker import WorkerInvokeError, WorkerInvoker

logger = logging.getLogger(__name__)

SECRET_HEADER = "x-telegram-bot-api-secret-token"


class WebhookResponse:
    def __init__(self, status_code: int, body: str) -> None:
        self.status_code = status_code
        self.body = body

    def to_dict(self) -> dict[str, Any]:
        return {"statusCode": self.status_code, "body": self.body}


def handle_webhook(event: dict[str, Any], context: Any) -> dict[str, Any]:
    http = event.get("http")
    if not isinstance(http, dict):
        logger.warning("Webhook event has no http block")
        return WebhookResponse(400, "Bad Request").to_dict()

    method = http.get("method")
    if method != "POST":
        return WebhookResponse(405, "Method Not Allowed").to_dict()

    try:
        config = WebhookConfig.from_env()
    except ConfigError:
        logger.exception("Webhook configuration is invalid")
        return WebhookResponse(500, "Internal Server Error").to_dict()

    secret = _header(http, SECRET_HEADER)
    if secret is None or not hmac.compare_digest(
        secret.encode("utf-8"), config.telegram_webhook_secret.encode("utf-8")
    ):
        logger.warning("Webhook request with an invalid secret token rejected")
        return WebhookResponse(401, "Unauthorized").to_dict()

    update = _parse_body(http)
    if update is None:
        return WebhookResponse(400, "Bad Request").to_dict()

    invoker = WorkerInvoker(config.do_api_key_id, config.do_api_secret)
    try:
        invoker.invoke(context, {"update": update})
    except WorkerInvokeError as exc:
        logger.error("Could not invoke the transcribe worker: %s", exc)
        return WebhookResponse(500, "Internal Server Error").to_dict()

    return WebhookResponse(200, "Accepted").to_dict()


def _header(http: dict[str, Any], name: str) -> str | None:
    headers = http.get("headers")
    if not isinstance(headers, dict):
        return None
    value = headers.get(name)
    if value is None:
        for key, header_value in headers.items():
            if isinstance(key, str) and key.lower() == name:
                value = header_value
                break
    return value if isinstance(value, str) else None


def _parse_body(http: dict[str, Any]) -> dict[str, Any] | None:
    body = http.get("body")
    if not isinstance(body, str):
        logger.warning("Webhook request body is missing")
        return None
    if http.get("isBase64Encoded"):
        try:
            body = base64.b64decode(body).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            logger.warning("Webhook request body is not valid base64 UTF-8")
            return None
    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        logger.warning("Webhook request body is not valid JSON")
        return None
    if not isinstance(parsed, dict):
        logger.warning("Webhook request body is not a JSON object")
        return None
    return parsed
