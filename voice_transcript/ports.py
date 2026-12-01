from typing import Literal, Protocol

from voice_transcript.deadline import Deadline

AudioFormat = Literal["ogg", "m4a"]


class TelegramPort(Protocol):
    def get_file(self, file_id: str, deadline: Deadline | None = None) -> str: ...

    def download_file(self, file_path: str, deadline: Deadline | None = None) -> bytes: ...

    def send_message(
        self,
        chat_id: int,
        text: str,
        reply_to_message_id: int | None = None,
        deadline: Deadline | None = None,
    ) -> int: ...

    def edit_message_text(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        deadline: Deadline | None = None,
    ) -> None: ...

    def delete_message(
        self, chat_id: int, message_id: int, deadline: Deadline | None = None
    ) -> None: ...


class TranscriberPort(Protocol):
    def transcribe(
        self, audio: bytes, deadline: Deadline | None = None, *, audio_format: AudioFormat = "ogg"
    ) -> str: ...
