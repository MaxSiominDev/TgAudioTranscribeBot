import copy
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def voice_update() -> dict:
    return {
        "update_id": 100,
        "message": {
            "message_id": 10,
            "from": {"id": 42, "is_bot": False, "first_name": "Test"},
            "chat": {"id": 42, "type": "private"},
            "date": 1700000000,
            "voice": {
                "duration": 5,
                "mime_type": "audio/ogg",
                "file_id": "file-1",
                "file_unique_id": "unique-1",
                "file_size": 12345,
            },
        },
    }


@pytest.fixture
def forwarded_voice_update(voice_update: dict) -> dict:
    update = copy.deepcopy(voice_update)
    update["message"]["forward_origin"] = {"type": "user", "date": 1700000000}
    return update
