"""从 WAV 提取 PCM 及时长。"""

from __future__ import annotations

import struct

from src.speech.asr import AsrError


def pcm16_mono_from_wav(audio_bytes: bytes) -> tuple[bytes, int]:
    """解析标准 PCM WAV，返回 (pcm_bytes, sample_rate)。"""
    if len(audio_bytes) < 44 or audio_bytes[:4] != b"RIFF" or audio_bytes[8:12] != b"WAVE":
        raise AsrError("需要 16k 单声道 WAV，请使用页面麦克风录音")

    offset = 12
    fmt_found = False
    data_offset = 0
    data_size = 0
    channels = 0
    sample_rate = 0
    bits = 0

    while offset + 8 <= len(audio_bytes):
        chunk_id = audio_bytes[offset : offset + 4]
        chunk_size = struct.unpack_from("<I", audio_bytes, offset + 4)[0]
        chunk_start = offset + 8
        if chunk_id == b"fmt ":
            if chunk_size < 16:
                raise AsrError("WAV fmt 块损坏")
            audio_format, channels, sample_rate, _, _, bits = struct.unpack_from(
                "<HHIIHH", audio_bytes, chunk_start
            )
            if audio_format != 1:
                raise AsrError("仅支持 PCM WAV")
            fmt_found = True
        elif chunk_id == b"data":
            data_offset = chunk_start
            data_size = chunk_size
            break
        offset = chunk_start + chunk_size + (chunk_size % 2)

    if not fmt_found or not data_size:
        raise AsrError("WAV 缺少 fmt 或 data 块")
    if channels != 1:
        raise AsrError("需要单声道 WAV")
    if bits != 16:
        raise AsrError("需要 16bit PCM")

    pcm = audio_bytes[data_offset : data_offset + data_size]
    if not pcm:
        raise AsrError("音频为空")
    return pcm, sample_rate


def wav_duration_ms(audio_bytes: bytes) -> int:
    """根据 WAV data 块估算时长（毫秒）。"""
    pcm, sample_rate = pcm16_mono_from_wav(audio_bytes)
    if sample_rate <= 0:
        raise AsrError("WAV 采样率无效")
    return max(1, int(len(pcm) / 2 / sample_rate * 1000))
