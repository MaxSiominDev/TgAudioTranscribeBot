import copy
import logging
from typing import Any

import pytest
import responses

from voice_transcript import messages
from voice_transcript.deadline import Deadline
from voice_transcript.errors import TelegramApiError, TelegramTransportError
from voice_transcript.ports import AudioFormat
from voice_transcript.service import (
    FINAL_MESSAGE_BUDGET_SECONDS,
    HANDLER_BUDGET_SECONDS,
    TranscriptionService,
)
from voice_transcript.telegram import TelegramClient
from voice_transcript.transcribe import TranscribeError


class FakeTelegram:
    def __init__(self) -> None:
        self.sent: list[tuple[int, str, int | None]] = []
        self.edited: list[tuple[int, int, str]] = []
        self.deleted: list[tuple[int, int]] = []
        self.files: list[str] = []
        self.fail_send = False
        self.fail_send_on: int | None = None
        self.fail_edit = False
        self.next_message_id = 500
        self.send_calls = 0
        self.deadlines: list[Deadline | None] = []

    def get_file(self, file_id: str, deadline: Deadline | None = None) -> str:
        self.deadlines.append(deadline)
        self.files.append(file_id)
        return "voice/file.ogg"

    def download_file(self, file_path: str, deadline: Deadline | None = None) -> bytes:
        self.deadlines.append(deadline)
        return b"secret-audio-bytes"

    def send_message(
        self,
        chat_id: int,
        text: str,
        reply_to_message_id: int | None = None,
        deadline: Deadline | None = None,
    ) -> int:
        self.deadlines.append(deadline)
        self.send_calls += 1
        if self.fail_send or self.send_calls == self.fail_send_on:
            raise TelegramTransportError("send failed")
        self.sent.append((chat_id, text, reply_to_message_id))
        message_id = self.next_message_id
        self.next_message_id += 1
        return message_id

    def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        deadline: Deadline | None = None,
    ) -> None:
        self.deadlines.append(deadline)
        if self.fail_edit:
            raise TelegramApiError("edit failed")
        self.edited.append((chat_id, message_id, text))

    def delete_message(
        self,
        chat_id: int,
        message_id: int,
        deadline: Deadline | None = None,
    ) -> None:
        self.deadlines.append(deadline)
        self.deleted.append((chat_id, message_id))


class FakeTranscriber:
    def __init__(self, text: str = "hello", error: Exception | None = None) -> None:
        self.text = text
        self.error = error
        self.calls = 0
        self.deadlines: list[Deadline | None] = []

    def transcribe(
        self, audio: bytes, deadline: Deadline | None = None, *, audio_format: AudioFormat = "ogg"
    ) -> str:
        self.deadlines.append(deadline)
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.text


def make_service(
    telegram: FakeTelegram,
    transcriber: FakeTranscriber,
    allowed: frozenset[int] = frozenset({42}),
    budget_seconds: float = HANDLER_BUDGET_SECONDS,
) -> TranscriptionService:
    return TranscriptionService(
        allowed_user_ids=allowed,
        telegram=telegram,
        transcriber=transcriber,
        budget_seconds=budget_seconds,
    )


def test_transcribes_voice(voice_update: dict[str, Any]) -> None:
    telegram = FakeTelegram()
    transcriber = FakeTranscriber("hello")

    make_service(telegram, transcriber).handle(voice_update)

    assert telegram.sent == [(42, messages.TRANSCRIBING, 10)]
    assert telegram.files == ["file-1"]
    assert telegram.edited == [(42, 500, "hello")]
    assert transcriber.calls == 1
    assert telegram.deadlines
    assert all(deadline is not None for deadline in telegram.deadlines)
    assert telegram.deadlines[-1].expires_at <= telegram.deadlines[0].expires_at + 1
    assert transcriber.deadlines
    assert all(deadline is not None for deadline in transcriber.deadlines)


def test_ignores_unauthorized_user(voice_update: dict[str, Any]) -> None:
    telegram = FakeTelegram()
    transcriber = FakeTranscriber()

    make_service(telegram, transcriber, allowed=frozenset({99})).handle(voice_update)

    assert telegram.sent == []
    assert transcriber.calls == 0


def test_ignores_group_chat(voice_update: dict[str, Any]) -> None:
    update = copy.deepcopy(voice_update)
    update["message"]["chat"]["type"] = "group"
    telegram = FakeTelegram()
    transcriber = FakeTranscriber()

    make_service(telegram, transcriber).handle(update)

    assert telegram.sent == []
    assert transcriber.calls == 0


def test_ignores_update_without_message() -> None:
    telegram = FakeTelegram()
    transcriber = FakeTranscriber()

    make_service(telegram, transcriber).handle({"update_id": 1})

    assert telegram.sent == []
    assert transcriber.calls == 0


def test_ignores_message_without_sender(voice_update: dict[str, Any]) -> None:
    update = copy.deepcopy(voice_update)
    del update["message"]["from"]
    telegram = FakeTelegram()
    transcriber = FakeTranscriber()

    make_service(telegram, transcriber).handle(update)

    assert telegram.sent == []
    assert transcriber.calls == 0


def test_asks_for_voice_on_text(voice_update: dict[str, Any]) -> None:
    update = copy.deepcopy(voice_update)
    del update["message"]["voice"]
    update["message"]["text"] = "hello"
    telegram = FakeTelegram()
    transcriber = FakeTranscriber()

    make_service(telegram, transcriber).handle(update)

    assert telegram.sent == [(42, messages.SEND_RECORDING, 10)]
    assert transcriber.calls == 0


def test_asks_for_voice_on_sticker(voice_update: dict[str, Any]) -> None:
    update = copy.deepcopy(voice_update)
    del update["message"]["voice"]
    update["message"]["sticker"] = {"file_id": "sticker-1"}
    telegram = FakeTelegram()
    transcriber = FakeTranscriber()

    make_service(telegram, transcriber).handle(update)

    assert telegram.sent == [(42, messages.SEND_RECORDING, 10)]
    assert transcriber.calls == 0


@pytest.mark.parametrize("command", ["/start", "/help", "/start@MyBot", "/help@MyBot"])
def test_help_commands(voice_update: dict[str, Any], command: str) -> None:
    update = copy.deepcopy(voice_update)
    del update["message"]["voice"]
    update["message"]["text"] = command
    telegram = FakeTelegram()
    transcriber = FakeTranscriber()

    make_service(telegram, transcriber).handle(update)

    assert telegram.sent == [(42, messages.HELP, 10)]


def test_unknown_command_is_not_help(voice_update: dict[str, Any]) -> None:
    update = copy.deepcopy(voice_update)
    del update["message"]["voice"]
    update["message"]["text"] = "/startle"
    telegram = FakeTelegram()
    transcriber = FakeTranscriber()

    make_service(telegram, transcriber).handle(update)

    assert telegram.sent == [(42, messages.SEND_RECORDING, 10)]


def test_empty_transcript(voice_update: dict[str, Any]) -> None:
    telegram = FakeTelegram()
    transcriber = FakeTranscriber("   ")

    make_service(telegram, transcriber).handle(voice_update)

    assert telegram.edited == [(42, 500, messages.EMPTY_TRANSCRIPT)]


def test_transcriber_error(voice_update: dict[str, Any]) -> None:
    telegram = FakeTelegram()
    transcriber = FakeTranscriber(error=TranscribeError("boom"))

    make_service(telegram, transcriber).handle(voice_update)

    assert telegram.edited == [(42, 500, messages.TRANSCRIPTION_FAILED)]


def test_unexpected_error(voice_update: dict[str, Any]) -> None:
    telegram = FakeTelegram()
    transcriber = FakeTranscriber(error=ValueError("boom"))

    make_service(telegram, transcriber).handle(voice_update)

    assert telegram.edited == [(42, 500, messages.TRANSCRIPTION_FAILED)]


@pytest.mark.parametrize("media_type", ["voice", "video_note"])
def test_rejects_too_large_file(request: pytest.FixtureRequest, media_type: str) -> None:
    update = request.getfixturevalue(f"{media_type}_update")
    update["message"][media_type]["file_size"] = 20 * 1024 * 1024 + 1
    telegram = FakeTelegram()
    transcriber = FakeTranscriber()

    make_service(telegram, transcriber).handle(update)

    assert telegram.sent == [(42, messages.RECORDING_TOO_LARGE, 10)]
    assert telegram.files == []
    assert transcriber.calls == 0


def test_invalid_video_note_is_not_sent_for_transcription(video_note_update: dict) -> None:
    telegram = FakeTelegram()
    transcriber = FakeTranscriber()

    make_service(telegram, transcriber).handle(video_note_update)

    assert telegram.sent == [(42, messages.TRANSCRIBING, 10)]
    assert telegram.edited == [(42, 500, messages.TRANSCRIPTION_FAILED)]
    assert transcriber.calls == 0


def test_voice_without_file_size_is_transcribed(voice_update: dict[str, Any]) -> None:
    update = copy.deepcopy(voice_update)
    del update["message"]["voice"]["file_size"]
    telegram = FakeTelegram()
    transcriber = FakeTranscriber()

    make_service(telegram, transcriber).handle(update)

    assert telegram.edited == [(42, 500, "hello")]
    assert transcriber.calls == 1


def test_placeholder_send_failure(voice_update: dict[str, Any]) -> None:
    telegram = FakeTelegram()
    telegram.fail_send = True
    transcriber = FakeTranscriber()

    make_service(telegram, transcriber).handle(voice_update)

    assert telegram.files == []
    assert transcriber.calls == 0


def test_edit_failure_sends_transcript_as_new_message(voice_update: dict[str, Any]) -> None:
    telegram = FakeTelegram()
    telegram.fail_edit = True
    transcriber = FakeTranscriber("hello")

    make_service(telegram, transcriber).handle(voice_update)

    assert telegram.edited == []
    assert telegram.sent == [
        (42, messages.TRANSCRIBING, 10),
        (42, "hello", None),
    ]
    assert telegram.deleted == [(42, 500)]


def test_replace_edit_failure_falls_back_to_send(voice_update: dict[str, Any]) -> None:
    telegram = FakeTelegram()
    telegram.fail_edit = True
    transcriber = FakeTranscriber("   ")

    make_service(telegram, transcriber).handle(voice_update)

    assert telegram.sent == [
        (42, messages.TRANSCRIBING, 10),
        (42, messages.EMPTY_TRANSCRIPT, None),
    ]
    assert telegram.deleted == [(42, 500)]


def test_splits_long_transcript(voice_update: dict[str, Any]) -> None:
    telegram = FakeTelegram()
    text = "word " * 1000
    transcriber = FakeTranscriber(text)

    make_service(telegram, transcriber).handle(voice_update)

    assert len(telegram.edited) == 1
    first_chunk = telegram.edited[0][2]
    extra_chunks = [sent[1] for sent in telegram.sent[1:]]
    assert len(first_chunk) <= 4000
    assert extra_chunks
    assert all(len(chunk) <= 4000 for chunk in extra_chunks)
    assert " ".join([first_chunk, *extra_chunks]).split() == text.split()


def test_multi_chunk_edit_failure_sends_all_chunks(voice_update: dict[str, Any]) -> None:
    telegram = FakeTelegram()
    telegram.fail_edit = True
    text = "word " * 2000
    transcriber = FakeTranscriber(text)

    make_service(telegram, transcriber).handle(voice_update)

    assert telegram.edited == []
    assert len(telegram.sent) == 4
    chunks = [sent[1] for sent in telegram.sent[1:]]
    assert all(len(chunk) <= 4000 for chunk in chunks)
    assert " ".join(chunks).split() == text.split()
    assert telegram.deleted == [(42, 500)]


def test_later_chunk_send_failure_stops_sending(voice_update: dict[str, Any]) -> None:
    telegram = FakeTelegram()
    telegram.fail_send_on = 3
    text = "word " * 2000
    transcriber = FakeTranscriber(text)

    make_service(telegram, transcriber).handle(voice_update)

    assert len(telegram.edited) == 1
    assert len(telegram.sent) == 2
    assert telegram.deleted == []


def test_forwarded_voice_is_transcribed(forwarded_voice_update: dict[str, Any]) -> None:
    telegram = FakeTelegram()
    transcriber = FakeTranscriber()

    make_service(telegram, transcriber).handle(forwarded_voice_update)

    assert telegram.edited == [(42, 500, "hello")]
    assert transcriber.calls == 1


def test_ignores_voice_without_message_id(voice_update: dict[str, Any]) -> None:
    update = copy.deepcopy(voice_update)
    del update["message"]["message_id"]
    telegram = FakeTelegram()
    transcriber = FakeTranscriber()

    make_service(telegram, transcriber).handle(update)

    assert telegram.sent == []
    assert transcriber.calls == 0


def test_logs_do_not_contain_transcript_or_audio(
    voice_update: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    telegram = FakeTelegram()
    transcriber = FakeTranscriber("very secret transcript")

    with caplog.at_level(logging.DEBUG):
        make_service(telegram, transcriber).handle(voice_update)

    assert "very secret transcript" not in caplog.text
    assert "secret-audio-bytes" not in caplog.text


@responses.activate
def test_expired_budget_does_not_crash(
    voice_update: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    telegram = TelegramClient("123456:" + "SECRET")
    transcriber = FakeTranscriber()
    service = TranscriptionService(
        allowed_user_ids=frozenset({42}),
        telegram=telegram,
        transcriber=transcriber,
        budget_seconds=-1,
    )

    with caplog.at_level(logging.WARNING):
        service.handle(voice_update)

    assert len(responses.calls) == 0
    assert transcriber.calls == 0
    assert "Could not send placeholder" in caplog.text


@pytest.mark.parametrize(
    ("text", "error", "expected"),
    [
        ("hello", TranscribeError("boom"), messages.TRANSCRIPTION_FAILED),
        ("hello", ValueError("boom"), messages.TRANSCRIPTION_FAILED),
        ("   ", None, messages.EMPTY_TRANSCRIPT),
    ],
)
def test_final_message_uses_fresh_budget_after_expired_deadline(
    voice_update: dict[str, Any],
    text: str,
    error: Exception | None,
    expected: str,
) -> None:
    telegram = FakeTelegram()
    transcriber = FakeTranscriber(text, error)
    service = TranscriptionService(
        allowed_user_ids=frozenset({42}),
        telegram=telegram,
        transcriber=transcriber,
        budget_seconds=-1,
    )

    service.handle(voice_update)

    assert telegram.edited == [(42, 500, expected)]
    assert telegram.deadlines[-1] is not None
    assert not telegram.deadlines[-1].expired()
    assert telegram.deadlines[-1].remaining() <= FINAL_MESSAGE_BUDGET_SECONDS + 1


def test_delivery_uses_fresh_budget_after_expired_deadline(
    voice_update: dict[str, Any],
) -> None:
    telegram = FakeTelegram()
    transcriber = FakeTranscriber("hello")
    service = TranscriptionService(
        allowed_user_ids=frozenset({42}),
        telegram=telegram,
        transcriber=transcriber,
        budget_seconds=-1,
    )

    service.handle(voice_update)

    assert telegram.edited == [(42, 500, "hello")]
    assert telegram.deadlines[-1] is not None
    assert not telegram.deadlines[-1].expired()
    assert telegram.deadlines[-1].remaining() <= FINAL_MESSAGE_BUDGET_SECONDS + 1


def test_multi_chunk_delivery_uses_fresh_budget_after_expired_deadline(
    voice_update: dict[str, Any],
) -> None:
    telegram = FakeTelegram()
    text = "word " * 2000
    transcriber = FakeTranscriber(text)
    service = TranscriptionService(
        allowed_user_ids=frozenset({42}),
        telegram=telegram,
        transcriber=transcriber,
        budget_seconds=-1,
    )

    service.handle(voice_update)

    assert len(telegram.edited) == 1
    assert len(telegram.sent) == 3
    delivery_deadlines = telegram.deadlines[-3:]
    assert all(deadline is not None for deadline in delivery_deadlines)
    assert all(not deadline.expired() for deadline in delivery_deadlines)
    assert all(
        deadline.remaining() <= FINAL_MESSAGE_BUDGET_SECONDS + 1 for deadline in delivery_deadlines
    )
