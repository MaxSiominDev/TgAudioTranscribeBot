from typing import Any

import requests

from voice_transcript.deadline import Deadline, timeout_for
from voice_transcript.errors import TelegramApiError, TelegramTransportError

DEFAULT_BASE_URL = "https://api.telegram.org"
API_TIMEOUT = (5, 30)
DOWNLOAD_TIMEOUT = (5, 120)


class TelegramClient:
    def __init__(
        self,
        token: str,
        session: requests.Session | None = None,
        base_url: str = DEFAULT_BASE_URL,
    ) -> None:
        self._token = token
        self._session = session or requests.Session()
        self._base_url = base_url.rstrip("/")

    def get_file(self, file_id: str, deadline: Deadline | None = None) -> str:
        result = self._call("getFile", {"file_id": file_id}, deadline)
        file_path = result.get("file_path")
        if not isinstance(file_path, str) or not file_path:
            raise TelegramApiError("Telegram did not return a file path")
        return file_path

    def download_file(self, file_path: str, deadline: Deadline | None = None) -> bytes:
        url = f"{self._base_url}/file/bot{self._token}/{file_path}"
        timeout = _timeout_for(DOWNLOAD_TIMEOUT, deadline)
        try:
            response = self._session.get(url, timeout=timeout)
            response.raise_for_status()
        except requests.RequestException:
            raise TelegramTransportError("Telegram file download failed") from None
        return response.content

    def send_message(
        self,
        chat_id: int,
        text: str,
        reply_to_message_id: int | None = None,
        deadline: Deadline | None = None,
    ) -> int:
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if reply_to_message_id is not None:
            payload["reply_to_message_id"] = reply_to_message_id
        result = self._call("sendMessage", payload, deadline)
        message_id = result.get("message_id")
        if not isinstance(message_id, int):
            raise TelegramApiError("Telegram did not return a message id")
        return message_id

    def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        deadline: Deadline | None = None,
    ) -> None:
        self._call(
            "editMessageText",
            {"chat_id": chat_id, "message_id": message_id, "text": text},
            deadline,
        )

    def delete_message(
        self,
        chat_id: int,
        message_id: int,
        deadline: Deadline | None = None,
    ) -> None:
        self._call(
            "deleteMessage",
            {"chat_id": chat_id, "message_id": message_id},
            deadline,
        )

    def _call(
        self, method: str, payload: dict[str, Any], deadline: Deadline | None = None
    ) -> dict[str, Any]:
        url = f"{self._base_url}/bot{self._token}/{method}"
        timeout = _timeout_for(API_TIMEOUT, deadline)
        try:
            response = self._session.post(url, json=payload, timeout=timeout)
        except requests.RequestException as exc:
            raise TelegramTransportError(
                f"Telegram API request failed: {type(exc).__name__}"
            ) from None

        try:
            data = response.json()
        except ValueError:
            raise TelegramTransportError("Telegram API returned invalid JSON") from None

        if not isinstance(data, dict) or data.get("ok") is not True:
            description = data.get("description") if isinstance(data, dict) else None
            error_code = data.get("error_code") if isinstance(data, dict) else None
            if not isinstance(description, str) or not description:
                description = "Telegram API request failed"
            raise TelegramApiError(
                description,
                error_code if isinstance(error_code, int) else None,
            )

        result = data.get("result")
        return result if isinstance(result, dict) else {}


def _timeout_for(base: tuple[float, float], deadline: Deadline | None) -> tuple[float, float]:
    try:
        return timeout_for(base, deadline)
    except TimeoutError:
        raise TelegramTransportError("Telegram request timed out") from None
