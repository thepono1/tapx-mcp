import asyncio

import pytest

from mcp import Client

from tapx import mcp_server


def call(args):
    async def go():
        async with Client(mcp_server.server) as c:
            return await c.call_tool("transcribe_video", args)

    return asyncio.run(go())


def test_pages_long_transcript(monkeypatch):
    text = "a" * mcp_server.PAGE_CHARS + "bc"
    monkeypatch.setattr(mcp_server, "validate_public_url", lambda u: u)
    monkeypatch.setattr(
        mcp_server, "transcribe", lambda u, lang: {"text": text, "title": None, "method": "x", "lang": "en"}
    )
    first = call({"url": "https://x.test/v"}).structured_content
    assert first["next_offset"] == mcp_server.PAGE_CHARS
    last = call({"url": "https://x.test/v", "offset": first["next_offset"]}).structured_content
    assert (last["text"], last["next_offset"]) == ("bc", None)


def test_rejects_private_address():
    r = call({"url": "http://127.0.0.1/x"})
    assert r.is_error and "non-public" in r.content[0].text


def test_http_mode_refuses_a_guessable_path(monkeypatch):
    monkeypatch.setenv("TAPX_MCP_PATH", "/mcp")
    with pytest.raises(SystemExit):
        mcp_server.main()
