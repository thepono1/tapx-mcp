"""tapx <url> [--json] [--lang en] [--stt] [--no-cache] | tapx serve [--port 3012]"""

from __future__ import annotations

import argparse
import json
import sys

from .engine import TranscribeError, transcribe


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["serve"]:
        sp = argparse.ArgumentParser(prog="tapx serve")
        sp.add_argument("--host", default="127.0.0.1")
        sp.add_argument("--port", type=int, default=3012)
        a = sp.parse_args(argv[1:])
        import uvicorn

        uvicorn.run("tapx.server:app", host=a.host, port=a.port)
        return 0

    p = argparse.ArgumentParser(prog="tapx", description="Transcribe a video URL.")
    p.add_argument("url")
    p.add_argument("--json", action="store_true", help="print the full result as JSON")
    p.add_argument("--lang", default="en")
    p.add_argument(
        "--stt", action="store_true", help="skip captions, force speech-to-text"
    )
    p.add_argument("--no-cache", action="store_true")
    a = p.parse_args(argv)
    try:
        r = transcribe(a.url, lang=a.lang, force_stt=a.stt, use_cache=not a.no_cache)
    except (TranscribeError, ValueError) as e:
        print(f"tapx: {e}", file=sys.stderr)
        for line in getattr(e, "attempts", []):
            print(f"  - {line}", file=sys.stderr)
        return 1
    print(json.dumps(r, indent=2) if a.json else r["text"])
    print(
        f"[{r['method']}{', cached' if r['cached'] else ''}, {r['elapsed_sec']}s]",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
