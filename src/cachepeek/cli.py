"""Command line: cachepeek check, cachepeek demo."""
import argparse
import json
import re
import sys
from pathlib import Path

from .look import HeaderError, duration, headers, look, text, verdict


def load(path):
    return headers(sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8", errors="replace"))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cachepeek", description="Will people see an old copy of your page, and why?")
    sub = ap.add_subparsers(dest="do", required=True)
    c = sub.add_parser("check", help="read the headers of a response, such as the output of curl -sI")
    c.add_argument("response", help="file with the response headers, or - to paste them")
    c.add_argument("--after", default="0s", help="time since the copy was stored: 30s, 10m, 2h, 3d (0s)")
    c.add_argument("--request", help="file with the headers of the next request")
    c.add_argument("--first-request", help="file with the headers of the request the copy was stored for")
    c.add_argument("--reload", action="store_true", help="the next request is a reload that asks for a check")
    c.add_argument("--server-down", action="store_true", help="the server does not answer the next request")
    c.add_argument("--json", action="store_true")
    d = sub.add_parser("demo", help="show recorded cases and write demo/index.html")
    d.add_argument("--out", default="demo/index.html")
    a = ap.parse_args(argv)
    if a.do == "demo":
        from .demo import run
        return run(Path(a.out))
    try:
        line, response = load(a.response)
        m = re.match(r"HTTP/[\d.]+ (\d{3})", line)
        ask, request = load(a.request) if a.request else ("", {})
        _, first = load(a.first_request) if a.first_request else ("", request if not a.request else {k: v for k, v in request.items() if k not in ("cache-control", "pragma")})
        if a.reload:
            request = request | {"cache-control": "no-cache"}
        method = ask.split()[0] if ask and not ask.startswith("HTTP/") else "GET"
        answers, lines = look(response, int(m[1]) if m else 200, request, first, duration(a.after), method, a.server_down)
    except (OSError, HeaderError) as e:
        print(f"cachepeek: {e}", file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps({**{k: {"old copy": x.copy, "answer": verdict(x), "rule": x.rule, "steps": x.steps, "marks": sorted(x.marks)} for k, x in (("browser", answers[False]), ("shared", answers[True]))}, "caches": lines}, indent=1))
    else:
        print(text(answers, lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
