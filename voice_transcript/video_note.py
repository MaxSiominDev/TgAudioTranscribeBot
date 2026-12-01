from io import BytesIO

import av

from voice_transcript.deadline import Deadline
from voice_transcript.errors import TranscribeError


def extract_audio(video: bytes, deadline: Deadline) -> bytes:
    remaining = deadline.remaining()
    if remaining <= 0:
        raise TranscribeError("Audio extraction timed out")

    audio = BytesIO()
    try:
        with av.open(BytesIO(video), format="mov", timeout=remaining) as source:
            if not source.streams.audio:
                raise TranscribeError("Video note has no audio stream")
            source_audio = source.streams.audio[0]
            with av.open(audio, mode="w", format="mp4") as output:
                output_audio = output.add_stream_from_template(source_audio)
                for packet in source.demux(source_audio):
                    if packet.dts is None:
                        continue
                    if deadline.expired():
                        raise TranscribeError("Audio extraction timed out")
                    packet.stream = output_audio
                    output.mux(packet)
    except av.FFmpegError:
        raise TranscribeError("Could not extract audio from video note") from None

    result = audio.getvalue()
    if not result:
        raise TranscribeError("Video note has no audio packets")
    return result
