import pytest

from voice_transcript.config import DEFAULT_MODEL, WebhookConfig, WorkerConfig
from voice_transcript.errors import ConfigError

BASE_ENV = {
    "TELEGRAM_BOT_TOKEN": "token",
    "OPENAI_API_KEY": "key",
    "ALLOWED_USER_IDS": "1, 2,2",
}


def test_loads_valid_config() -> None:
    config = WorkerConfig.from_env(BASE_ENV)

    assert config.telegram_bot_token == "token"
    assert config.openai_api_key == "key"
    assert config.allowed_user_ids == frozenset({1, 2})
    assert config.transcribe_model == DEFAULT_MODEL


def test_loads_custom_model() -> None:
    config = WorkerConfig.from_env({**BASE_ENV, "TRANSCRIBE_MODEL": "gpt-4o-mini-transcribe"})

    assert config.transcribe_model == "gpt-4o-mini-transcribe"


def test_empty_model_falls_back_to_default() -> None:
    config = WorkerConfig.from_env({**BASE_ENV, "TRANSCRIBE_MODEL": "  "})

    assert config.transcribe_model == DEFAULT_MODEL


@pytest.mark.parametrize("name", ["TELEGRAM_BOT_TOKEN", "OPENAI_API_KEY", "ALLOWED_USER_IDS"])
def test_rejects_missing_required_value(name: str) -> None:
    env = {key: value for key, value in BASE_ENV.items() if key != name}

    with pytest.raises(ConfigError, match=name):
        WorkerConfig.from_env(env)


def test_rejects_non_numeric_user_id() -> None:
    with pytest.raises(ConfigError, match="non-numeric"):
        WorkerConfig.from_env({**BASE_ENV, "ALLOWED_USER_IDS": "1,abc"})


def test_rejects_non_positive_user_id() -> None:
    with pytest.raises(ConfigError, match="non-positive"):
        WorkerConfig.from_env({**BASE_ENV, "ALLOWED_USER_IDS": "1,0"})


def test_rejects_empty_user_list() -> None:
    with pytest.raises(ConfigError, match="at least one"):
        WorkerConfig.from_env({**BASE_ENV, "ALLOWED_USER_IDS": " , "})


WEBHOOK_ENV = {
    "TELEGRAM_WEBHOOK_SECRET": "secret",
    "DO_API_KEY_ID": "key-id",
    "DO_API_SECRET": "key-secret",
}


def test_loads_valid_webhook_config() -> None:
    config = WebhookConfig.from_env(WEBHOOK_ENV)

    assert config == WebhookConfig(
        telegram_webhook_secret="secret",
        do_api_key_id="key-id",
        do_api_secret="key-secret",
    )


@pytest.mark.parametrize("name", ["TELEGRAM_WEBHOOK_SECRET", "DO_API_KEY_ID", "DO_API_SECRET"])
def test_rejects_missing_webhook_value(name: str) -> None:
    env = {key: value for key, value in WEBHOOK_ENV.items() if key != name}

    with pytest.raises(ConfigError, match=name):
        WebhookConfig.from_env(env)
