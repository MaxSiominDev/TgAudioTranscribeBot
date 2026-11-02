import logging
from typing import Any

from voice_transcript.config import WorkerConfig
from voice_transcript.errors import ConfigError
from voice_transcript.service import TranscriptionService
from voice_transcript.telegram import TelegramClient
from voice_transcript.transcribe import OpenAIClient

logger = logging.getLogger(__name__)


def handle_worker_event(event: dict[str, Any], _context: Any) -> None:
    update = event.get("update")
    if not isinstance(update, dict):
        logger.warning("Worker event has no update object")
        return
    try:
        config = WorkerConfig.from_env()
    except ConfigError:
        logger.exception("Bot configuration is invalid")
        return
    try:
        _build_service(config).handle(update)
    except Exception:
        logger.exception("Unhandled error while processing update")


def _build_service(config: WorkerConfig) -> TranscriptionService:
    return TranscriptionService(
        allowed_user_ids=config.allowed_user_ids,
        telegram=TelegramClient(config.telegram_bot_token),
        transcriber=OpenAIClient(config.openai_api_key, config.transcribe_model),
    )
