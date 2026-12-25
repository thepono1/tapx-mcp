"""transcribe(url): cache -> captions -> speech-to-text chain. The one function every surface calls."""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from pathlib import Path

from . import bias, captions, media, stt
from .urls import cache_key

_LANG_RE = re.compile(r"^[a-zA-Z]{2,3}(-[a-zA-Z0-9]{2,8})?$")


class TranscribeError(RuntimeError):
    def __init__(self, message: str, attempts: list[str]):
        super().__init__(message)
        self.attempts = attempts


def cache_dir() -> Path:
    return Path(os.environ.get("TAPX_CACHE_DIR", Path.home() / ".cache" / "tapx"))


def _cache_path(url: str, lang: str, force_stt: bool) -> Path:
    return cache_dir() / f"{cache_key(url)}.{lang}{'.stt' if force_stt else ''}.json"


def transcribe(
    url: str,
    lang: str = "en",
    force_stt: bool = False,
    use_cache: bool = True,
    backends: list[tuple[str, stt.Backend]] | None = None,
) -> dict:
    """Return {url, text, method, lang, segments, title, duration_sec, cached, attempts, elapsed_sec}.

    Raises TranscribeError (with every attempt's error) when nothing produced a transcript.
    """
    if not _LANG_RE.match(lang) or lang == "all":
        raise ValueError(f"bad language code: {lang!r}")
    t0 = time.time()
    cpath = _cache_path(url, lang, force_stt)
    if use_cache and cpath.exists():
        try:
            return {
                **json.loads(cpath.read_text()),
                "cached": True,
                "elapsed_sec": round(time.time() - t0, 3),
            }
        except (json.JSONDecodeError, OSError):
            cpath.unlink(missing_ok=True)  # corrupt entry: recompute rather than fail

    attempts: list[str] = []
    result = None
    if not force_stt:
        cap, errs = captions.fetch(url, lang)
        attempts += errs
        if cap:
            result = {
                "text": cap["text"],
                "method": f"captions:{cap['source']}",
                "lang": cap["lang"],
                "segments": cap["segments"],
                "title": None,
                "duration_sec": None,
            }

    if result is None:
        chain = stt.available() if backends is None else backends
        if not chain:
            raise TranscribeError(
                "no captions and no speech-to-text backend configured "
                "(set DEEPGRAM_API_KEY / GROQ_API_KEY / OPENAI_API_KEY or install tapx[local])",
                attempts,
            )
        try:
            info = media.meta(url)
        except Exception as e:
            attempts.append(f"meta: {str(e)[:160]}")
            info = {}
        nouns = bias.proper_nouns(info)
        with tempfile.TemporaryDirectory(prefix="tapx_") as td:
            try:
                audio = media.download_audio(url, Path(td))
            except Exception as e:
                raise TranscribeError(
                    f"could not download audio: {str(e)[:200]}",
                    attempts + [f"download: {e}"],
                ) from e
            for name, fn in chain:
                try:
                    text = fn(audio, nouns, lang)
                    if len(text.strip()) >= captions.MIN_USABLE_CHARS:
                        result = {
                            "text": text.strip(),
                            "method": name,
                            "lang": lang,
                            "segments": None,
                            "title": info.get("title"),
                            "duration_sec": info.get("duration_sec"),
                        }
                        break
                    attempts.append(f"{name}: empty transcript")
                except Exception as e:
                    attempts.append(f"{name}: {type(e).__name__}: {str(e)[:160]}")
        if result is None:
            raise TranscribeError("every backend failed", attempts)

    result = {"url": url, **result, "attempts": attempts}
    if use_cache:
        cpath.parent.mkdir(parents=True, exist_ok=True)
        tmp = cpath.with_suffix(".tmp")
        tmp.write_text(json.dumps(result))
        tmp.replace(
            cpath
        )  # atomic: a crash mid-write never leaves a half-written cache entry
    return {**result, "cached": False, "elapsed_sec": round(time.time() - t0, 3)}
