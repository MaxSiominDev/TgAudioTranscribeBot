from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Recording:
    file_id: str
    duration: int
    file_size: int | None
    is_video_note: bool


def get_message(update: dict[str, Any]) -> dict[str, Any] | None:
    message = update.get("message")
    return message if isinstance(message, dict) else None


def get_update_id(update: dict[str, Any]) -> int | None:
    update_id = update.get("update_id")
    return update_id if isinstance(update_id, int) else None


def is_private_chat(message: dict[str, Any]) -> bool:
    chat = message.get("chat")
    return isinstance(chat, dict) and chat.get("type") == "private"


def get_sender_id(message: dict[str, Any]) -> int | None:
    sender = message.get("from")
    if not isinstance(sender, dict):
        return None
    user_id = sender.get("id")
    return user_id if isinstance(user_id, int) else None


def get_chat_id(message: dict[str, Any]) -> int | None:
    chat = message.get("chat")
    if not isinstance(chat, dict):
        return None
    chat_id = chat.get("id")
    return chat_id if isinstance(chat_id, int) else None


def get_message_id(message: dict[str, Any]) -> int | None:
    message_id = message.get("message_id")
    return message_id if isinstance(message_id, int) else None


def get_text(message: dict[str, Any]) -> str | None:
    text = message.get("text")
    return text if isinstance(text, str) else None


def get_recording(message: dict[str, Any]) -> Recording | None:
    media = message.get("voice")
    is_video_note = not isinstance(media, dict)
    if is_video_note:
        media = message.get("video_note")
    if not isinstance(media, dict):
        return None
    file_id = media.get("file_id")
    if not isinstance(file_id, str) or not file_id:
        return None
    duration = media.get("duration")
    file_size = media.get("file_size")
    return Recording(
        file_id=file_id,
        duration=duration if isinstance(duration, int) else 0,
        file_size=file_size if isinstance(file_size, int) else None,
        is_video_note=is_video_note,
    )
