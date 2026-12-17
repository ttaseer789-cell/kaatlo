"""Tests for faster-whisper language detection, mismatch fallback, and Latin transcript reconciliation."""

from __future__ import annotations

import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from kaatlo_pipeline.config import PipelineSettings
from kaatlo_pipeline.transcribe import transcribe_audio


def _write_dummy_wav(path: Path) -> None:
    samples = np.zeros(16000, dtype=np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(samples.tobytes())


class _FakeSegment:
    def __init__(self, text: str, start: float = 0.0, end: float = 2.0, prob: float = 0.92) -> None:
        self.text = text
        self.start = start
        self.end = end
        self.words = [
            SimpleNamespace(word=tok, start=start + idx * 0.3, end=start + (idx + 1) * 0.3, probability=prob)
            for idx, tok in enumerate(text.split())
        ]


def test_arabic_selected_on_urdu_audio_falls_back_to_detected_urdu(monkeypatch, tmp_path: Path):
    wav_path = tmp_path / "urdu.wav"
    _write_dummy_wav(wav_path)

    transcribe_calls: list[dict] = []

    class _FakeWhisperModel:
        def __init__(self, *args, **kwargs):
            pass

        def detect_language(self, audio=None, vad_filter=False):
            return ("ur", 0.91, [("ur", 0.91), ("hi", 0.05), ("ar", 0.02)])

        def transcribe(self, audio, language=None, **kwargs):
            transcribe_calls.append({"language": language})
            info = SimpleNamespace(language="ur", language_probability=1.0, duration=4.0)
            return ([_FakeSegment("پہلے بنیادی اصول مضبوط کریں۔")], info)

    monkeypatch.setattr("faster_whisper.WhisperModel", _FakeWhisperModel)

    res = transcribe_audio(wav_path, language="ar", settings=PipelineSettings(_env_file=None))
    # Must NOT force Arabic decoder when speech is clearly Urdu
    assert transcribe_calls == [{"language": "ur"}]
    assert res.language == "ur"
    assert res.language_probability == 0.91
    assert res.language_confidence == 0.91
    assert res.low_confidence_warning is not None
    assert "conflicted" in res.low_confidence_warning.lower()


def test_low_conf_hindi_tag_with_english_latin_text_reconciles_to_english(monkeypatch, tmp_path: Path):
    wav_path = tmp_path / "en_accent.wav"
    _write_dummy_wav(wav_path)

    class _FakeWhisperModel:
        def __init__(self, *args, **kwargs):
            pass

        def detect_language(self, audio=None, vad_filter=False):
            return ("hi", 0.37, [("hi", 0.37), ("en", 0.35), ("ur", 0.12)])

        def transcribe(self, audio, language=None, **kwargs):
            info = SimpleNamespace(language="hi", language_probability=0.37, duration=5.0)
            return ([_FakeSegment("So these are the disadvantages of tuning computer science.")], info)

    monkeypatch.setattr("faster_whisper.WhisperModel", _FakeWhisperModel)

    res = transcribe_audio(wav_path, language="auto", settings=PipelineSettings(_env_file=None))
    assert res.language == "en"
    assert res.language_probability == 0.37


def test_matching_selected_language_keeps_real_detected_confidence(monkeypatch, tmp_path: Path):
    wav_path = tmp_path / "urdu_match.wav"
    _write_dummy_wav(wav_path)

    class _FakeWhisperModel:
        def __init__(self, *args, **kwargs):
            pass

        def detect_language(self, audio=None, vad_filter=False):
            return ("ur", 0.88, [("ur", 0.88), ("en", 0.06)])

        def transcribe(self, audio, language=None, **kwargs):
            # Forced decode in faster-whisper sets info.language_probability = 1.0,
            # so we must preserve real probed confidence (0.88) instead.
            info = SimpleNamespace(language=language or "ur", language_probability=1.0, duration=4.0)
            return ([_FakeSegment("یہ بات سمجھنا ضروری ہے۔")], info)

    monkeypatch.setattr("faster_whisper.WhisperModel", _FakeWhisperModel)

    res = transcribe_audio(wav_path, language="ur", settings=PipelineSettings(_env_file=None))
    assert res.language == "ur"
    assert res.language_probability == 0.88
    assert res.language_confidence == 0.88
