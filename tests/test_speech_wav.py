"""WAV → PCM 解析。"""

from __future__ import annotations

import struct

import pytest

from src.speech.asr import AsrError
from src.speech.wav import pcm16_mono_from_wav


def _make_wav(pcm: bytes, sample_rate: int = 16000) -> bytes:
    channels = 1
    bits = 16
    byte_rate = sample_rate * channels * bits // 8
    block_align = channels * bits // 8
    data_size = len(pcm)
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,
        channels,
        sample_rate,
        byte_rate,
        block_align,
        bits,
        b"data",
        data_size,
    )
    return header + pcm


def test_pcm16_mono_from_wav_ok() -> None:
    pcm = struct.pack("<4h", 0, 100, -100, 200)
    wav = _make_wav(pcm, 16000)
    out, rate = pcm16_mono_from_wav(wav)
    assert rate == 16000
    assert out == pcm


def test_pcm16_mono_rejects_stereo() -> None:
    pcm = struct.pack("<8h", *([0] * 8))
    channels = 2
    bits = 16
    sample_rate = 16000
    byte_rate = sample_rate * channels * bits // 8
    block_align = channels * bits // 8
    data_size = len(pcm)
    wav = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,
        channels,
        sample_rate,
        byte_rate,
        block_align,
        bits,
        b"data",
        data_size,
    ) + pcm
    with pytest.raises(AsrError, match="单声道"):
        pcm16_mono_from_wav(wav)


def test_pcm16_mono_rejects_non_wav() -> None:
    with pytest.raises(AsrError, match="WAV"):
        pcm16_mono_from_wav(b"not-a-wav")
