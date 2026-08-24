"""语音能力：整段音频转写。实时流式 ASR 不在此模块。"""

from src.speech.asr import AsrError, transcribe_audio

__all__ = ["AsrError", "transcribe_audio"]
