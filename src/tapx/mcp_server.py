"""MCP plugin over stdio: runs on the user's own machine, with their own connection and keys."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from .engine import TranscribeError, transcribe
from .urls import validate_public_url

PAGE_CHARS = 40_000  # about 10k tokens, inside common client result limits

server = MCPServer("tapx")


@server.tool()
def transcribe_video(url: str, lang: str = "en", offset: int = 0) -> dict[str, Any]:
    """Transcribe a video or audio URL. Set lang to the spoken language
    (for example "es"). Long transcripts come in pages: when
    next_offset is not null, call again with it as offset."""
    if offset < 0:
        raise ValueError("offset must be 0 or more")
    try:
        r = transcribe(validate_public_url(url), lang=lang)
    except TranscribeError as e:
        raise ValueError(f"{e}: {'; '.join(e.attempts)}"[:1000]) from e
    end = offset + PAGE_CHARS
    return {
        "text": r["text"][offset:end],
        "next_offset": end if end < len(r["text"]) else None,
        "total_chars": len(r["text"]),
        "title": r["title"],
        "method": r["method"],
        "lang": r["lang"],
    }


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
