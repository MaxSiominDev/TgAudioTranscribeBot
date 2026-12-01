from voice_transcript.updates import (
    get_chat_id,
    get_message,
    get_message_id,
    get_recording,
    get_sender_id,
    get_text,
    get_update_id,
    is_private_chat,
)


def test_extracts_voice(voice_update: dict) -> None:
    message = get_message(voice_update)

    assert message is not None
    voice = get_recording(message)
    assert voice is not None
    assert voice.file_id == "file-1"
    assert voice.duration == 5
    assert voice.file_size == 12345
    assert not voice.is_video_note


def test_voice_without_file_id_is_ignored() -> None:
    assert get_recording({"voice": {"duration": 1}}) is None


def test_extracts_video_note_without_file_size(video_note_update: dict) -> None:
    recording = get_recording(video_note_update["message"])

    assert recording is not None
    assert recording.file_id == "video-note-1"
    assert recording.duration == 5
    assert recording.file_size is None
    assert recording.is_video_note


def test_regular_video_is_ignored() -> None:
    assert get_recording({"video": {"file_id": "video-1"}}) is None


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
