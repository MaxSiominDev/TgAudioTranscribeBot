import json
import traceback

import pytest
import requests
import responses

from voice_transcript.deadline import Deadline
from voice_transcript.errors import TelegramApiError, TelegramTransportError
from voice_transcript.telegram import TelegramClient

BASE = "https://api.telegram.org/bottoken"


@responses.activate
def test_get_file() -> None:
    responses.post(
        f"{BASE}/getFile",
        json={"ok": True, "result": {"file_path": "voice/file_1.oga"}},
    )

    assert TelegramClient("token").get_file("file-1") == "voice/file_1.oga"


@responses.activate
def test_get_file_without_path_is_an_error() -> None:
    responses.post(f"{BASE}/getFile", json={"ok": True, "result": {}})

    with pytest.raises(TelegramApiError, match="file path"):
        TelegramClient("token").get_file("file-1")


@responses.activate
def test_download_file() -> None:
    responses.get(
        "https://api.telegram.org/file/bottoken/voice/file_1.oga",
        body=b"audio",
    )

    assert TelegramClient("token").download_file("voice/file_1.oga") == b"audio"


@responses.activate
def test_download_error_does_not_leak_token() -> None:
    token = "123456:" + "SECRET"
    responses.get(f"https://api.telegram.org/file/bot{token}/voice/file_1.oga", status=500)

    with pytest.raises(TelegramTransportError) as exc_info:
        TelegramClient(token).download_file("voice/file_1.oga")

    assert exc_info.value.__cause__ is None
    assert "SECRET" not in "".join(traceback.format_exception(exc_info.value))


@responses.activate
def test_send_message() -> None:
    responses.post(f"{BASE}/sendMessage", json={"ok": True, "result": {"message_id": 77}})

    message_id = TelegramClient("token").send_message(1, "hello", reply_to_message_id=5)

    assert message_id == 77
    payload = json.loads(responses.calls[0].request.body)
    assert payload == {"chat_id": 1, "text": "hello", "reply_to_message_id": 5}


@responses.activate
def test_send_message_without_id_is_an_error() -> None:
    responses.post(f"{BASE}/sendMessage", json={"ok": True, "result": {}})

    with pytest.raises(TelegramApiError, match="message id"):
        TelegramClient("token").send_message(1, "hello")


@responses.activate
def test_edit_message_text() -> None:
    responses.post(f"{BASE}/editMessageText", json={"ok": True, "result": {}})

    TelegramClient("token").edit_message_text(1, 2, "hello")

    assert len(responses.calls) == 1


@responses.activate
def test_delete_message() -> None:
    responses.post(f"{BASE}/deleteMessage", json={"ok": True, "result": True})

    TelegramClient("token").delete_message(1, 2)

    assert len(responses.calls) == 1


@responses.activate
def test_api_error() -> None:
    responses.post(
        f"{BASE}/sendMessage",
        json={"ok": False, "description": "Bad Request: chat not found", "error_code": 400},
    )

    with pytest.raises(TelegramApiError, match="chat not found"):
        TelegramClient("token").send_message(1, "hello")


@responses.activate
def test_transport_error_does_not_leak_token() -> None:
    token = "123456:" + "SECRET"
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    responses.post(
        url,
        body=requests.ConnectionError(f"Max retries exceeded with url: {url}"),
    )

    with pytest.raises(TelegramTransportError) as exc_info:
        TelegramClient(token).send_message(1, "hello")

    assert exc_info.value.__cause__ is None
    assert "SECRET" not in "".join(traceback.format_exception(exc_info.value))


@responses.activate
def test_expired_deadline_does_not_call_api() -> None:
    with pytest.raises(TelegramTransportError, match="timed out"):
        TelegramClient("token").send_message(1, "hello", deadline=Deadline.after(-1))

    assert len(responses.calls) == 0


@responses.activate
def test_expired_deadline_does_not_download() -> None:
    with pytest.raises(TelegramTransportError, match="timed out"):
        TelegramClient("token").download_file("voice/file.oga", deadline=Deadline.after(-1))

    assert len(responses.calls) == 0


@responses.activate
def test_invalid_json_is_a_transport_error() -> None:
    responses.post(f"{BASE}/sendMessage", body="not json")

    with pytest.raises(TelegramTransportError, match="invalid JSON"):
        TelegramClient("token").send_message(1, "hello")
