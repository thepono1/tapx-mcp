"""HTTP API. Same code self-hosted and hosted.

  POST /v1/transcribe  {"url": "...", "lang": "en", "force_stt": false}
  GET  /health

Auth: set TAPX_API_KEYS="key1,key2" to require `Authorization: Bearer <key>`. Unset means open,
which is the self-host default on a private network.
"""

from __future__ import annotations

import hmac
import os

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from . import __version__, stt
from .engine import TranscribeError, transcribe
from .urls import validate_public_url

app = FastAPI(title="tapx", version=__version__)


class TranscribeIn(BaseModel):
    url: str = Field(max_length=2048)
    lang: str = Field(default="en", max_length=16)
    force_stt: bool = False


def require_key(authorization: str | None = Header(default=None)) -> None:
    keys = [
        k.strip() for k in os.environ.get("TAPX_API_KEYS", "").split(",") if k.strip()
    ]
    if not keys:
        return
    given = (authorization or "").removeprefix("Bearer ").strip()
    if not any(hmac.compare_digest(given.encode(), k.encode()) for k in keys):
        raise HTTPException(status_code=401, detail="invalid or missing API key")


@app.get("/health")
def health() -> dict:
    return {
        "ok": True,
        "version": __version__,
        "backends": [n for n, _ in stt.available()],
    }


# shortcut: synchronous request (Deepgram does 2h of audio in ~45s), add a job queue + webhooks for the hosted tier
@app.post("/v1/transcribe", dependencies=[Depends(require_key)])
def transcribe_endpoint(body: TranscribeIn) -> dict:
    try:
        # shortcut: yt-dlp re-resolves DNS after this check (rebinding window), run the worker on an egress-filtered network when hosted
        url = validate_public_url(body.url)
        return transcribe(url, lang=body.lang, force_stt=body.force_stt)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except TranscribeError as e:
        raise HTTPException(
            status_code=502, detail={"error": str(e), "attempts": e.attempts}
        ) from e
