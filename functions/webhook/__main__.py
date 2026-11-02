import logging

from voice_transcript.webhook import handle_webhook

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def main(event: dict, context: object) -> dict:
    return handle_webhook(event, context)
