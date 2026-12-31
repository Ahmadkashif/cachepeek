# Status: done

- **Tests:** `134 passed` (`uv run pytest`)
- **Demo:** `uv run cachepeek demo`, about a second, offline

| Criterion | Evidence |
|---|---|
| 1. May the old copy be shown, and for how long | `test_how_long_a_copy_is_good`, `test_no_lifetime_means_a_tenth_of_the_time_since_the_change`, `test_real_dates_and_age_from_another_cache` |
| 2. Every step with its section | `test_every_recorded_case_has_steps_with_a_section` |
| 3. What 11 real caches did | `test_each_cache_gets_an_answer_and_the_number_of_tests`, `test_a_cookie_changes_some_caches_only`, `test_only_tests_settled_by_the_same_rule_count` |
| 4. The next request counts | `test_the_next_request_counts` |
| 5. Broken headers | `test_nothing_crashes_it` (112 odd values), `test_strange_headers_are_named`, `test_reading_pasted_headers` |
| 6. Measured on tests kept aside | `study/test.json`, README |

## Known gaps

- It does not see the settings of a cache, only the headers.
- For Safari it is no better than the standard alone, and for nginx slightly worse than the simple rule.
- `CDN-Cache-Control` is not followed.
- Not checked against live sites.
