import os
from pathlib import Path

import pytest

from voice_transcript import video_note
from voice_transcript.deadline import Deadline


def test_restores_execute_permission_on_packaged_ffmpeg(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    binary = tmp_path / "ffmpeg"
    binary.write_text("#!/bin/sh\nprintf audio\n")
    binary.chmod(0o644)
    monkeypatch.setattr(video_note, "PACKAGED_FFMPEG", binary)

    assert video_note.extract_audio(b"video", Deadline.after(5)) == b"audio"
    assert os.access(binary, os.X_OK)
