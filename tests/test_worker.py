import importlib.util
import json
import logging
import pathlib
from email import policy
from email.parser import BytesParser
from io import BytesIO
from typing import Any

import av
import pytest
import responses

from voice_transcript import messages, worker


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


@pytest.fixture
def video_note_mp4() -> bytes:
    buffer = BytesIO()
    with av.open(buffer, mode="w", format="mp4") as container:
        video = container.add_stream("mpeg4", rate=24)
        video.width = video.height = 32
        audio = container.add_stream("aac", rate=48000)

        video_frame = av.VideoFrame(32, 32, "yuv420p")
        for plane in video_frame.planes:
            plane.update(bytes(plane.buffer_size))
        container.mux(video.encode(video_frame) + video.encode())

        audio_frame = av.AudioFrame(format="fltp", layout="stereo", samples=1024)
        audio_frame.sample_rate = 48000
        for plane in audio_frame.planes:
            plane.update(bytes(plane.buffer_size))
        container.mux(audio.encode(audio_frame) + audio.encode())
    return buffer.getvalue()


@pytest.mark.parametrize("forwarded", [False, True])
@responses.activate
def test_transcribes_video_note(
    monkeypatch: pytest.MonkeyPatch, video_note_update: dict, video_note_mp4: bytes, forwarded: bool
) -> None:
    set_required_env(monkeypatch)
    if forwarded:
        video_note_update["message"]["forward_origin"] = {"type": "user", "date": 1700000000}
    telegram = "https://api.telegram.org"
    responses.post(
        f"{telegram}/bottoken/sendMessage", json={"ok": True, "result": {"message_id": 500}}
    )
    responses.post(
        f"{telegram}/bottoken/getFile", json={"ok": True, "result": {"file_path": "video/file.mp4"}}
    )
    responses.get(f"{telegram}/file/bottoken/video/file.mp4", body=video_note_mp4)
    responses.post("https://api.openai.com/v1/audio/transcriptions", json={"text": "hello"})
    responses.post(f"{telegram}/bottoken/editMessageText", json={"ok": True})

    worker.handle_worker_event({"update": video_note_update}, None)

    placeholder, get_file, _, transcribe, reply = [call.request for call in responses.calls]
    assert json.loads(placeholder.body) == {
        "chat_id": 42,
        "reply_to_message_id": 10,
        "text": messages.TRANSCRIBING,
    }
    assert json.loads(get_file.body) == {"file_id": "video-note-1"}
    assert json.loads(reply.body) == {"chat_id": 42, "message_id": 500, "text": "hello"}

    headers = f"Content-Type: {transcribe.headers['Content-Type']}\r\n\r\n".encode()
    form = BytesParser(policy=policy.default).parsebytes(headers + transcribe.body)
    uploads = [part for part in form.iter_parts() if part.get_filename()]
    assert len(uploads) == 1
    upload = uploads[0]
    assert upload.get_filename() == "audio.m4a"
    assert upload.get_content_type() == "audio/mp4"
    with av.open(BytesIO(upload.get_payload(decode=True))) as audio:
        assert [stream.type for stream in audio.streams] == ["audio"]
        assert any(packet.size for packet in audio.demux(audio.streams.audio[0]))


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
