# AGENTS.md — working in this repository

[ARCHITECTURE.md](ARCHITECTURE.md) explains how the system works.
[DECISIONS.md](DECISIONS.md) says why: the code cites decisions by number
(D17, D31, …), so don't relitigate one silently. [ROADMAP.md](ROADMAP.md)
says what comes next. A chat running a trading routine (`/setup`,
`/morning`, `/week`, `/consider`, `/review`, `/scorecard`) follows
[TRADING_CHAT.md](TRADING_CHAT.md) instead, and changes no code (D130).

## Working with the maintainer

The maintainer intends to understand, maintain and extend **every line**.
- Optimize for clean architecture, correct mathematics, readability and
  testability, never feature count.
- Explain design decisions, threading choices and mathematics when you
  introduce them. Derive nontrivial math before you implement it.
- Work a few files at a time, one milestone at a time, with approval
  between milestones. Explain a large refactor before starting it.
- Commit only when asked.
- No new dependency without a reason and a yes. Declared ones are in
  `pyproject.toml`; persistence is the standard library's `sqlite3` (D17).
  Ruled out for now: React/Electron, Flask/FastAPI, external or cloud
  databases, Docker, cloud infrastructure, ML and DI frameworks.

## Hard rules

1. **No orders.** Brokerage access is read-only: no module calls
   `placeOrder`, `cancelOrder` or `reqGlobalCancel`. Never add automatic
   reconnection.
2. **Layering is enforced by `tests/test_layering.py`,** whose tables say
   which layer may import what. If your change fights the test, the design
   is wrong, not the test. GUI pages may call pure `models/` functions
   directly (D26).
3. **Only the GUI thread touches widgets.** Background work reaches the GUI
   through `events.py` (EventBus) or `tasks.py` (TaskRunner). Never call a
   blocking service or broker method from a widget callback.
4. **Quant modules follow `quant_hub/data/synthetic.py`:** the math in the
   module docstring (model, discretization, assumptions, units), validated
   inputs, no unexplained constants, and tests against closed forms where
   there are any. A `models/` module's papers go in the literature canon
   (`quant_hub/data/canon/`, D58).
5. **Do not build ahead.** Placeholders are intentional. Build what the
   current milestone asks and stop.
6. **Quant Hub is for anyone.** One person's accounts, holdings, thesis or
   settings belong in an extension package (`extensions.py`, D86, D87),
   which Quant Hub never imports. Extensions receive the whole `Core`, with
   no frozen interface: if you change `Core`, the hook, or a service an
   extension may use, say so in the PR.

## In the same pull request

- **A decision:** its entry in `DECISIONS.md`. Check the newest number on
  `main` and in open PRs first.
- **A milestone finished or planned:** `ROADMAP.md` (D152).
- **What a page needs, or says when it's empty:** the
  [user guide](docs/guide/README.md): `docs/guide/data.md`,
  `first-run.md`, and the page's entry under `docs/guide/pages/` (D150).
- **A command a trading routine names:** the routine.

## Commands

```bash
# Windows, Python 3.12. Use the launcher, not whichever python is on the path.
py -3.12 -m pip install -e ".[dev,ibkr]"   # once; [ibkr] optional
py -3.12 -m ruff check .                   # lint, before every commit
py -3.12 -m pytest -q                      # full suite, no display or network needed
py -3.12 -m quant_hub                      # launch the app
```

## Before you touch

- **The GUI or its tests:** `.claude/rules/gui.md`, the Qt and pyqtgraph
  traps, and ARCHITECTURE.md's GUI conventions.
- **Any test:** `.claude/rules/tests.md`.
- **Real data:** use a scratch copy of the store (`QUANT_HUB_SETTINGS`
  pointing at a copied `settings.toml`), never the live one.
- **Example tickers:** MSFT or AAPL, never one the maintainer holds. The
  pre-commit hook scans for holdings, account ids and balances (D131). If
  it flags your example, change the example; never bypass the hook.
- **A new command line:** call `safe_console()` first
  (`quant_hub/console.py`). A redirected Windows console is cp1252, where a
  β crashed a run.
- **A stored snapshot:** cite its stored hash. One stored before a field
  existed hashes differently once it's loaded again.
