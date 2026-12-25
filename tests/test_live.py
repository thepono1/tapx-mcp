"""Real network: run with `pytest -m live`. Uses the Short evaluated on 2026-11-28."""

import os

import pytest

from tapx import engine

pytestmark = pytest.mark.live
SHORT = "https://youtube.com/shorts/PSdjaUhuhyo"


def test_captions_path_on_real_short(tmp_path, monkeypatch):
    monkeypatch.setenv("TAPX_CACHE_DIR", str(tmp_path))
    r = engine.transcribe(SHORT)
    assert r["method"].startswith("captions:")
    assert "Micro Center" in r["text"] and "Intel" in r["text"]


@pytest.mark.skipif(
    not os.environ.get("DEEPGRAM_API_KEY"), reason="needs DEEPGRAM_API_KEY"
)
def test_stt_path_on_real_short(tmp_path, monkeypatch):
    monkeypatch.setenv("TAPX_CACHE_DIR", str(tmp_path))
    r = engine.transcribe(SHORT, force_stt=True)
    assert r["method"].startswith("deepgram")
    assert "intel" in r["text"].lower()
