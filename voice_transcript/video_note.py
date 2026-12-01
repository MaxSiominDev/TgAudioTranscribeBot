import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryFile
from typing import BinaryIO

from voice_transcript.deadline import Deadline
from voice_transcript.errors import TranscribeError

PACKAGED_FFMPEG = Path(__file__).resolve().parents[1] / "ffmpeg"
FD_DIRECTORY = Path("/proc/self/fd" if sys.platform == "linux" else "/dev/fd")


def _seekable_buffer() -> BinaryIO:
    if sys.platform == "linux":
        return os.fdopen(os.memfd_create("video-note"), "w+b")
    return TemporaryFile()


def _ffmpeg_executable() -> str:
    if PACKAGED_FFMPEG.is_file():
        # DigitalOcean extracts bundled files without their executable bits
        if not os.access(PACKAGED_FFMPEG, os.X_OK):
            PACKAGED_FFMPEG.chmod(0o755)
        return str(PACKAGED_FFMPEG)

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise TranscribeError("FFmpeg is unavailable")
    return ffmpeg


def extract_audio(video: bytes, deadline: Deadline) -> bytes:
    if deadline.expired():
        raise TranscribeError("Audio extraction timed out")

    try:
        ffmpeg = _ffmpeg_executable()
        with _seekable_buffer() as source, _seekable_buffer() as audio:
            source.write(video)
            source.seek(0)
            # MP4 requires seekable input and output, so use file descriptors instead of pipes
            subprocess.run(
                [
                    ffmpeg,
                    "-nostdin",
                    "-loglevel",
                    "error",
                    "-y",
                    "-abort_on",
                    "empty_output",
                    "-protocol_whitelist",
                    "file",
                    "-f",
                    "mov",
                    "-i",
                    str(FD_DIRECTORY / "0"),
                    "-map",
                    "0:a:0",
                    "-map_metadata",
                    "-1",
                    "-map_metadata:s:a",
                    "-1",
                    "-map_chapters",
                    "-1",
                    "-c:a",
                    "copy",
                    "-f",
                    "mp4",
                    str(FD_DIRECTORY / "1"),
                ],
                stdin=source,
                stdout=audio,
                stderr=subprocess.DEVNULL,
                env={},
                check=True,
                timeout=deadline.remaining(),
            )
            audio.seek(0)
            return audio.read()
    except subprocess.TimeoutExpired:
        raise TranscribeError("Audio extraction timed out") from None
    except (OSError, subprocess.CalledProcessError):
        raise TranscribeError("Could not extract audio from video note") from None
