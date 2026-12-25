"""yt-dlp wrapper: metadata, caption tracks, audio download and chunking.

Network identity is configured by env so every install shares one code path:
  TAPX_PROXY                 proxy URL for every YouTube request
  TAPX_COOKIES_FILE          Netscape cookies.txt for yt-dlp
  TAPX_COOKIES_FROM_BROWSER  e.g. "chrome" (single-user installs only)
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_COMMON = [
    "--ignore-config",
    "--no-playlist",
    "--playlist-items",
    "1",
    "--no-warnings",
    "--no-progress",
    "--retries",
    "5",
    "--extractor-retries",
    "3",
]
_RETRY_BACKOFF = (4, 12)  # YouTube 429s the subtitle endpoint under bursts


def _identity_args() -> list[str]:
    args = []
    if os.environ.get("TAPX_PROXY"):
        args += ["--proxy", os.environ["TAPX_PROXY"]]
    if os.environ.get("TAPX_COOKIES_FILE"):
        args += ["--cookies", os.environ["TAPX_COOKIES_FILE"]]
    elif os.environ.get("TAPX_COOKIES_FROM_BROWSER"):
        args += ["--cookies-from-browser", os.environ["TAPX_COOKIES_FROM_BROWSER"]]
    return args


def ytdlp(url: str, *args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    cmd = [sys.executable, "-m", "tapx._ytdlp_guard", *_COMMON, *_identity_args()]
    try:
        return subprocess.run(
            [*cmd, *args, "--", url], capture_output=True, text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        # from None: the original message holds the full command, proxy password included
        raise RuntimeError(f"yt-dlp timed out after {timeout}s") from None


def meta(url: str) -> dict:
    fmt = "%(title)s\t%(uploader)s\t%(channel)s\t%(duration)s\t%(description).800s"
    out = ytdlp(url, "--skip-download", "--print", fmt, timeout=60)
    if out.returncode != 0:
        raise RuntimeError(f"yt-dlp metadata failed: {out.stderr.strip()[-300:]}")
    title, uploader, channel, dur, desc = (out.stdout.split("\t") + [""] * 5)[:5]
    try:
        duration = float(dur) if dur not in ("", "NA") else None
    except ValueError:
        duration = None
    return {
        "title": title.strip(),
        "uploader": uploader.strip(),
        "channel": channel.strip(),
        "duration_sec": duration,
        "description": desc.strip(),
    }


def caption_json3(url: str, lang: str) -> tuple[str | None, str | None]:
    """Fetch ONE caption track as json3 (one track avoids bulk-fetch 429s). Returns (json, lang)."""
    with tempfile.TemporaryDirectory(prefix="tapx_sub_") as td:
        files: list[Path] = []
        for attempt in range(len(_RETRY_BACKOFF) + 1):
            proc = ytdlp(
                url,
                "--write-auto-subs",
                "--write-subs",
                "--sub-langs",
                lang,
                "--sub-format",
                "json3",
                "--skip-download",
                "-o",
                str(Path(td) / "%(id)s"),
            )
            files = sorted(Path(td).glob("*.json3"))
            transient = "429" in proc.stderr or "not a bot" in proc.stderr.lower()
            if files or not transient or attempt == len(_RETRY_BACKOFF):
                break
            time.sleep(_RETRY_BACKOFF[attempt])
        if not files:
            return None, None

        def score(
            p: Path,
        ) -> tuple:  # exact lang, then human track over "-orig" machine track
            n = p.name.lower()
            return (
                f".{lang.lower()}." in n or f".{lang.lower()}-" in n,
                "-orig" not in n,
                -len(n),
            )

        best = max(files, key=score)
        stem = best.name[: -len(".json3")]
        actual = stem.split(".", 1)[1].replace("-orig", "") if "." in stem else lang
        return best.read_text(encoding="utf-8"), actual


def download_audio(url: str, workdir: Path) -> Path:
    out = ytdlp(
        url,
        "-x",
        "--audio-format",
        "mp3",
        "--audio-quality",
        "5",
        "-o",
        str(workdir / "audio.%(ext)s"),
        timeout=1800,
    )
    audio = workdir / "audio.mp3"
    if out.returncode != 0 or not audio.exists():
        raise RuntimeError(f"audio download failed: {out.stderr.strip()[-300:]}")
    return audio


def chunk_audio(audio: Path, seconds: int = 600) -> list[Path]:
    """10-min mp3 chunks keep each upload under the 25 MB Groq/OpenAI file limit."""
    cdir = audio.parent / "chunks"
    cdir.mkdir(exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-i",
            str(audio),
            "-f",
            "segment",
            "-segment_time",
            str(seconds),
            "-c",
            "copy",
            str(cdir / "chunk_%03d.mp3"),
            "-y",
            "-loglevel",
            "error",
        ],
        check=True,
        timeout=600,
    )
    return sorted(cdir.glob("chunk_*.mp3"))
