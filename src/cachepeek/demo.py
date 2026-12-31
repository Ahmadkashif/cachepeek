"""Recorded cases from the public test suite, one worked example, and the measured result."""
import json
from html import escape
from pathlib import Path

from .look import look, text, verdict
from .near import BROWSERS, CACHES, recorded

ROWS = [
    ("freshness-max-age", "The page says: good for an hour"),
    ("heuristic-delta-86400", "The page says only when it last changed, a day ago"),
    ("other-set-cookie", "Good for about a day, and it sets a cookie"),
    ("status-404-fresh", "A “not found” page, good for about a day"),
    ("status-500-fresh", "A “server error” page, good for about a day"),
    ("stale-while-revalidate", "Too old, but “show it while you fetch a new one”"),
    ("stale-sie-503", "Too old, server is down, “show it on errors” is set"),
    ("ccreq-no-cache", "Good for an hour, but the visitor reloads"),
    ("freshness-max-age-space-after-equals", "A typing mistake: a space after max-age="),
    ("cc-resp-no-cache", "“Always ask first” (no-cache)"),
    ("cc-resp-no-store", "“Never keep this” (no-store)"),
]
EXAMPLE = {"cache-control": "public", "last-modified": "[now - 864000]", "date": "[now]", "content-type": "text/html"}
CSS = """
:root{--ink:#10302b;--mint:#dff0e7;--card:#f8fdfa;--line:#b5d6c8;--teal:#00796b;--soft:#4f716a;--red:#b3261e}
*{box-sizing:border-box}body{margin:0;background:var(--mint);color:var(--ink);font:16px/1.5 'Segoe UI',system-ui,-apple-system,Roboto,sans-serif}
main{max-width:1000px;margin:0 auto;padding:38px 22px 60px}h1{font-size:42px;line-height:1.1;margin:0 0 10px;font-weight:800;letter-spacing:-1px}h2{font-size:24px;margin:42px 0 4px}
p{max-width:70ch;margin:6px 0 14px}.soft,small{color:var(--soft)}code,pre{font:13px/1.5 ui-monospace,Consolas,monospace}
.wrap{overflow-x:auto;background:var(--card);border:2px solid var(--ink);border-radius:4px}
table{border-collapse:collapse;width:100%}td,th{padding:8px 6px;text-align:center;border-bottom:1px solid var(--line);font-weight:normal}
tr:last-child td{border-bottom:0}td:first-child,th:first-child{text-align:left;padding-left:14px;min-width:250px}
.grid th:not(:first-child){font-size:12px;height:96px;vertical-align:bottom}.grid th span{writing-mode:vertical-rl;transform:rotate(180deg)}
.grid td code{display:block;color:var(--soft);font-size:12px;overflow-wrap:anywhere}.gap{border-left:2px solid var(--line)}
i{display:inline-block;width:18px;height:22px;border-radius:2px;vertical-align:middle}i.old{background:var(--teal)}i.ask{border:2px dashed #8fb9aa}i.odd{outline:2px solid var(--red);outline-offset:2px}
.key{display:flex;flex-wrap:wrap;gap:8px 26px;margin:14px 0}.key i{margin-right:8px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}.card{background:var(--card);border:2px solid var(--ink);border-radius:4px;padding:14px 18px}.card h3{margin:0 0 4px;font-size:17px}.card ol{padding-left:20px;margin:8px 0}.card li{margin:5px 0}
.bar{display:grid;grid-template-columns:230px 1fr 52px;gap:10px;align-items:center;margin:7px 0}.bar div{height:22px;background:#a9cfc0}.bar.me div{background:var(--teal)}.bar.me{font-weight:700}
@media(max-width:640px){h1{font-size:32px}.two{grid-template-columns:1fr}main{padding:24px 12px 40px}.bar{grid-template-columns:118px 1fr 44px;font-size:14px}td:first-child,th:first-child{min-width:150px;padding-left:8px;font-size:14px}td,th{padding:7px 3px}i{width:13px;height:18px}.grid th:not(:first-child){font-size:11px}}
"""


def table():
    cases = {n: (c, a) for n, c, a in recorded()}
    out = "<tr><th>What the page or the visitor says</th>" + "".join(f'<th{" class=gap" if c in ("chrome", "nginx") else ""}><span>{n}</span></th>' for c, n in CACHES.items()) + "</tr>"
    for name, words in ROWS:
        c, answers = cases[name]
        show = {k: v for k, v in c["response"].items() if k in ("cache-control", "last-modified", "expires", "set-cookie")}
        code = "; ".join(f"{k}: {'a day ago' if k == 'last-modified' else 'later' if k == 'expires' else v}" for k, v in show.items())
        if c["next"][1]:
            code += " / request: " + "; ".join(f"{k}: {v}" for k, v in c["next"][1].items())
        cells = ""
        for cache, label in CACHES.items():
            seen = c["shown"].get(cache)
            odd = seen is not None and seen != answers[cache not in BROWSERS].copy
            say = "not tested" if seen is None else "showed the old copy" if seen else "asked the server"
            cells += f'<td{" class=gap" if cache in ("chrome", "nginx") else ""}>' + ("" if seen is None else f'<i class="{"old" if seen else "ask"}{" odd" if odd else ""}" title="{label} {say}"></i>') + "</td>"
        out += f"<tr><td>{escape(words)}<code>{escape(code)}</code></td>{cells}</tr>"
    return out


def page(answers, lines, results):
    s = results["scores"]["all"]
    ways = [("cachepeek", "cachepeek"), ("hishel", "hishel, a Python library"), ("the standard", "The standard alone"), ("simple rule", "Simple rule")]
    bars = "".join(f'<div class="bar{" me" if k == "cachepeek" else ""}"><span>{n}</span><div style="width:{s[k]["by family"]:.1%}"></div><span>{s[k]["by family"]:.0%}</span></div>' for k, n in ways)
    cards = "".join(f"<div class=card><h3>{t}</h3><b>{verdict(answers[x]).capitalize()}</b><ol>" + "".join(f"<li>{escape(a)} <small>{b if b[0] == 'R' else 'section ' + b}</small></li>" for a, b in answers[x].steps) + "</ol></div>" for x, t in ((False, "A browser"), (True, "A shared cache")))
    old, asks = ([x["cache"] for x in lines if x["copy"] == v] for v in (True, False))
    parts = [results["scores"][k] for k in ("ordinary", "odd")]
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>cachepeek</title><style>{CSS}</style><main>
<h1>You changed the page.<br>Who still sees the old one?</h1>
<p>Browsers and servers keep copies of web pages to save time. Small notes sent with the page, called headers, tell them how long a copy is good. This is what 11 of them really did with the same notes.</p>
<div class="key"><span><i class="old"></i>showed the old copy</span><span><i class="ask"></i>asked the server first</span><span><i class="ask odd"></i>red: not what the standard would do</span></div>
<div class="wrap"><table class="grid">{table()}</table></div>
<p class="soft"><small>Each row is one recorded test from the public suite http-tests/cache-tests. The copy was 0 to 3 seconds old. An empty place means not tested. Red does not always mean wrong: a cache may ask the server more often than it has to.</small></p>
<h2>An example, step by step</h2><p>A page last changed ten days ago. It is sent with <code>Cache-Control: public</code> and no word on how long it is good. You change it, and two hours later someone comes back.</p>
<div class="two">{cards}</div>
<p>In the recorded tests most like this one, these showed the old copy: {", ".join(old) or "none"}. These asked first: {", ".join(asks) or "none"}.</p>
<h2>How often is it right?</h2><p>Of {len(recorded())} recorded tests, {results["cases"]} were kept aside while the tool was made: {results["answers"]:,} answers from 11 caches. The question each time: did this cache show the old copy?</p>
{bars}
<p><small>Tests that are near copies of each other share one vote. The simple rule says “old copy” if max-age is above zero or Expires is set, unless no-store, no-cache or private is there. On tests with ordinary headers cachepeek got {parts[0]["cachepeek"]["by family"]:.0%} (hishel {parts[0]["hishel"]["by family"]:.0%}), on odd ones {parts[1]["cachepeek"]["by family"]:.0%} (hishel {parts[1]["hishel"]["by family"]:.0%}). The suite looks for odd corners, so this does not say how often it is right on everyday pages.</small></p>
<h2>What it cannot see</h2><p>Your own settings. A proxy or CDN can be told to ignore the headers, and many are. The recorded caches ran with the setup of the test suite, in the versions of that day. It does not know about service workers or the back button.</p>
<p><small>No AI model is used. Recorded results: http-tests/cache-tests, Copyright (c) 2018 Mark Nottingham, BSD 3-Clause. Rules: RFC 9111, HTTP Caching.</small></p>
</main></html>
"""


def run(out):
    results = json.loads((Path(__file__).parent / "data/results.json").read_text())
    answers, lines = look(EXAMPLE, after=7200)
    print("A page last changed ten days ago, sent with 'Cache-Control: public'. Someone comes back after two hours.\n")
    print(text(answers, lines))
    s = results["scores"]["all"]
    print(f"\nOn {results['cases']} recorded tests kept aside: cachepeek {s['cachepeek']['by family']:.0%} right, hishel {s['hishel']['by family']:.0%}, the standard alone {s['the standard']['by family']:.0%}, simple rule {s['simple rule']['by family']:.0%}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page(answers, lines, results), encoding="utf-8")
    print(f"Page written to {out}")
    return 0
