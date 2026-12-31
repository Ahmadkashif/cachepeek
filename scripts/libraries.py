"""Ask an existing library the same questions. Run it with: uv run --with hishel==2.1.0 python scripts/libraries.py"""
import json
import re
import time
import uuid
from email.utils import formatdate
from pathlib import Path

from hishel import CacheOptions, FromCache, Headers, IdleClient, Request, Response
from hishel._core import _spec as spec
from hishel._core.models import Entry

ROOT = Path(__file__).parent.parent
clock = [time.time()]
spec.time = type("Clock", (), {"time": staticmethod(lambda: clock[0])})


def real(headers, now):
    """Turn the record's [now - 60] into a real date."""
    put = lambda m: formatdate(now + int(m[2] or 0) * (-1 if m[1] == "-" else 1), usegmt=True)
    return Headers({k: re.sub(r"\[now(?: ([+-]) (\d+)(?: rfc850)?)?\]", put, v) for k, v in headers.items()})


def shows(c, shared, start):
    options, url = CacheOptions(shared=shared, supported_methods=["GET", "HEAD", "POST"], allow_stale=False), "https://example.com/"
    clock[0] = start
    first = Request(c["first"][0], url, real(c["first"][1], start))
    response = Response(c["status"], real({"date": "[now]"} | c["response"], start))
    miss = IdleClient(options=options).next(first, [])
    state = miss.next(response)
    if isinstance(state, spec.InvalidateEntries):
        state = state.next()
    if not isinstance(state, spec.StoreAndUse):
        return False
    clock[0] = start + c["after"]
    entry = Entry(uuid.uuid4(), first, state.response)
    return isinstance(IdleClient(options=options).next(Request(c["next"][0], url, real(c["next"][1], start)), [entry]), FromCache)


cases, start, out, bad = json.loads((ROOT / "data/cases.json").read_text()), float(int(time.time())), {}, 0
for name, c in cases.items():
    try:
        out[name] = [shows(c, False, start), shows(c, True, start)]
    except (ValueError, OverflowError, OSError) as e:
        bad += 1
        out[name] = [False, False]
        print("stopped with an error:", name if c["half"] == "dev" else "(kept aside)", e)
(ROOT / "data/libraries.json").write_text(json.dumps({"hishel": out}))
print(len(out), "cases,", bad, "errors")
