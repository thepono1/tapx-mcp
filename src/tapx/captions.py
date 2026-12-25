"""Captions-first: most YouTube videos already have a transcript, so fetch it (about 1.5s, free).

Engine order: youtube-transcript-api (fast, clean) then yt-dlp json3 (robust to 429s, any yt-dlp host).
"""

from __future__ import annotations

import json
import os
import re

from . import media
from .urls import is_youtube, watch_url, youtube_id

MIN_USABLE_CHARS = 20


def segments_to_text(segments: list[dict]) -> str:
    parts = [re.sub(r"\s+", " ", s["text"]).strip() for s in segments]
    return " ".join(p for p in parts if p)


def json3_to_segments(raw: str) -> list[dict]:
    out = []
    for ev in json.loads(raw).get("events", []):
        text = "".join(s.get("utf8", "") for s in ev.get("segs") or []).strip()
        if text:
            out.append(
                {
                    "text": text,
                    "start": ev.get("tStartMs", 0) / 1000.0,
                    "dur": ev.get("dDurationMs", 0) / 1000.0,
                }
            )
    return out


def _api_segments(video_id: str, lang: str) -> tuple[list[dict] | None, str | None]:
    from youtube_transcript_api import YouTubeTranscriptApi

    kwargs = {}
    if os.environ.get("TAPX_PROXY"):
        from youtube_transcript_api.proxies import GenericProxyConfig

        kwargs["proxy_config"] = GenericProxyConfig(
            http_url=os.environ["TAPX_PROXY"], https_url=os.environ["TAPX_PROXY"]
        )
    api = YouTubeTranscriptApi(**kwargs)
    try:
        fetched = api.fetch(video_id, languages=[lang])
    except Exception:
        fetched = next(
            iter(api.list(video_id))
        ).fetch()  # whatever language the video has
    segs = [{"text": s.text, "start": s.start, "dur": s.duration} for s in fetched]
    return segs, getattr(fetched, "language_code", lang)


def fetch(url: str, lang: str = "en") -> tuple[dict | None, list[str]]:
    """Return ({source, lang, segments, text}, errors) or (None, errors) when no usable captions exist."""
    errors: list[str] = []
    vid = youtube_id(url) if is_youtube(url) else None
    if vid:
        try:
            segs, actual = _api_segments(vid, lang)
            if segs and len(segments_to_text(segs)) >= MIN_USABLE_CHARS:
                return {
                    "source": "youtube-transcript-api",
                    "lang": actual,
                    "segments": segs,
                    "text": segments_to_text(segs),
                }, errors
            errors.append("captions/api: empty")
        except Exception as e:  # never let the fast path block the fallback
            errors.append(f"captions/api: {type(e).__name__}: {str(e)[:120]}")
    try:
        raw, actual = media.caption_json3(watch_url(vid) if vid else url, lang)
        if raw:
            segs = json3_to_segments(raw)
            if len(segments_to_text(segs)) >= MIN_USABLE_CHARS:
                return {
                    "source": "yt-dlp:json3",
                    "lang": actual,
                    "segments": segs,
                    "text": segments_to_text(segs),
                }, errors
        errors.append(f"captions/yt-dlp: no track for {lang}")
    except Exception as e:
        errors.append(f"captions/yt-dlp: {type(e).__name__}: {str(e)[:120]}")
    return None, errors
