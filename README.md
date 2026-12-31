# cachepeek

You change a page, and some people still see the old one, because a browser or a server on the way kept a copy. cachepeek reads the headers sent with the page, says who may still show the old copy and for how long, and explains every step.

![The demo page](demo/screenshot.png)

## Quick start

```
uv run cachepeek demo          # recorded cases, offline, about a second
```

With your own page:

```
curl -sI https://example.com/ > page.txt
uv run cachepeek check page.txt --after 2h
```

`--after` is the time since the copy was stored. `--reload` asks about a visitor who reloads, `--server-down` about a server that does not answer. `--request` and `--first-request` take files with request headers, for sign-ins and languages. `--json` is for programs.

For a page with `cache-control: max-age=600` and a cookie, five minutes later, it prints (shortened):

```
A browser: shows the old copy for 5 minutes more
  1. The response may be kept by a private cache, such as a browser. [RFC 9111, 3]
  2. max-age says the copy is good for 10 minutes. [RFC 9111, 5.2.2.1]
  3. The copy is 5 minutes old. [RFC 9111, 4.2.3]
  4. The copy is still good for 5 minutes, so it is shown without asking. [RFC 9111, 4.2]

What real caches did in the recorded tests most like this one:
  Chrome         old copy  2 of 2 tests
  nginx          asks      2 of 2 tests  <- not what the standard says
  Fastly         asks      2 of 2 tests  <- not what the standard says
```

## How it works

1. **The rules.** The headers go through the rules of the HTTP caching standard, one at a time. The step that settles it is the deciding rule. Anything odd is noted: a cookie, a space in the wrong place, two rules that clash.
2. **The real caches.** The public suite [http-tests/cache-tests](https://github.com/http-tests/cache-tests) records what caches really did. For each of 11 caches, cachepeek takes the recorded tests settled by the same rule, keeps those that share the most odd things with your page, and goes with what most of them did.

No AI model is used, and nothing is sent anywhere.

## Measured results

The suite gave 364 different cases. 228 were used to build the tool and 136 were kept aside. The question: did this cache show the old copy? The 136 cases have 1,394 answers. Near copies of a test always stay on the same side and share one vote.

| Way of guessing | Right, by family of tests | Right, plain count |
|---|---|---|
| **cachepeek** | **83.4%** | 1,186 |
| [hishel](https://pypi.org/project/hishel/) 2.1.0, a Python caching library | 78.0% | 1,137 |
| The standard alone (step 1) | 75.6% | 1,096 |
| Simple rule: old copy if max-age is above zero or Expires is set, unless no-store, no-cache or private | 60.8% | 825 |

- The lead over hishel is 5.4 points, with a 95% range from 1.5 to 9.1.
- On ordinary headers it is 87.0% against 82.9%. On odd ones 78.1% against 70.8%.
- It is not ahead everywhere. For Safari it only equals the standard alone (87.1%), and for nginx the simple rule is slightly better (80.3% against 79.2%).
- Of its 208 mistakes, 105 were old copies it did not foresee, and 103 were old copies that did not come.
- hishel is made to follow the standard, not to guess what other caches do. It is here as the strongest ready-made reading of the rules I found.

How the test was kept fair: the code was frozen before the kept-aside cases were scored. Some test names and contents had been seen earlier, while the suite was being read. After scoring I made small fixes (a crash on very long numbers, how Date and Age work together, some wording). The score was run again and did not move. The tool you run uses all 364 cases, the measured one used 228.

To repeat it:

```
bash scripts/fetch.sh
uv run python scripts/cases.py
uv run --with hishel==2.1.0 python scripts/libraries.py
uv run python scripts/study.py test
```

## Limits

- It cannot see settings. A proxy or CDN can be told to ignore the headers, and many are.
- The recorded caches ran with the setup and versions of the suite, so yours may act differently.
- The suite looks for odd corners. The scores do not say how often it is right on everyday pages.
- Only the next request is judged. Service workers and the back button are left out.
- `CDN-Cache-Control` is noted as odd, but its rules are not followed.

## Data and licence

The recorded results are by Mark Nottingham and contributors, BSD 3-Clause. See [DATA_LICENSES.md](DATA_LICENSES.md). The rules come from [RFC 9111](https://www.rfc-editor.org/rfc/rfc9111), June 2022. The code is MIT.
