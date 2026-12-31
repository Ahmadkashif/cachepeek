import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from cachepeek.cli import main
from cachepeek.judge import judge
from cachepeek.look import HeaderError, duration, headers, look
from cachepeek.near import BROWSERS, CACHES, predict, recorded

ROOT = Path(__file__).parent.parent
NOW = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
HOUR = {"cache-control": "max-age=3600", "date": "[now]"}


def ask(response, after=0, shared=False, request=None, first=None, status=200, fails=False, method="GET"):
    return judge(response, status, request or {}, first or {}, after, shared, method, "GET", fails, NOW)


# 1. May the old copy be shown, and for how long

@pytest.mark.parametrize("cc, after, private, shared", [
    ("max-age=3600", 3599, True, True),
    ("max-age=3600", 3601, False, False),
    ("max-age=60, s-maxage=600", 300, False, True),
    ("private, max-age=600", 5, True, False),
    ("no-cache, max-age=600", 0, False, False),
    ("no-store", 0, False, False),
    ('extension="max-age=3600", max-age=1', 5, False, False),
])
def test_how_long_a_copy_is_good(cc, after, private, shared):
    r = {"cache-control": cc, "date": "[now]"}
    assert (ask(r, after).copy, ask(r, after, True).copy) == (private, shared)


def test_no_lifetime_means_a_tenth_of_the_time_since_the_change():
    r = {"last-modified": "[now - 864000]", "date": "[now]"}
    a = ask(r, 7200)
    assert a.copy and a.lifetime == 86400 and a.age == 7200
    assert not ask(r, 86401).copy


def test_age_header_counts():
    assert not ask(HOUR | {"age": "3590"}, 20).copy


def test_real_dates_and_age_from_another_cache(capsys):
    r = {"cache-control": "max-age=600", "date": "Tue, 01 Dec 2026 10:00:00 GMT", "age": "100"}
    answers, _ = look(r, after=300)
    assert answers[False].age == 400 and answers[False].copy
    assert "date is off" not in answers[False].marks
    assert not look(r, after=501)[0][False].copy


# 2. Every step names its section

def test_every_recorded_case_has_steps_with_a_section():
    for name, _, answers in recorded():
        for a in answers.values():
            assert a.steps and a.rule and a.why, name
            assert all(text and re.match(r"\d|RFC \d+", section) for text, section in a.steps), name


# 3. Real caches

def test_each_cache_gets_an_answer_and_the_number_of_tests():
    _, lines = look(HOUR)
    assert [x["cache"] for x in lines] == list(CACHES.values())
    assert all(x["copy"] and x["tests"] >= x["same"] > 0 for x in lines)


def test_a_cookie_changes_some_caches_only():
    _, lines = look(HOUR | {"set-cookie": "a=b"})
    asks = {x["cache"] for x in lines if not x["copy"]}
    assert {"nginx", "Varnish", "Fastly"} <= asks and "Chrome" not in asks


def test_only_tests_settled_by_the_same_rule_count():
    a = ask(HOUR, shared=True)
    records = recorded()
    rules = {name: answers for name, _, answers in records}
    _, tests, _ = predict("nginx", a, records)
    assert tests and all(rules[t[0]][True].rule == a.rule for t in tests)


def test_with_no_like_test_the_standard_answers():
    a = ask(HOUR)
    assert predict("chrome", a, []) [0] == a.copy and not predict("chrome", a, [])[1]


# 4. The next request

def test_the_next_request_counts():
    assert not ask(HOUR, request={"cache-control": "no-cache"}).copy
    assert not ask(HOUR, shared=True, first={"authorization": "x"}, request={"authorization": "x"}).copy
    assert ask(HOUR, shared=False, first={"authorization": "x"}, request={"authorization": "x"}).copy
    r = HOUR | {"vary": "Accept-Language"}
    assert ask(r, first={"accept-language": "en"}, request={"accept-language": "en"}).copy
    assert not ask(r, first={"accept-language": "en"}, request={"accept-language": "de"}).copy
    r = {"cache-control": "max-age=1, stale-if-error=60", "date": "[now]"}
    assert ask(r, 10, fails=True).copy and not ask(r, 10).copy and not ask(r, 100, fails=True).copy


# 5. Broken headers

@pytest.mark.parametrize("name", ["cache-control", "expires", "age", "date", "last-modified", "vary", "etag"])
@pytest.mark.parametrize("value", ["", ",,,", '"', "=", "max-age", "max-age=", "max-age=-1", "9" * 5000, "max-age=" + "9" * 5000, "max-age=1, stale-while-revalidate=" + "9" * 5000, "Fri, 99 Foo 0000 99:99:99 GMT", "\x00\xff", "[now", "\u0663", 'a="b', "Thu, 01 Jan 9999 00:00:00 GMT"])
def test_nothing_crashes_it(name, value):
    for base in ({}, HOUR):
        answers, lines = look(base | {name: value}, after=5)
        assert len(lines) == 11 and answers[False].steps


def test_a_request_with_huge_numbers_does_not_crash_it():
    for rule in ("max-age", "min-fresh", "max-stale"):
        look(HOUR, request={"cache-control": f"{rule}={'9' * 5000}"}, after=5)


def test_strange_headers_are_named():
    assert "space around =" in ask({"cache-control": "max-age= 3600"}).marks
    assert "expires is broken" in ask({"expires": "0", "date": "[now]"}).marks


def test_reading_pasted_headers():
    first, h = headers("HTTP/1.1 301 Moved\r\nLocation: /x\r\n\r\nHTTP/2 200\r\nCache-Control: max-age=5\r\ncache-control: public\r\n\r\n")
    assert first == "HTTP/2 200" and h == {"cache-control": "max-age=5, public"}
    for bad in ("", "\n\n", "<html>"):
        with pytest.raises(HeaderError):
            headers(bad)
    assert duration("2h") == 7200
    for bad in ("soon", "-5s", "", "9" * 20):
        with pytest.raises(HeaderError):
            duration(bad)


def test_command_line(tmp_path, capsys):
    f = tmp_path / "r.txt"
    f.write_text("HTTP/2 200\ncache-control: max-age=60\n")
    assert main(["check", str(f), "--after", "10s", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["browser"]["old copy"] and len(out["caches"]) == 11
    assert main(["check", str(f), "--reload"]) == 0
    assert "asks the server first" in capsys.readouterr().out
    assert main(["check", str(tmp_path / "none.txt")]) == 2
    assert main(["check", str(f), "--after", "soon"]) == 2
    assert "Traceback" not in capsys.readouterr().err


# 6. The measured result

def test_shipped_result_is_the_study_result_and_beats_the_others():
    r = json.loads((ROOT / "study/test.json").read_text())
    assert r == json.loads((ROOT / "src/cachepeek/data/results.json").read_text())
    s = r["scores"]["all"]
    assert r["half"] == "test" and all(s["cachepeek"]["by family"] > s[k]["by family"] for k in ("simple rule", "the standard", "hishel"))


def test_demo_page_stands_alone(tmp_path):
    out = tmp_path / "index.html"
    assert main(["demo", "--out", str(out)]) == 0
    page = out.read_text()
    assert not re.search(r"<script|<link|src=|@import|url\(", page)
