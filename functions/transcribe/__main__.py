import logging

from voice_transcript.worker import handle_worker_event

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def main(event: dict, context: object) -> None:
    handle_worker_event(event, context)
