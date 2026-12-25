"""Speech-to-text backends. Each takes an mp3 and proper-noun hints and returns text, or raises.

Order (benchmarked on a 2h11m video): Deepgram nova-3 (~30-45s, diarized) -> Groq whisper-large-v3
(free tier, 7200 audio-s/hr cap) -> OpenAI whisper-1 -> local Whisper (free, slow, no network).
A backend is available when its key is set; local is available when its library is installed.
"""

from __future__ import annotations

import importlib.util
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

import httpx

from . import bias, media

Backend = Callable[
    [Path, list[str], str], str
]  # (audio, proper nouns, language) -> text


def deepgram(audio: Path, nouns: list[str], lang: str) -> str:
    params = [
        ("model", "nova-3"),
        ("punctuate", "true"),
        ("smart_format", "true"),
        ("paragraphs", "true"),
        ("diarize", "true"),
        ("language", lang),
    ]
    params += [("keyterm", n) for n in nouns]
    r = httpx.post(
        "https://api.deepgram.com/v1/listen",
        params=params,
        headers={
            "Authorization": f"Token {os.environ['DEEPGRAM_API_KEY']}",
            "Content-Type": "audio/mpeg",
        },
        content=audio.read_bytes(),
        timeout=900,
    )
    r.raise_for_status()
    alt = r.json()["results"]["channels"][0]["alternatives"][0]
    return (alt.get("paragraphs") or {}).get("transcript") or alt["transcript"]


def _openai_compatible(base: str, key_env: str, model: str) -> Backend:
    def run(audio: Path, nouns: list[str], lang: str) -> str:
        chunks = media.chunk_audio(audio)
        hint = bias.prompt(nouns)[:500]

        def one(p: Path) -> str:
            r = httpx.post(
                f"{base}/audio/transcriptions",
                headers={"Authorization": f"Bearer {os.environ[key_env]}"},
                files={"file": (p.name, p.read_bytes(), "audio/mpeg")},
                data={
                    "model": model,
                    "response_format": "text",
                    "prompt": hint,
                    "language": lang,
                },
                timeout=600,
            )
            r.raise_for_status()
            return r.text.strip()

        # every chunk must succeed: a transcript with a silent 10-minute hole is worse than a fallback
        with ThreadPoolExecutor(max_workers=min(14, len(chunks))) as ex:
            return "\n\n".join(ex.map(one, chunks))

    return run


groq = _openai_compatible(
    "https://api.groq.com/openai/v1", "GROQ_API_KEY", "whisper-large-v3"
)
openai = _openai_compatible("https://api.openai.com/v1", "OPENAI_API_KEY", "whisper-1")


def local(audio: Path, nouns: list[str], lang: str) -> str:
    hint = bias.prompt(nouns)[:200]
    if importlib.util.find_spec("mlx_whisper"):  # Apple Silicon GPU
        import mlx_whisper

        return mlx_whisper.transcribe(
            str(audio),
            initial_prompt=hint,
            verbose=False,
            language=lang,
            path_or_hf_repo="mlx-community/whisper-large-v3-turbo",
        )["text"].strip()
    from faster_whisper import WhisperModel

    model = WhisperModel(
        os.environ.get("TAPX_LOCAL_MODEL", "large-v3-turbo"), compute_type="int8"
    )
    segments, _ = model.transcribe(
        str(audio), initial_prompt=hint or None, vad_filter=True, language=lang
    )
    return " ".join(s.text.strip() for s in segments)


def available() -> list[tuple[str, Backend]]:
    chain = [
        ("deepgram:nova-3", "DEEPGRAM_API_KEY", deepgram),
        ("groq:whisper-large-v3", "GROQ_API_KEY", groq),
        ("openai:whisper-1", "OPENAI_API_KEY", openai),
    ]
    out = [(name, fn) for name, env, fn in chain if os.environ.get(env)]
    if os.environ.get("TAPX_LOCAL", "1") != "0" and (
        importlib.util.find_spec("mlx_whisper")
        or importlib.util.find_spec("faster_whisper")
    ):
        out.append(("local:whisper-large-v3-turbo", local))
    return out
