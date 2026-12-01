import logging
from typing import Any

from voice_transcript import messages
from voice_transcript.deadline import Deadline
from voice_transcript.errors import BotError, TelegramError
from voice_transcript.ports import AudioFormat, TelegramPort, TranscriberPort
from voice_transcript.text import split_text
from voice_transcript.updates import (
    Recording,
    get_chat_id,
    get_message,
    get_message_id,
    get_recording,
    get_sender_id,
    get_text,
    get_update_id,
    is_private_chat,
)
from voice_transcript.video_note import extract_audio

logger = logging.getLogger(__name__)

HANDLER_BUDGET_SECONDS = 780.0
FINAL_MESSAGE_BUDGET_SECONDS = 30.0
MAX_TELEGRAM_FILE_SIZE = 20 * 1024 * 1024
MESSAGE_CHUNK_SIZE = 4000


def _final_message_deadline(deadline: Deadline) -> Deadline:
    return Deadline.after(max(FINAL_MESSAGE_BUDGET_SECONDS, deadline.remaining()))


class TranscriptionService:
    def __init__(
        self,
        allowed_user_ids: frozenset[int],
        telegram: TelegramPort,
        transcriber: TranscriberPort,
        budget_seconds: float = HANDLER_BUDGET_SECONDS,
    ) -> None:
        self._allowed_user_ids = allowed_user_ids
        self._telegram = telegram
        self._transcriber = transcriber
        self._budget_seconds = budget_seconds

    def handle(self, update: dict[str, Any]) -> None:
        message = get_message(update)
        if message is None:
            return
        deadline = Deadline.after(self._budget_seconds)
        update_id = get_update_id(update)
        user_id = get_sender_id(message)
        if user_id is None:
            logger.info("Ignoring update %s without a sender", update_id)
            return
        if not is_private_chat(message):
            logger.info(
                "Ignoring update %s from a non-private chat, user %s",
                update_id,
                user_id,
            )
            return
        if user_id not in self._allowed_user_ids:
            logger.info("Ignoring update %s from unauthorized user %s", update_id, user_id)
            return

        text = get_text(message)
        if text is not None:
            self._handle_text(message, text, deadline)
            return

        recording = get_recording(message)
        if recording is None:
            self._send_reply(message, messages.SEND_RECORDING, deadline)
            return

        self._handle_recording(message, recording, update_id, user_id, deadline)

    def _handle_text(self, message: dict[str, Any], text: str, deadline: Deadline) -> None:
        command = text.split(maxsplit=1)[0].split("@", 1)[0] if text.strip() else ""
        if command in {"/start", "/help"}:
            self._send_reply(message, messages.HELP, deadline)
            return
        self._send_reply(message, messages.SEND_RECORDING, deadline)

    def _handle_recording(
        self,
        message: dict[str, Any],
        recording: Recording,
        update_id: int | None,
        user_id: int,
        deadline: Deadline,
    ) -> None:
        chat_id = get_chat_id(message)
        message_id = get_message_id(message)
        if chat_id is None or message_id is None:
            logger.info("Ignoring recording without chat or message id")
            return

        if recording.file_size is not None and recording.file_size > MAX_TELEGRAM_FILE_SIZE:
            self._send_text(chat_id, messages.RECORDING_TOO_LARGE, message_id, deadline)
            return

        logger.info(
            "Transcribing recording for update %s, user %s: duration=%ss size=%s",
            update_id,
            user_id,
            recording.duration,
            recording.file_size,
        )
        try:
            placeholder_id = self._telegram.send_message(
                chat_id,
                messages.TRANSCRIBING,
                reply_to_message_id=message_id,
                deadline=deadline,
            )
        except TelegramError as exc:
            logger.warning("Could not send placeholder for user %s: %s", user_id, exc)
            return

        try:
            file_path = self._telegram.get_file(recording.file_id, deadline=deadline)
            audio = self._telegram.download_file(file_path, deadline=deadline)
            audio_format: AudioFormat = "ogg"
            if recording.is_video_note:
                audio = extract_audio(audio, deadline)
                audio_format = "m4a"
            transcript = self._transcriber.transcribe(
                audio, deadline=deadline, audio_format=audio_format
            )
        except BotError as exc:
            logger.warning(
                "Transcription failed for update %s, user %s: %s",
                update_id,
                user_id,
                exc,
            )
            self._replace_message(
                chat_id,
                placeholder_id,
                messages.TRANSCRIPTION_FAILED,
                _final_message_deadline(deadline),
            )
            return
        except Exception:
            logger.exception(
                "Unexpected transcription error for update %s, user %s",
                update_id,
                user_id,
            )
            self._replace_message(
                chat_id,
                placeholder_id,
                messages.TRANSCRIPTION_FAILED,
                _final_message_deadline(deadline),
            )
            return

        if not transcript.strip():
            self._replace_message(
                chat_id,
                placeholder_id,
                messages.EMPTY_TRANSCRIPT,
                _final_message_deadline(deadline),
            )
            return

        logger.info(
            "Transcribed recording for update %s, user %s: %s characters",
            update_id,
            user_id,
            len(transcript),
        )
        self._deliver(
            chat_id,
            placeholder_id,
            transcript,
            _final_message_deadline(deadline),
        )

    def _deliver(
        self, chat_id: int, placeholder_id: int, transcript: str, deadline: Deadline
    ) -> None:
        chunks = split_text(transcript, MESSAGE_CHUNK_SIZE)
        fallback = False
        try:
            self._telegram.edit_message_text(chat_id, placeholder_id, chunks[0], deadline=deadline)
            remaining = chunks[1:]
        except TelegramError as exc:
            logger.warning("Could not edit placeholder, sending new messages: %s", exc)
            remaining = chunks
            fallback = True
        for chunk in remaining:
            try:
                self._telegram.send_message(chat_id, chunk, deadline=deadline)
            except TelegramError as exc:
                logger.warning("Could not send transcript chunk: %s", exc)
                break
        if fallback:
            self._delete_message(chat_id, placeholder_id, deadline)

    def _replace_message(
        self, chat_id: int, message_id: int, text: str, deadline: Deadline
    ) -> None:
        try:
            self._telegram.edit_message_text(chat_id, message_id, text, deadline=deadline)
        except TelegramError as exc:
            logger.warning("Could not edit message, sending a new one: %s", exc)
            try:
                self._telegram.send_message(chat_id, text, deadline=deadline)
            except TelegramError as send_exc:
                logger.warning("Could not send replacement message: %s", send_exc)
            else:
                self._delete_message(chat_id, message_id, deadline)

    def _delete_message(self, chat_id: int, message_id: int, deadline: Deadline) -> None:
        try:
            self._telegram.delete_message(chat_id, message_id, deadline=deadline)
        except TelegramError as exc:
            logger.warning("Could not delete placeholder: %s", exc)

    def _send_reply(self, message: dict[str, Any], text: str, deadline: Deadline) -> None:
        chat_id = get_chat_id(message)
        if chat_id is None:
            return
        self._send_text(chat_id, text, get_message_id(message), deadline)

    def _send_text(
        self,
        chat_id: int,
        text: str,
        reply_to_message_id: int | None,
        deadline: Deadline,
    ) -> None:
        try:
            self._telegram.send_message(
                chat_id,
                text,
                reply_to_message_id=reply_to_message_id,
                deadline=deadline,
            )
        except TelegramError as exc:
            logger.warning("Could not send message: %s", exc)
