from voice_transcript.updates import (
    get_chat_id,
    get_message,
    get_message_id,
    get_sender_id,
    get_text,
    get_update_id,
    get_voice,
    is_private_chat,
)


def test_extracts_voice(voice_update: dict) -> None:
    message = get_message(voice_update)

    assert message is not None
    voice = get_voice(message)
    assert voice is not None
    assert voice.file_id == "file-1"
    assert voice.duration == 5
    assert voice.file_size == 12345


def test_voice_without_file_id_is_ignored() -> None:
    assert get_voice({"voice": {"duration": 1}}) is None


def test_extracts_message_fields(voice_update: dict) -> None:
    message = get_message(voice_update)

    assert message is not None
    assert is_private_chat(message)
    assert get_sender_id(message) == 42
    assert get_chat_id(message) == 42
    assert get_message_id(message) == 10
    assert get_update_id(voice_update) == 100


def test_group_chat_is_not_private() -> None:
    assert not is_private_chat({"chat": {"id": -1, "type": "group"}})


def test_extracts_text() -> None:
    assert get_text({"text": "/start"}) == "/start"


def test_missing_message_is_ignored() -> None:
    assert get_message({"update_id": 1}) is None


def test_edited_message_is_ignored() -> None:
    assert get_message({"edited_message": {"message_id": 1}}) is None


def test_missing_sender_is_ignored() -> None:
    assert get_sender_id({"chat": {"id": 1, "type": "private"}}) is None


def test_missing_chat_is_ignored() -> None:
    assert get_chat_id({"message_id": 1}) is None
    assert not is_private_chat({"message_id": 1})
