"""Read pasted headers and put the answers into words."""
import re
from datetime import datetime, timedelta, timezone

from .judge import date, judge, pretty, split
from .near import BROWSERS, CACHES, predict, recorded

UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 7 * 86400}


class HeaderError(ValueError):
    pass


def headers(text):
    """The first line and the headers of a pasted response or request. Equal names are joined with a comma."""
    lines = [x.rstrip("\r") for x in text.lstrip("\ufeff\r\n ").split("\n")]
    # curl -L prints one block for every redirect: the last one is the page
    blocks = [b for b in re.split(r"\n\s*\n", "\n".join(lines)) if b.strip()]
    heads = [b for b in blocks if re.match(r"HTTP/[\d.]+ \d{3}", b)]
    block = (heads[-1] if heads else blocks[0] if blocks else "").split("\n")
    first, out, last = "", {}, None
    for n, line in enumerate(block):
        if n == 0 and re.match(r"HTTP/[\d.]+ \d{3}|[A-Z-]+ \S+( HTTP/[\d.]+)?$", line):
            first = line
        elif line[:1] in " \t" and last:
            out[last] += " " + line.strip()
        elif m := re.match(r"([!#$%&'*+.^_`|~0-9A-Za-z-]+):(.*)$", line):
            last = m[1].lower()
            out[last] = f"{out[last]}, {m[2].strip()}" if last in out else m[2].strip()
        elif line.strip():
            raise HeaderError(f"line {n + 1} is not a header: {line[:60]!r}")
    if not first and not out:
        raise HeaderError("there are no headers")
    return first, out


def duration(text):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([smhdw]?)", text.strip().lower())
    if not m or float(m[1]) > 1e9:
        raise HeaderError(f"{text!r} is not a time. Write 30s, 10m, 2h or 3d")
    return float(m[1]) * UNITS[m[2] or "s"]


def look(response, status=200, request=None, first=None, after=0, method="GET", fails=False):
    """Answers for a private and a shared cache, and a line for every real cache."""
    now = datetime.now(timezone.utc)
    if "date" in response and date(response["date"], now)[0] is not None and not response["date"].startswith("["):
        # The response was fetched when its Date says, or later if another cache held it for Age seconds.
        age = split(response.get("age", "0"))[:1]
        held = int(age[0]) if age and re.fullmatch(r"\d{1,9}", age[0]) else 0
        now += timedelta(seconds=date(response["date"], now)[0] + held)
    try:
        now += timedelta(seconds=after)
    except OverflowError:
        raise HeaderError("that date is too far away") from None
    answers = {shared: judge(response, status, request, first, after, shared, method, fails=fails, now=now) for shared in (False, True)}
    lines = []
    for cache, name in CACHES.items():
        shared = cache not in BROWSERS
        copy, tests, far = predict(cache, answers[shared], recorded())
        lines.append({"cache": name, "shared": shared, "copy": copy, "tests": len(tests), "same": sum(seen == copy for _, seen in tests), "far": far, "differs": copy != answers[shared].copy})
    return answers, lines


def verdict(a):
    if not a.copy:
        return "asks the server first"
    if a.background:
        return "shows the old copy, and fetches a new one behind it"
    left = a.lifetime - a.age
    return "shows the old copy" + (f" for {pretty(left)} more" if left > 0 else "")


def text(answers, lines):
    out = []
    for shared, title in ((False, "A browser"), (True, "A shared cache (proxy or CDN)")):
        a = answers[shared]
        out += [f"{title}: {verdict(a)}", *(f"  {n}. {t} [{'RFC 9111, ' if s[0].isdigit() else ''}{s}]" for n, (t, s) in enumerate(a.steps, 1)), ""]
    strange = sorted(answers[True].marks | answers[False].marks)
    if strange:
        out += ["Worth knowing, because caches differ here: " + ", ".join(strange), ""]
    out.append("What real caches did in the recorded tests most like this one:")
    for x in lines:
        base = f"{x['same']} of {x['tests']} tests" if x["tests"] else "no test like it, so this is the standard's answer"
        near = "" if not x["far"] else ", not a close match"
        out.append(f"  {x['cache']:15}{'old copy' if x['copy'] else 'asks':10}{base}{near}{'  <- not what the standard says' if x['differs'] else ''}")
    return "\n".join(out)
