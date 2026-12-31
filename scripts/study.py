"""How often is each way of guessing right? Usage: study.py dev|test"""
import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

from cachepeek.near import BROWSERS, CACHES, family, index, predict

ROOT = Path(__file__).parent.parent
ODD = re.compile(r"space|quotes|twice|whole number|huge|broken|off|old format|future|cdn|vary with|only spaces|must-understand|clear-site|answer to POST")


def simple(c, shared):
    """Shown again if max-age is above zero or Expires is set, unless no-store, no-cache or private is there."""
    text = c["response"].get("cache-control", "").lower()
    if c["next"][0] != "GET" or re.search("no-store|no-cache|private", text):
        return False
    m = re.search(r"(?:max-age|s-maxage)=(\d+)", text)
    return int(m[1]) > 0 if m else "expires" in c["response"]


def main(half):
    cases = json.loads((ROOT / "data/cases.json").read_text())
    here = index({n: c for n, c in cases.items() if c["half"] == half})
    dev = index({n: c for n, c in cases.items() if c["half"] == "dev"})
    libs = json.loads((ROOT / "data/libraries.json").read_text()) if (ROOT / "data/libraries.json").exists() else {}
    size, rows, wrong = defaultdict(int), [], []
    for name, *_ in here:
        size[family(name)] += 1
    for name, c, answers in here:
        records = [r for r in dev if family(r[0]) != family(name)]  # on the practice half, leave its own family out
        for cache, seen in c["shown"].items():
            shared = cache not in BROWSERS
            a = answers[shared]
            guess = {"simple rule": simple(c, shared), "the standard": a.copy, "cachepeek": predict(cache, a, records)[0]}
            guess |= {k: v[name][shared] for k, v in libs.items()}
            rows.append({"family": family(name), "cache": cache, "w": 1 / size[family(name)], "odd": bool([m for m in a.marks if ODD.search(m)]), "seen": seen, "guess": guess})
            if a.copy != seen or guess["cachepeek"] != seen:
                wrong.append((name, cache, seen, a.copy, guess["cachepeek"], a.rule, sorted(a.marks)))
    out = {"half": half, "cases": len(here), "families": len(size), "answers": len(rows), "scores": {}}
    ways = list(rows[0]["guess"])
    for label, keep in [("all", lambda r: True), ("ordinary", lambda r: not r["odd"]), ("odd", lambda r: r["odd"])] + [(c, lambda r, c=c: r["cache"] == c) for c in CACHES]:
        sub = [r for r in rows if keep(r)]
        t = sum(r["w"] for r in sub)
        out["scores"][label] = {"answers": len(sub)} | {w: {"right": sum(r["guess"][w] == r["seen"] for r in sub), "by family": round(sum(r["w"] for r in sub if r["guess"][w] == r["seen"]) / t, 3),
                                                           "old copy not foreseen": sum(r["seen"] and not r["guess"][w] for r in sub), "old copy foreseen in vain": sum(r["guess"][w] and not r["seen"] for r in sub)} for w in ways}
    out["ahead by"] = {w: spread(rows, w) for w in ways if w != "cachepeek"}
    return out, wrong


def spread(rows, other):
    """How far cachepeek is ahead, by family: 95% range from drawing whole families again 2,000 times."""
    by = defaultdict(lambda: [0, 0])
    for r in rows:
        by[r["family"]][0] += r["w"] * ((r["guess"]["cachepeek"] == r["seen"]) - (r["guess"][other] == r["seen"]))
        by[r["family"]][1] += r["w"]
    rng, groups, got = random.Random(1), list(by.values()), []
    for _ in range(2000):
        pick = rng.choices(groups, k=len(groups))
        got.append(sum(p[0] for p in pick) / sum(p[1] for p in pick))
    got.sort()
    return [round(got[50], 3), round(got[1949], 3)]


if __name__ == "__main__":
    out, wrong = main(sys.argv[1])
    (ROOT / f"study/{sys.argv[1]}.json").write_text(json.dumps(out, indent=1) + "\n")
    print(out["cases"], "cases", out["families"], "families", out["answers"], "answers")
    for k, v in out["scores"].items():
        print(f"{k:14}", v["answers"], {w: (x["right"], x["by family"]) for w, x in v.items() if w != "answers"})
    print("cachepeek is ahead by", out["ahead by"])
    if sys.argv[1] == "dev":
        g = defaultdict(list)
        for n, c, seen, std, mine, rule, marks in wrong:
            if std != seen:
                g[n, rule, tuple(marks), std].append(c)
        for k, v in g.items():
            print(k, v if len(v) < 8 else "ALL " + str(len(v)))
