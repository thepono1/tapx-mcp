import json
import os

import pytest
from fastapi.testclient import TestClient

from tapx import bias, captions, engine, media
from tapx.urls import cache_key, validate_public_url, youtube_id

SHORT = "https://youtube.com/shorts/PSdjaUhuhyo"
LONG_TEXT = "a real transcript that is long enough to count"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("TAPX_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("TAPX_API_KEYS", raising=False)
    monkeypatch.setattr(
        media,
        "meta",
        lambda url: {"title": "Professor Jiang on Iran", "duration_sec": 60},
    )
    monkeypatch.setattr(
        media,
        "download_audio",
        lambda url, d: (d / "audio.mp3").write_bytes(b"x") or d / "audio.mp3",
    )


@pytest.mark.parametrize(
    "url",
    [
        SHORT,
        "https://www.youtube.com/watch?v=PSdjaUhuhyo&t=3",
        "https://youtu.be/PSdjaUhuhyo",
        "https://m.youtube.com/embed/PSdjaUhuhyo",
    ],
)
def test_every_youtube_form_shares_one_cache_key(url):
    assert youtube_id(url) == "PSdjaUhuhyo"
    assert cache_key(url) == "yt-PSdjaUhuhyo"


def test_non_youtube_key_is_hashed_and_not_confused_with_youtube():
    assert cache_key("https://www.tiktok.com/@a/video/123").startswith("url-")
    assert cache_key("https://evil.com/?v=PSdjaUhuhyo").startswith("url-")


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/x",
        "http://localhost:8080",
        "http://169.254.169.254/latest",
        "http://10.0.0.5/a",
        "file:///etc/passwd",
        "ftp://example.com/a",
        "http://[::1]/",
    ],
)
def test_private_and_non_http_urls_are_rejected(url):
    with pytest.raises(ValueError):
        validate_public_url(url)


def test_proper_nouns_come_from_title_first_and_skip_stopwords():
    nouns = bias.proper_nouns(
        {"title": "The Diary: Professor Jiang on Iran", "uploader": "Steven Bartlett"}
    )
    assert nouns[:3] == ["Diary", "Professor", "Jiang"]
    assert "The" not in nouns and "Bartlett" in nouns


def test_captions_win_and_skip_stt(monkeypatch):
    monkeypatch.setattr(
        captions,
        "fetch",
        lambda u, l: (
            {
                "source": "youtube-transcript-api",
                "lang": "en",
                "segments": [],
                "text": LONG_TEXT,
            },
            [],
        ),
    )
    called = []
    r = engine.transcribe(SHORT, backends=[("boom", lambda *a: called.append(1))])
    assert r["method"] == "captions:youtube-transcript-api" and r["text"] == LONG_TEXT
    assert not called


def test_stt_chain_falls_through_failures_and_passes_hints(monkeypatch):
    monkeypatch.setattr(captions, "fetch", lambda u, l: (None, ["captions/api: empty"]))
    seen = {}

    def bad(audio, nouns, lang):
        raise RuntimeError("429 rate limited")

    def good(audio, nouns, lang):
        seen.update(nouns=nouns, lang=lang)
        return LONG_TEXT

    r = engine.transcribe(
        SHORT, lang="en", backends=[("a", bad), ("b", lambda *x: "  "), ("c", good)]
    )
    assert r["method"] == "c"
    assert "Jiang" in seen["nouns"] and seen["lang"] == "en"
    assert [a.split(":")[0] for a in r["attempts"]] == ["captions/api", "a", "b"]


def test_all_backends_failing_raises_with_every_attempt(monkeypatch):
    monkeypatch.setattr(captions, "fetch", lambda u, l: (None, ["captions/api: empty"]))
    with pytest.raises(engine.TranscribeError) as ei:
        engine.transcribe(
            SHORT,
            backends=[("a", lambda *x: (_ for _ in ()).throw(RuntimeError("down")))],
        )
    assert len(ei.value.attempts) == 2


def test_no_backends_gives_actionable_error(monkeypatch):
    monkeypatch.setattr(captions, "fetch", lambda u, l: (None, []))
    with pytest.raises(engine.TranscribeError, match="DEEPGRAM_API_KEY"):
        engine.transcribe(SHORT, backends=[])


def test_second_call_is_cached_and_corrupt_cache_recomputes(monkeypatch):
    calls = []
    monkeypatch.setattr(
        captions,
        "fetch",
        lambda u, l: calls.append(1)
        or ({"source": "x", "lang": "en", "segments": [], "text": LONG_TEXT}, []),
    )
    assert engine.transcribe(SHORT)["cached"] is False
    assert (
        engine.transcribe("https://youtu.be/PSdjaUhuhyo")["cached"] is True
    )  # other URL form, same video
    assert len(calls) == 1
    engine._cache_path(SHORT, "en", False).write_text("{not json")
    assert engine.transcribe(SHORT)["cached"] is False and len(calls) == 2


def test_bad_language_code_rejected():
    with pytest.raises(ValueError):
        engine.transcribe(SHORT, lang="en; rm -rf /")


def test_server_auth_and_boundary(monkeypatch):
    from tapx import server

    monkeypatch.setattr(
        server, "transcribe", lambda url, **k: {"text": LONG_TEXT, "url": url}
    )
    c = TestClient(server.app)
    assert (
        c.post("/v1/transcribe", json={"url": SHORT}).status_code == 200
    )  # open when no keys set
    monkeypatch.setenv("TAPX_API_KEYS", "k1, k2")
    assert c.post("/v1/transcribe", json={"url": SHORT}).status_code == 401
    assert (
        c.post(
            "/v1/transcribe",
            json={"url": SHORT},
            headers={"Authorization": "Bearer nope"},
        ).status_code
        == 401
    )
    ok = c.post(
        "/v1/transcribe", json={"url": SHORT}, headers={"Authorization": "Bearer k2"}
    )
    assert ok.status_code == 200 and ok.json()["text"] == LONG_TEXT
    bad = c.post(
        "/v1/transcribe",
        json={"url": "http://169.254.169.254/"},
        headers={"Authorization": "Bearer k1"},
    )
    assert bad.status_code == 422
    assert c.get("/health").json()["ok"] is True


def test_server_maps_total_failure_to_502(monkeypatch):
    from tapx import server

    def fail(url, **k):
        raise engine.TranscribeError("every backend failed", ["a: down"])

    monkeypatch.setattr(server, "transcribe", fail)
    r = TestClient(server.app).post("/v1/transcribe", json={"url": SHORT})
    assert r.status_code == 502 and r.json()["detail"]["attempts"] == ["a: down"]


def test_timeout_error_hides_proxy_password(monkeypatch):
    def slow(cmd, **kw):
        raise media.subprocess.TimeoutExpired(cmd, 1)

    monkeypatch.setenv("TAPX_PROXY", "http://user:hunter2@proxy.test:1")
    monkeypatch.setattr(media.subprocess, "run", slow)
    with pytest.raises(RuntimeError) as e:
        media.ytdlp("https://x.test/v")
    assert "hunter2" not in str(e.value) and e.value.__suppress_context__


def test_ytdlp_cannot_reach_a_private_address():
    out = media.ytdlp("http://127.0.0.1:9/x.mp4", "--retries", "0", timeout=60)
    assert out.returncode != 0 and "blocked non-public address" in out.stderr
