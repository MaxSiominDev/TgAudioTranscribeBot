import os
from collections.abc import Mapping
from dataclasses import dataclass

from voice_transcript.errors import ConfigError

DEFAULT_MODEL = "gpt-transcribe"


@dataclass(frozen=True)
class WorkerConfig:
    telegram_bot_token: str
    openai_api_key: str
    allowed_user_ids: frozenset[int]
    transcribe_model: str

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "WorkerConfig":
        env = os.environ if environ is None else environ
        return cls(
            telegram_bot_token=_required(env, "TELEGRAM_BOT_TOKEN"),
            openai_api_key=_required(env, "OPENAI_API_KEY"),
            allowed_user_ids=_parse_user_ids(_required(env, "ALLOWED_USER_IDS")),
            transcribe_model=env.get("TRANSCRIBE_MODEL", "").strip() or DEFAULT_MODEL,
        )


@dataclass(frozen=True)
class WebhookConfig:
    telegram_webhook_secret: str
    do_api_key_id: str
    do_api_secret: str

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "WebhookConfig":
        env = os.environ if environ is None else environ
        return cls(
            telegram_webhook_secret=_required(env, "TELEGRAM_WEBHOOK_SECRET"),
            do_api_key_id=_required(env, "DO_API_KEY_ID"),
            do_api_secret=_required(env, "DO_API_SECRET"),
        )


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value:
        raise ConfigError(f"{name} must be set")
    return value


def _parse_user_ids(value: str) -> frozenset[int]:
    ids: set[int] = set()
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            user_id = int(part)
        except ValueError as exc:
            raise ConfigError(f"ALLOWED_USER_IDS contains a non-numeric value: {part}") from exc
        if user_id <= 0:
            raise ConfigError(f"ALLOWED_USER_IDS contains a non-positive value: {part}")
        ids.add(user_id)
    if not ids:
        raise ConfigError("ALLOWED_USER_IDS must contain at least one user id")
    return frozenset(ids)
