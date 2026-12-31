"""May a stored copy be shown again? The rules of RFC 9111, one step at a time.

Every step says what it found and which section it comes from. The step that settles it gives the answer its `rule`.
Odd things about the headers go into `marks`. Real caches treat those differently, see near.py.
"""
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

FOREVER = 2**31
# RFC 9110, section 15.1: statuses that may be kept without being told for how long
KNOWN = {200, 203, 204, 206, 300, 301, 308, 404, 405, 410, 414, 501}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
DATE = re.compile(r"(?:(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun), (\d\d) (\w{3}) (\d{4}) (\d\d):(\d\d):(\d\d) GMT)$", re.I)
OLD_DATE = re.compile(r"(?:(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day, (\d\d)-(\w{3})-(\d\d) (\d\d):(\d\d):(\d\d) GMT)$", re.I)
C_DATE = re.compile(r"(?:(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (\w{3}) ([ \d]\d) (\d\d):(\d\d):(\d\d) (\d{4}))$", re.I)


@dataclass
class Answer:
    copy: bool = False  # may the old copy be shown without asking the server?
    rule: str = ""
    why: str = ""
    section: str = ""
    lifetime: float | None = None  # seconds the copy counts as fresh
    age: float = 0
    background: bool = False  # the copy is shown while a new one is fetched
    steps: list = field(default_factory=list)
    marks: set = field(default_factory=set)


def date(text, now):
    """Seconds from now to an HTTP date, and whether it is in one of the two old formats. None if it is not a date."""
    text = text.strip()
    if m := re.fullmatch(r"\[now(?: ([+-]) (\d+)( rfc850)?)?\]", text):
        return (int(m[2]) * (-1 if m[1] == "-" else 1) if m[2] else 0), bool(m[3])
    try:
        if m := DATE.match(text):
            d, mon, y, *t = m.groups()
        elif m := OLD_DATE.match(text):
            d, mon, y, *t = m.groups()
            y = now.year // 100 * 100 + int(y)
            y = y - 100 if y > now.year + 50 else y
        elif m := C_DATE.match(text):
            mon, d, *t, y = m.groups()
        else:
            return None, False
        when = datetime(int(y), MONTHS.index(mon.title()) + 1, int(d), *map(int, t), tzinfo=timezone.utc)
    except ValueError:
        return None, False
    return (when - now).total_seconds(), not DATE.match(text)


def split(text):
    """Cut at commas that are not inside quotes."""
    return [p.strip() for p in re.findall(r'(?:"(?:\\.|[^"\\])*"|[^,])+', text) if p.strip()]


def directives(text, marks):
    """Cache-Control as a dict. The first of two equal names counts."""
    out = {}
    for part in split(text or ""):
        name, eq, value = part.partition("=")
        if eq and (name != name.rstrip() or value != value.lstrip()):
            marks.add("space around =")
            value = "bad"  # not allowed by the grammar, so not a number
        name = name.strip().lower()
        if value.startswith('"') and value.endswith('"') and len(value) > 1:
            value = value[1:-1]
            marks.add("value in quotes")
        if name in out and out[name] != value:
            marks.add("same rule twice")
        out.setdefault(name, value)
    return out


def seconds(text, marks, what):
    """A whole number of seconds. None if it is not one."""
    if not re.fullmatch(r"[0-9]+", text or ""):
        marks.add(f"{what} is not a whole number")
        return None
    if len(text.lstrip("0")) > 100:  # Python refuses to read very long numbers
        text = "9" * 100
    if int(text) >= FOREVER:
        marks.add(f"{what} is huge")
    return int(text)


def spaced(value):
    return re.sub(r"\s*,\s*", ", ", re.sub(r"\s+", " ", value or "")).strip()


def judge(response, status=200, request=None, first=None, after=0, shared=False, method="GET", first_method="GET", fails=False, now=None):
    """response, request, first: headers of the stored response, the new request, and the request it was stored for."""
    now = now or datetime.now(timezone.utc)
    h = {k.lower(): v for k, v in response.items()}
    q = {k.lower(): v for k, v in (request or {}).items()}
    f = {k.lower(): v for k, v in (first or {}).items()}
    a = Answer()
    marks = a.marks
    cc, rq = directives(h.get("cache-control"), marks), directives(q.get("cache-control"), marks)
    who = "a shared cache, such as a proxy or a CDN" if shared else "a private cache, such as a browser"

    def step(text, section):
        a.steps.append((text, section))

    def end(copy, rule, text, section, background=False):
        step(text, section)
        a.copy, a.rule, a.why, a.section, a.background = copy, rule, text, section, background
        return a

    # marks: things that caches are known to treat in their own way
    if status != 200:
        marks |= {f"status {status}", "error status" if status >= 400 else "redirect" if status >= 300 else "other success"}
        if status not in KNOWN:
            marks.add("unusual status")
    for name in ("set-cookie", "cdn-cache-control", "content-range", "clear-site-data"):
        if name in h:
            marks.add(name)
    for name in ("range", "authorization", "pragma"):
        if name in q:
            marks.add(f"request {name}")
    if any(k.startswith("if-") for k in q):
        marks.add("request asks if changed")
    marks.update(f"request {d}" for d in rq)
    if "authorization" in f:
        marks.add("signed in")
    if "pragma" in h:
        marks.add("pragma")

    # 1. may this request be answered from a copy at all?
    if method not in ("GET", "HEAD"):
        return end(False, "method", f"A {method} request always goes to the server.", "4")
    if first_method not in ("GET", "HEAD") and not (first_method == "POST" and "content-location" in h):
        return end(False, "first method", f"The answer to a {first_method} request is not kept for later.", "3")
    if first_method == "POST":
        marks.add("answer to POST")
    if first_method == "HEAD" and method == "GET":
        return end(False, "first method", "A HEAD answer has no content to show.", "4")

    # 2. may the response be kept?
    if "no-store" in cc:
        if "must-understand" in cc and status in KNOWN:
            marks.add("must-understand")
            step("no-store is set, but must-understand lets caches that know this status ignore it.", "5.2.2.3")
        else:
            return end(False, "no-store", "no-store says that nobody may keep this response.", "5.2.2.5")
    if shared and "private" in cc and not cc["private"]:
        return end(False, "private", "private says that only the visitor's own browser may keep it.", "5.2.2.7")
    if shared and "authorization" in f and not cc.keys() & {"public", "s-maxage", "must-revalidate"}:
        return end(False, "signed in", "The first request was signed in, and nothing allows sharing the answer.", "3.5")
    told = bool(cc.keys() & {"public", "private", "max-age"} or "expires" in h or (shared and "s-maxage" in cc))
    if not told and status not in KNOWN:
        return end(False, "unknown status", f"Status {status} may only be kept when the headers say so.", "3")
    step(f"The response may be kept by {who}.", "3")
    if status == 206 or "content-range" in h:
        if "range" not in q:
            return end(False, "part", "Only a part of the page was stored, and the whole page is wanted.", "3.3")
        step("Only a part was stored. It can answer requests for that part.", "3.3")

    # 3. is it the copy for this kind of request?
    if vary := split(h.get("vary", "")):
        if "*" in vary:
            marks.add("vary with *" + (" and more" if len(vary) > 1 else ""))
            return end(False, "vary *", "Vary: * says that no other request is ever the same.", "4.1")
        for name in vary:
            x, y = f.get(name.lower()), q.get(name.lower())
            if spaced(x) != spaced(y):
                return end(False, "vary", f"Vary names {name}, and the two requests differ there.", "4.1")
            if x != y:
                marks.add("vary, only spaces differ")
        step("Every request header named in Vary is the same as before.", "4.1")

    # 4. how old is it, and how long is it good?
    received = 0.0
    if "date" in h:
        off, _ = date(h["date"], now)
        if off is None:
            marks.add("date is broken")
        else:
            received = off + (0 if h["date"].startswith("[") else after)
            # a copy handed on by another cache is Age seconds old, so its Date should be too
            held = re.match(r"\d{1,9}$", h.get("age", "").strip())
            if abs(received) > 5 and not (held and abs(received + int(held[0])) <= 5):
                marks.add("date is off")
    old = 0
    if "age" in h:
        text = split(h["age"])
        if len(text) > 1:
            marks.add("age twice")
        old = seconds(text[0] if text else "", marks, "age")
        if old:
            marks.add("age")
    a.age = max(-received, old or 0, 0) + after
    strict = cc.keys() & {"must-revalidate"} or shared and cc.keys() & {"proxy-revalidate", "s-maxage"}

    if shared and "s-maxage" in cc:
        a.lifetime, by = seconds(cc["s-maxage"], marks, "s-maxage"), "s-maxage"
        section = "5.2.2.10"
    elif "max-age" in cc:
        a.lifetime, by = seconds(cc["max-age"], marks, "max-age"), "max-age"
        section = "5.2.2.1"
    elif "expires" in h:
        by, section = "Expires", "5.3"
        until, older = date(h["expires"], now)
        if until is None:
            marks.add("expires is broken")
            a.lifetime = 0
        else:
            if older:
                marks.add("expires in an old format")
            a.lifetime = max(0, until - (received if h["expires"].startswith("[") or not after else received - after))
    elif status in KNOWN or "public" in cc:
        by, section = "guess", "4.2.2"
        changed = date(h["last-modified"], now)[0] if "last-modified" in h else None
        if changed is not None and not h["last-modified"].startswith("["):
            changed += after  # count from when the copy was stored, like the Date
        a.lifetime = max(0, received - changed) / 10 if changed is not None else 0
        if changed is not None and changed > received:
            marks.add("last-modified in the future")
    else:
        by, section, a.lifetime = "nothing", "4.2.2", 0
    if a.lifetime is None:
        a.lifetime = 0
        step(f"{by} has a value that is not a whole number, so the copy counts as old.", "4.2.1")
    elif by == "guess":
        step("Nothing says how long the copy is good. " + (f"A common guess is a tenth of the time since it last changed: {pretty(a.lifetime)}." if "last-modified" in h else "Without Last-Modified there is nothing to guess from."), section)
    else:
        step(f"{by} says the copy is good for {pretty(a.lifetime)}.", section)
    step(f"The copy is {pretty(a.age)} old.", "4.2.3")

    # 5. do the rules or the visitor want to ask first?
    if "no-cache" in cc and not cc["no-cache"]:
        return end(False, "no-cache", "no-cache says to ask the server every time before showing the copy.", "5.2.2.4")
    if "no-cache" in rq:
        return end(False, "request no-cache", "The request asks for a check with the server, as a reload does.", "5.2.1.4")
    if "no-cache" in q.get("pragma", "").lower() and "cache-control" not in q:
        return end(False, "request no-cache", "The request asks for a check in the old way, with Pragma. The standard has dropped it, and caches differ.", "5.4")
    fresh = a.lifetime > a.age
    left = a.lifetime - a.age
    if fresh:
        if "max-age" in rq and (n := seconds(rq["max-age"], marks, "request max-age")) is not None and a.age > n:
            return end(False, "request max-age", f"The request wants a copy no older than {pretty(n)}.", "5.2.1.1")
        if "min-fresh" in rq and (n := seconds(rq["min-fresh"], marks, "request min-fresh")) is not None and left < n:
            return end(False, "request min-fresh", f"The request wants a copy that stays good for {pretty(n)} more.", "5.2.1.3")
        return end(True, f"fresh by {by}", f"The copy is still good for {pretty(left)}, so it is shown without asking.", "4.2")

    # 6. too old. Is it allowed all the same?
    if strict:
        return end(False, "old and strict", f"The copy is too old, and {sorted(strict)[0]} forbids showing it.", "4.2.4")
    if "max-stale" in rq:
        n = seconds(rq["max-stale"], marks, "max-stale") if rq["max-stale"] else FOREVER
        if n is not None and -left <= n:
            return end(True, "max-stale", "The copy is too old, but the request says that is fine.", "5.2.1.2")
    for name, need in (("stale-while-revalidate", True), ("stale-if-error", fails)):
        if name in cc:
            marks.add(name)
            n = seconds(cc[name], marks, name)
            if need and n is not None and -left <= n:
                return end(True, name, "The copy is too old, but it may be shown while a new one is fetched." if name.endswith("date") else "The copy is too old, but it may be shown because the server fails.", "RFC 5861", name.endswith("date"))
    if a.lifetime == 0 and by in ("guess", "nothing"):
        return end(False, "no lifetime", "With nothing to go by, the server is asked.", "4.2.2")
    if fails:
        marks.add("server fails")
    return end(False, f"old by {by}", "The copy is too old, so the server is asked first.", "4.2.4")


def pretty(s):
    if s >= FOREVER:
        return "68 years or more"
    for size, name in ((365 * 86400, "year"), (86400, "day"), (3600, "hour"), (60, "minute")):
        if s >= size:
            n = s / size
            return f"{n:.0f} {name}{'s' if round(n) != 1 else ''}" if abs(n - round(n)) < 0.05 else f"{n:.1f} {name}s"
    return f"{s:.0f} second{'s' if round(s) != 1 else ''}"
