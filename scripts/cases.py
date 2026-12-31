"""Turn the recorded traces of http-tests/cache-tests into plain cases.

A case is: the first response from the server, the seconds until the second request, that request, and for every
cache whether it showed the old copy. Only JSON is read from the traces. Nothing downloaded is run.
Tests are put into two halves by a hash of their family name, so that near copies stay together.
"""
import hashlib
import json
import zipfile

from cachepeek.near import CACHES, DATA, family
from readtests import ZIP, read

NOISE = {"req-num", "server-request-count", "content-length", "connection", "keep-alive", "content-type"}


def half(name):
    return "dev" if hashlib.sha256(family(name).encode()).digest()[0] % 2 else "test"


def own(headers, keep=()):
    return {k: v for k, v in headers.items() if k not in NOISE or k in keep}


def shown(trace):
    """True if request 2 got the old copy, False if not, None if the record does not say."""
    c, o = trace.get("client", []), {x["n"]: x for x in trace.get("origin", [])}
    if len(c) < 2 or not c[0] or not c[1] or "res" not in c[0] or "res" not in c[1] or 1 not in o or "res" not in o[1]:
        return None
    if c[0]["res"][1].get("server-request-count") != "1" or c[0]["res"][0] != o[1]["res"][0]:
        return None
    status, headers = c[1]["res"]
    count = headers.get("server-request-count")
    if status == 304:
        return 2 not in o
    if count == "1":
        return 2 not in o or o[2].get("res", [0])[0] != 304
    return False


RELEVANT = {"cache-control", "expires", "age", "date", "last-modified", "etag", "vary", "pragma", "cdn-cache-control", "surrogate-control", "set-cookie", "authorization", "connection", "content-range", "clear-site-data", "transfer-encoding", "warning"}


def once(cases):
    """Keep one of the cases that look the same to a cache. Which one is kept does not depend on what caches did."""
    seen, out = set(), {}
    for name in sorted(cases):
        c = cases[name]
        h = {k: "x" if k == "etag" else v for k, v in c["response"].items() if k in RELEVANT}
        key = json.dumps([c["status"], h, c["first"], c["after"], c["next"]], sort_keys=True)
        if key not in seen:
            seen.add(key)
            out[name] = c
    return out


def build():
    z = zipfile.ZipFile(ZIP)
    root, plain, out, left = z.namelist()[0], read(), {}, {}
    for c in CACHES:
        for name, t in json.loads(z.read(f"{root}results/{c}.json"))["_traces"].items():
            if name in left:
                continue
            got = shown(t)
            if got is None:
                continue
            a, b = t["client"][0], t["client"][1]
            first = next(x for x in t["origin"] if x["n"] == 1)
            if a["req"][1] != b["req"][1]:
                left[name] = "another address"
            elif "cache" in b.get("reqOptions", {}):
                left[name] = "special browser setting"
            elif name.startswith("y2038-date"):
                left[name] = "the record does not keep its Date"
            if name in left:
                out.pop(name, None)
                continue
            if name not in out:
                headers = own(first["res"][1])
                for h in (plain.get(name) or {"requests": [{}]})["requests"][0].get("response_headers", []):
                    if h[0].lower() == "date" and isinstance(h[1], str):
                        headers["date"] = h[1]
                    elif h[0].lower() == "date" and h[1]:
                        headers["date"] = f"[now {'-' if h[1] < 0 else '+'} {abs(h[1])}]"
                out[name] = {"half": half(name), "status": first["res"][0], "response": headers, "first": [a["req"][0], own(a["req"][2])], "after": a.get("pause", 0) + b.get("delay", 0),
                             "next": [b["req"][0], own(b["req"][2])], "expected": (plain.get(name) or {"requests": [{}, {}]})["requests"][1].get("expected_type"), "kind": plain[name].get("kind", "required") if name in plain else None, "fails": False, "shown": {}}
            second = next((x for x in t["origin"] if x["n"] == 2), {})
            out[name]["fails"] |= bool(second.get("disconnect")) or 500 <= second.get("res", [0])[0] < 999
            out[name]["shown"][c] = got
    return out, left


if __name__ == "__main__":
    import collections
    cases, left = build()
    print(len(cases), 'before leaving out doubles')
    cases = once(cases)
    (ZIP.parent / "cases.json").write_text(json.dumps(cases, indent=1))
    ship = {n: {k: v for k, v in c.items() if k != "half"} for n, c in cases.items()}
    DATA.write_text("{\n" + ",\n".join(json.dumps(n) + ": " + json.dumps(c, separators=(",", ":")) for n, c in ship.items()) + "\n}\n")
    print(len(cases), "cases,", collections.Counter(c["half"] for c in cases.values()), "left out", collections.Counter(left.values()))
    for c in CACHES:
        v = [x["shown"][c] for x in cases.values() if c in x["shown"]]
        print(c, len(v), "showed the old copy", sum(v))
    print("they differ on", sum(len(set(x["shown"].values())) > 1 for x in cases.values()))
    for n, x in cases.items():
        if x["half"] == "dev":
            s = "".join("-" if c not in x["shown"] else "Y" if x["shown"][c] else "." for c in CACHES)
            print(s, n, x["status"], json.dumps(x["response"])[:170], x["after"], x["next"][0], json.dumps(x["next"][1])[:90], x["expected"] or "")
