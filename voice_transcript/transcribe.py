import logging
from typing import Any

import requests

from voice_transcript.deadline import Deadline, timeout_for
from voice_transcript.errors import TranscribeError
from voice_transcript.ports import AudioFormat

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-transcribe"
REQUEST_TIMEOUT = (10, 600)
AUDIO_UPLOADS = {"ogg": ("voice.ogg", "audio/ogg"), "m4a": ("audio.m4a", "audio/mp4")}


class OpenAIClient:
    def __init__(
        self,
        api_key: str,
        model: str = DEFAULT_MODEL,
        session: requests.Session | None = None,
        base_url: str = DEFAULT_BASE_URL,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._session = session or requests.Session()
        self._base_url = base_url.rstrip("/")

    def transcribe(
        self, audio: bytes, deadline: Deadline | None = None, *, audio_format: AudioFormat = "ogg"
    ) -> str:
        url = f"{self._base_url}/audio/transcriptions"
        filename, content_type = AUDIO_UPLOADS[audio_format]
        files = {"file": (filename, audio, content_type)}
        data = {"model": self._model, "response_format": "json"}
        try:
            timeout = timeout_for(REQUEST_TIMEOUT, deadline)
        except TimeoutError:
            raise TranscribeError("Transcription timed out") from None
        try:
            response = self._session.post(
                url,
                headers={"Authorization": f"Bearer {self._api_key}"},
                files=files,
                data=data,
                timeout=timeout,
            )
        except requests.RequestException as exc:
            raise TranscribeError(f"Transcription request failed: {type(exc).__name__}") from None
        if response.status_code != 200:
            raise TranscribeError(f"Transcription returned HTTP {response.status_code}")

        text = self._extract_text(response)
        logger.info("Transcription finished: %s characters", len(text))
        return text

    def _extract_text(self, response: requests.Response) -> str:
        try:
            payload: Any = response.json()
        except ValueError:
            raise TranscribeError("Transcription returned invalid JSON") from None
        if not isinstance(payload, dict):
            raise TranscribeError("Transcription returned an unexpected response")
        text = payload.get("text")
        if not isinstance(text, str):
            raise TranscribeError("Transcription response has no text")
        return text
