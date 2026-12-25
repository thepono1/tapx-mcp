"""URL handling: YouTube ids, cache keys, and the public-URL check used at the API boundary."""

from __future__ import annotations

import hashlib
import ipaddress
import re
import socket
from urllib.parse import urlparse

_YT_HOSTS = ("youtube.com", "youtu.be", "youtube-nocookie.com")
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
MAX_URL_LEN = 2048


def is_youtube(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in _YT_HOSTS)


def youtube_id(url: str) -> str | None:
    """11-char id from watch?v=, youtu.be/, /shorts/, /embed/, /live/, /v/, or a bare id."""
    s = url.strip()
    if _ID_RE.match(s):
        return s
    m = re.search(r"[?&]v=([A-Za-z0-9_-]{11})", s) or re.search(
        r"(?:youtu\.be/|/shorts/|/embed/|/live/|/v/)([A-Za-z0-9_-]{11})", s
    )
    return m.group(1) if m else None


def watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def cache_key(url: str) -> str:
    """Stable key: YouTube id when there is one, so every URL form of a video shares a cache entry."""
    vid = youtube_id(url) if is_youtube(url) or _ID_RE.match(url.strip()) else None
    return (
        f"yt-{vid}"
        if vid
        else "url-" + hashlib.sha256(url.strip().encode()).hexdigest()[:16]
    )


def validate_public_url(url: str) -> str:
    """Reject anything that is not an http(s) URL pointing at a public host.

    The server hands URLs to yt-dlp, which will fetch whatever it is given, so a
    private address here would let a caller probe the host's internal network.
    """
    url = url.strip()
    if len(url) > MAX_URL_LEN:
        raise ValueError("URL too long")
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("URL must be http(s) with a host")
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise ValueError(f"Host does not resolve: {p.hostname}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global:
            raise ValueError(f"Host resolves to a non-public address: {p.hostname}")
    return url
