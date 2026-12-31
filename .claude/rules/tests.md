---
paths:
  - "tests/**/*.py"
---

# Tests

Each of these went wrong at least once (D113).

- **Tests don't expire.** Dates are relative to today, never fixed.
- **Shared fixtures go in `conftest.py`.** Don't add new imports of one test
  module from another.
- **An optional package's tests skip without it** (`pytest.importorskip`).
  CI installs `.[dev,ibkr]`, so they run there.
- **A test of a pattern includes a line the pattern must catch.** A regex
  mangled by shell quoting once matched nothing, and passed.
