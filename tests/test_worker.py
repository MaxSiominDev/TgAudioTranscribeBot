import importlib.util
import logging
import pathlib
from typing import Any

import pytest

from voice_transcript import worker


class FakeService:
    def __init__(self) -> None:
        self.updates: list[dict[str, Any]] = []

    def handle(self, update: dict[str, Any]) -> None:
        self.updates.append(update)


def set_required_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "token")
    monkeypatch.setenv("OPENAI_API_KEY", "key")
    monkeypatch.setenv("ALLOWED_USER_IDS", "42")


def test_processes_update_from_event(
    monkeypatch: pytest.MonkeyPatch, voice_update: dict[str, Any]
) -> None:
    set_required_env(monkeypatch)
    service = FakeService()
    monkeypatch.setattr(worker, "_build_service", lambda config: service)

    worker.handle_worker_event({"update": voice_update}, None)

    assert service.updates == [voice_update]


def test_ignores_event_without_update(monkeypatch: pytest.MonkeyPatch) -> None:
    set_required_env(monkeypatch)
    service = FakeService()
    monkeypatch.setattr(worker, "_build_service", lambda config: service)

    worker.handle_worker_event({}, None)

    assert service.updates == []


def test_ignores_non_dict_update(monkeypatch: pytest.MonkeyPatch) -> None:
    set_required_env(monkeypatch)
    service = FakeService()
    monkeypatch.setattr(worker, "_build_service", lambda config: service)

    worker.handle_worker_event({"update": [1, 2]}, None)

    assert service.updates == []


def test_config_error_is_logged_not_raised(
    monkeypatch: pytest.MonkeyPatch,
    voice_update: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "key")
    monkeypatch.setenv("ALLOWED_USER_IDS", "42")
    called = []
    monkeypatch.setattr(worker, "_build_service", lambda config: called.append(config))

    with caplog.at_level(logging.ERROR):
        worker.handle_worker_event({"update": voice_update}, None)

    assert called == []
    assert "Bot configuration is invalid" in caplog.text


def test_unexpected_error_is_logged_not_raised(
    monkeypatch: pytest.MonkeyPatch,
    voice_update: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
) -> None:
    set_required_env(monkeypatch)

    class BrokenService:
        def handle(self, update: dict[str, Any]) -> None:
            raise RuntimeError("boom")

    monkeypatch.setattr(worker, "_build_service", lambda config: BrokenService())

    with caplog.at_level(logging.ERROR):
        worker.handle_worker_event({"update": voice_update}, None)

    assert "Unhandled error while processing update" in caplog.text


def test_empty_model_falls_back_to_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "token")
    monkeypatch.setenv("OPENAI_API_KEY", "key")
    monkeypatch.setenv("ALLOWED_USER_IDS", "42")
    monkeypatch.setenv("TRANSCRIBE_MODEL", "  ")

    config = worker.WorkerConfig.from_env()

    assert config.transcribe_model == "gpt-transcribe"


@pytest.mark.parametrize(
    ("path", "module_name"),
    [
        ("functions/webhook/__main__.py", "webhook_main"),
        ("functions/transcribe/__main__.py", "transcribe_main"),
    ],
)
def test_entrypoint_shims_expose_main(path: str, module_name: str) -> None:
    root = pathlib.Path(__file__).parent.parent
    spec = importlib.util.spec_from_file_location(module_name, root / path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert callable(module.main)
