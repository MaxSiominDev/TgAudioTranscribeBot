import traceback

import pytest
import requests
import responses

from voice_transcript.deadline import Deadline
from voice_transcript.errors import TranscribeError
from voice_transcript.transcribe import DEFAULT_MODEL, OpenAIClient

TRANSCRIBE_URL = "https://api.openai.com/v1/audio/transcriptions"


def make_client(**kwargs: object) -> OpenAIClient:
    return OpenAIClient("openai-key", **kwargs)


@responses.activate
def test_transcribe() -> None:
    responses.post(TRANSCRIBE_URL, json={"text": "Hello, world."})

    assert make_client().transcribe(b"audio") == "Hello, world."


@responses.activate
def test_request_format() -> None:
    responses.post(TRANSCRIBE_URL, json={"text": "Hello"})

    make_client().transcribe(b"audio")

    request = responses.calls[0].request
    assert request.headers["Authorization"] == "Bearer openai-key"
    body = request.body
    assert isinstance(body, bytes)
    content = body.decode("utf-8", errors="ignore")
    assert 'name="model"' in content
    assert DEFAULT_MODEL in content
    assert 'name="response_format"' in content
    assert "json" in content
    assert 'name="file"' in content
    assert "audio/ogg" in content
    assert "voice.ogg" in content
    assert 'name="language"' not in content


@responses.activate
def test_custom_model() -> None:
    responses.post(TRANSCRIBE_URL, json={"text": "Hello"})

    OpenAIClient("openai-key", model="gpt-4o-mini-transcribe").transcribe(b"audio")

    body = responses.calls[0].request.body
    assert isinstance(body, bytes)
    assert "gpt-4o-mini-transcribe" in body.decode("utf-8", errors="ignore")


@responses.activate
def test_http_error() -> None:
    responses.post(TRANSCRIBE_URL, status=401)

    with pytest.raises(TranscribeError, match="401"):
        make_client().transcribe(b"audio")


@responses.activate
def test_http_error_does_not_leak_api_key() -> None:
    api_key = "SECRET" + "-KEY"
    client = OpenAIClient(api_key)
    responses.post(TRANSCRIBE_URL, status=401)

    with pytest.raises(TranscribeError) as exc_info:
        client.transcribe(b"audio")

    assert exc_info.value.__cause__ is None
    assert "SECRET-KEY" not in "".join(traceback.format_exception(exc_info.value))


@responses.activate
def test_network_error_does_not_leak_api_key() -> None:
    api_key = "SECRET" + "-KEY"
    client = OpenAIClient(api_key)
    responses.post(TRANSCRIBE_URL, body=requests.ConnectionError("boom"))

    with pytest.raises(TranscribeError) as exc_info:
        client.transcribe(b"audio")

    assert exc_info.value.__cause__ is None
    assert "SECRET-KEY" not in "".join(traceback.format_exception(exc_info.value))


@responses.activate
def test_invalid_json() -> None:
    responses.post(TRANSCRIBE_URL, body="not json")

    with pytest.raises(TranscribeError, match="invalid JSON"):
        make_client().transcribe(b"audio")


@responses.activate
def test_non_object_response() -> None:
    responses.post(TRANSCRIBE_URL, json=[1, 2])

    with pytest.raises(TranscribeError, match="unexpected response"):
        make_client().transcribe(b"audio")


@responses.activate
def test_response_without_text() -> None:
    responses.post(TRANSCRIBE_URL, json={"languages": [{"code": "en"}]})

    with pytest.raises(TranscribeError, match="no text"):
        make_client().transcribe(b"audio")


@responses.activate
def test_expired_deadline_does_not_call_api() -> None:
    with pytest.raises(TranscribeError, match="timed out"):
        make_client().transcribe(b"audio", deadline=Deadline.after(-1))

    assert len(responses.calls) == 0


def test_timeout_is_clamped_and_passed_to_session() -> None:
    recorded: list[object] = []

    class FakeSession:
        def post(self, *args: object, **kwargs: object) -> requests.Response:
            recorded.append(kwargs.get("timeout"))
            response = requests.models.Response()
            response.status_code = 200
            response._content = b'{"text": "Hello"}'
            return response

    client = OpenAIClient("openai-key", session=FakeSession())

    assert client.transcribe(b"audio", deadline=Deadline.after(30)) == "Hello"
    timeout = recorded[0]
    assert isinstance(timeout, tuple)
    connect, read = timeout
    assert 0 < connect <= 30
    assert 0 < read <= 30


def test_full_timeout_without_deadline() -> None:
    recorded: list[object] = []

    class FakeSession:
        def post(self, *args: object, **kwargs: object) -> requests.Response:
            recorded.append(kwargs.get("timeout"))
            response = requests.models.Response()
            response.status_code = 200
            response._content = b'{"text": "Hello"}'
            return response

    client = OpenAIClient("openai-key", session=FakeSession())

    assert client.transcribe(b"audio") == "Hello"
    assert recorded[0] == (10, 600)
