"""Validate a bounded, canonical PCM WAV payload without a general-purpose decoder."""
import struct

from fastapi import HTTPException

SAMPLE_RATE = 16_000
MAX_SECONDS = 30
HEADER_SIZE = 44
MAX_VOICE_BYTES = HEADER_SIZE + SAMPLE_RATE * 2 * MAX_SECONDS
WAV_HEADER = struct.Struct("<4sI4s4sIHHIIHH4sI")


def voice_duration_ms(audio: bytes, byte_limit: int, *, seconds: int = MAX_SECONDS) -> int:
    length = len(audio)
    if length > min(HEADER_SIZE + SAMPLE_RATE * 2 * seconds, byte_limit):
        raise HTTPException(413, "Recording exceeds the audio size or duration limit.")
    if length > HEADER_SIZE and length % 2 == 0:
        samples_bytes = length - HEADER_SIZE
        expected = (b"RIFF", length - 8, b"WAVE", b"fmt ", 16, 1, 1,
                    SAMPLE_RATE, SAMPLE_RATE * 2, 2, 16, b"data", samples_bytes)
        if WAV_HEADER.unpack_from(audio) == expected:
            return (samples_bytes * 1000 + SAMPLE_RATE * 2 - 1) // (SAMPLE_RATE * 2)
    raise HTTPException(422, f"Choose a valid mono 16 kHz PCM recording of up to {seconds} seconds.")
