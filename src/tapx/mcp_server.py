"""MCP plugin. Runs over stdio on the user's own machine, with their own connection and keys.

For chat apps that need a web address (ChatGPT, claude.ai), set TAPX_MCP_PATH to serve HTTP instead.
"""

from __future__ import annotations

import os
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations

from .engine import TranscribeError, transcribe
from .urls import validate_public_url

PAGE_CHARS = 40_000  # about 10k tokens, inside common client result limits

server = MCPServer("tapx")


@server.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=True))
def transcribe_video(url: str, lang: str = "en", offset: int = 0) -> dict[str, Any]:
    """Transcribe a video or audio URL. Set lang to the spoken language
    (for example "es"). Long transcripts come in pages: when
    next_offset is not null, call again with it as offset."""
    if offset < 0:
        raise ToolError("offset must be 0 or more")
    try:
        r = transcribe(validate_public_url(url), lang=lang)
    except ValueError as e:
        raise ToolError(str(e)) from e
    except TranscribeError as e:
        raise ToolError(f"{e}: {'; '.join(e.attempts)}"[:1000]) from e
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
    path = os.environ.get("TAPX_MCP_PATH")
    if not path:
        server.run()
        return
    # shortcut: the unguessable path is the only access control, add OAuth before sharing it with other people
    if len(path) < 33 or not path.startswith("/"):
        raise SystemExit("TAPX_MCP_PATH must be / plus at least 32 random characters")
    server.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=int(os.environ.get("TAPX_MCP_PORT", "3013")),
        streamable_http_path=path,
        stateless_http=True,
        json_response=True,
        # the Host header is the public tunnel name; the secret path already stops DNS rebinding
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )


if __name__ == "__main__":
    main()
