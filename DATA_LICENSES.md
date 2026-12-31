# Data sources

| Source | What is used | Licence | In this repo |
|---|---|---|---|
| http-tests/cache-tests, https://github.com/http-tests/cache-tests, commit `39450150029596b5da5bb4a380d91e06c9844faa` | The recorded traces of 11 caches, and the test descriptions | BSD 3-Clause, "Copyright (c) 2018, Mark Nottingham", read in the file `LICENSE` of that commit | `src/cachepeek/data/cases.json`, derived from the traces. The full licence text is beside it in `LICENSE-cache-tests` |

- Fetched on 2026-12-31, once, with a generic client name (`scripts/fetch.sh`). Nothing in it was run.
- Changes made: each test was cut down to the first response, the second request and whether each cache showed the old copy. Doubles were dropped. So were 20 tests that ask for two addresses, use special browser settings, or whose Date was not recorded.
- The authors of the suite have not checked or endorsed this tool.
- `study/` holds only counts and scores.
- RFC 9111 is cited, not copied. The headers in the tests of this repo are made up.
