#!/bin/bash
# Fetch the public test suite with its recorded results, once. About 1.5 MB. Nothing in it is run.
set -e
cd "$(dirname "$0")/.."
mkdir -p data
[ -f data/src.zip ] || curl -fsSL -A "python-study/1.0" -o data/src.zip https://codeload.github.com/http-tests/cache-tests/zip/39450150029596b5da5bb4a380d91e06c9844faa
