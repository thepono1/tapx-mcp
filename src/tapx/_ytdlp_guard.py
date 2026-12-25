"""Runs yt-dlp with DNS limited to public addresses, so a redirect cannot reach the local network."""

import ipaddress
import os
import socket
import urllib.request
from urllib.parse import urlparse

_resolve = socket.getaddrinfo
_proxies = {
    urlparse(p if "://" in p else f"http://{p}").hostname
    for p in [os.environ.get("TAPX_PROXY", ""), *urllib.request.getproxies().values()]
    if p
}


def public_only(host, *args, **kwargs):
    infos = _resolve(host, *args, **kwargs)
    name = host.decode() if isinstance(host, bytes) else host
    if name not in _proxies:
        for info in infos:
            if not ipaddress.ip_address(info[4][0].split("%")[0]).is_global:
                raise socket.gaierror(f"blocked non-public address for {name}")
    return infos


if __name__ == "__main__":
    socket.getaddrinfo = public_only
    from yt_dlp import main

    main()
