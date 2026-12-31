"""What did real caches do in the recorded tests most like this one?"""
import json
import re
from functools import lru_cache
from pathlib import Path

from .judge import judge

CACHES = {"chrome": "Chrome", "firefox": "Firefox", "safari": "Safari", "nginx": "nginx", "apache": "Apache", "squid": "Squid", "varnish": "Varnish", "trafficserver": "Traffic Server", "haproxy": "HAProxy", "caddy": "Caddy", "fastly": "Fastly"}
BROWSERS = {"chrome", "firefox", "safari"}
DATA = Path(__file__).parent / "data/cases.json"


def family(name):
    """Tests whose names differ only in a number or a boundary date belong together and share one vote."""
    name = re.sub(r"(int32|uint32|nginx)-(max|min)(-plus-1)?|minus-1|epoch|next-day|round-year|\d+", "", name)
    return re.sub(r"-+", "-", re.sub(r"^y-", "", name.strip("-")))


def ask(case, shared, now=None):
    return judge(case["response"], case["status"], case["next"][1], case["first"][1], case["after"], shared, case["next"][0], case["first"][0], case["fails"], now)


@lru_cache
def recorded():
    """Every recorded case with the judge's answer for a private and for a shared cache."""
    return index(json.loads(DATA.read_text()))


def index(cases):
    return [(name, c, {s: ask(c, s) for s in (False, True)}) for name, c in cases.items()]


def predict(cache, answer, records):
    """Does this cache show the old copy? Returns yes or no, the tests it rests on, and how many marks they differ in.

    Only tests settled by the same rule count. The nearest are those with the fewest different marks.
    """
    shared, best, found = cache not in BROWSERS, None, []
    for name, case, answers in records:
        other = answers[shared]
        if cache not in case["shown"] or other.rule != answer.rule:
            continue
        far = len(other.marks ^ answer.marks)
        if best is None or far < best:
            best, found = far, []
        if far == best:
            found.append((name, case["shown"][cache]))
    if not found:
        return answer.copy, [], None
    groups = {}
    for name, seen in found:
        groups.setdefault(family(name), []).append(seen)
    share = sum(sum(v) / len(v) for v in groups.values()) / len(groups)
    return (answer.copy if share == 0.5 else share > 0.5), found, best
