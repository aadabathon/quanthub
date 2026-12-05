# AGENTS.md — working in this repository

Read this first. [ARCHITECTURE.md](ARCHITECTURE.md) explains how the system
works. Design decisions are cited by number (D17, D31, …) in the code: do
not relitigate them silently. [DECISIONS.md](DECISIONS.md) records each one
from D127 on (D127): a change and its decision go in one pull request
here. Check the newest number on `main` and in open pull requests before
you number one. [ROADMAP.md](ROADMAP.md) says what comes next, in order:
a pull request that finishes or plans a milestone updates it in the same
pull request (D152). [docs/guide/](docs/guide/README.md) is the user
guide (D150): a change to what a page needs, or to what it says when
it's empty, updates the guide in the same pull request. That's the
page's rows in `docs/guide/data.md` and `first-run.md`, and its entry
under `docs/guide/pages/` once it has one. `tests/test_guide.py` fails
when a page or a Ctrl+K code is missing from the guide, or a link in it
doesn't resolve. `tests/test_guide_empty_states.py` fails when a page,
opened on an empty store, shows a message its entry's "Shows nothing?"
doesn't quote; a note that explains how to read the page, rather than
reports, is marked `Note(reading=True)` and skipped (D160).

**Two kinds of chat.**
- **Working on the code** follows this file.
- **Running a trading routine** (`/setup`, `/morning`, `/week`, `/consider`,
  `/review`, `/scorecard`, in `.claude/skills/`) follows
  [TRADING_CHAT.md](TRADING_CHAT.md) instead. There you're the user's
  analyst, reading Quant Hub's commands, and you change no code (D130).
- **A change to a command a routine names** updates the routine in the
  same PR. `tests/test_agent_routines.py` fails when a routine names a
  command, subcommand, flag or profile field that doesn't exist.

## The maintainer and how to work with them

The maintainer intends to understand, maintain, and extend **every line** of
this codebase themselves — the standing constraint is:

- This is a long-term project, not a code-generation target. Optimize for
  clean architecture, mathematical correctness, readability, testability, and
  extensibility — never feature count.
- Explain significant design decisions, threading choices, and mathematics
  when introducing them. Derive nontrivial math before implementing it.
- Work in small increments: a few files at a time, milestone-by-milestone,
  with the maintainer's approval between milestones. No large refactors without an
  explained justification first.
- No new dependencies without an explanation of why. Currently allowed:
  numpy, pandas, matplotlib, PySide6, pyqtgraph, qtawesome (the Qt GUI,
  D31 — a heavy desktop app is accepted), ibapi (optional), pytest.
  Local SQLite persistence via the standard-library `sqlite3` is allowed
  and is the preferred persistence mechanism for historical market data
  (D17). Explicitly banned for now: React/Electron, Flask/FastAPI, external
  database infrastructure (PostgreSQL/MySQL/Redis/Dockerized/cloud DBs),
  Docker, cloud infra, ML frameworks, DI frameworks.

## Hard rules

1. **No orders.** Quant Hub is read-only with respect to the brokerage.
   - No module calls `placeOrder`, `cancelOrder` or `reqGlobalCancel`.
     `tests/test_layering.py` enforces it, comments included.
   - Do not add reconnect-automatically behavior anywhere.
2. **Layering is enforced by `tests/test_layering.py`** — Qt libraries
   appear only in `gui/` and `app.py` (and tkinter nowhere); `data/`
   imports nothing from other layers and never ibapi; only `broker/` may
   import ibapi; `models/` knows only `data/`; `storage/` knows only `data/`
   and sqlite3; `importers/` and `providers/` (online data, the SEC) know
   only `data/` and the stdlib (pandas too, for importers);
   `visualization/` and `services/` never import the GUI. GUI
   pages may call pure `models/` functions directly (no service wrapper
   needed, D26). If your change fights the layering
   test, your design is wrong, not the test.
3. **Only the GUI thread touches widgets.** Background → GUI crossings go
   through `events.py` (EventBus) or `tasks.py` (TaskRunner). Never call a
   blocking service/broker method directly from a widget callback — submit it
   to the TaskRunner.
4. **Quant modules follow the GBM exemplar** (`quant_hub/data/synthetic.py`):
   math documented in the module docstring (model, discretization,
   assumptions, units), validated inputs, no unexplained constants, tests
   including statistical validation against closed forms where possible.
   The papers a `models/` module implements are in the literature canon
   (`quant_hub/data/canon/`, their `lives_in`), with their DOIs checked;
   `tests/test_literature.py` fails otherwise (D58).
5. **Do not build ahead.** Placeholders are intentional. Build what the
   current milestone asks and stop.
6. **Quant Hub is for anyone.** Nothing here encodes one person's
   accounts, holdings, thesis or settings: that belongs in an extension
   package, which adds its pages and Ctrl+K commands through
   `extensions.py` (D86, D87).
   - Quant Hub never imports an extension. `tests/test_layering.py`
     allows only the standard library, `quant_hub` and the dependencies
     declared in `pyproject.toml`.
   - The suite runs with extensions off (`tests/conftest.py`), so it
     tests what a fresh clone gets.
   - Extensions receive the whole `Core`, with no frozen interface. A
     change to `Core`, a service an extension may use, or the hook
     itself can break one: say so in the PR.

## Commands

```bash
# from quanthub/  (Windows; the project runs on Python 3.12)
py -3.12 -m pip install -e ".[dev,ibkr]"   # once; [ibkr] optional
py -3.12 -m ruff check .                   # lint (CI runs it first)
py -3.12 -m pytest -q                      # full suite, no GUI/network needed
py -3.12 -m quant_hub                      # launch the app
```

On Windows, use the `py -3.12` launcher so the project's interpreter runs,
not whichever `python` is first on the path.

**GUI work (Qt, D31).** Build pages from `gui/components.py`, style
through `role`/`variant` properties resolved in `gui/theme.py` (no colors
or font sizes in pages), and render charts with the pyqtgraph widgets in
`gui/charts.py`; see ARCHITECTURE.md's GUI conventions. Smoke tests run
headless (`QT_QPA_PLATFORM=offscreen`, see `tests/test_gui_smoke.py`). For
screenshots, build with `quant_hub.app.create_app()`, `show()`, pump
`app.processEvents()`, then `window.grab().save(path)`. That captures the
window itself, whatever is in front of it. pyqtgraph hover only fires with
`mouseRateLimit=0` (set in the theme) and on real mouse-move events sent to
the canvas viewport (`QTest.mouseMove` doesn't reach an inactive window).
In pyqtgraph 0.14, enable `setClipToView`/`setDownsampling` on a curve only
*after* adding it to a plot: an item created with `clipToView=True` crashes
during `addItem` (the scene sees it before its ViewBox does). Screenshot and
driver scripts should point `AppConfig(db_path=...)` at a copy of the store:
pages save UI state on hide. More pyqtgraph traps: `PlotCurveItem` ignores a
plot's log mode (transform x yourself; `PlotDataItem` handles it), and an
`AxisItem.tickStrings` override must route `self.logMode` to
`logTickStrings` itself. Outside a running event loop (tests, scripts),
`deleteLater()` never fires: flush it with
`QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)` or windows
pile up. Scripts outside the project dir need `PYTHONPATH=...\quanthub`
(the editable install is not on every interpreter path).

Wrapped text in a `ScrollPage`'s main column squeezes the cards below it:
the body opts out of height-for-width, so a wrapped label's real height
isn't counted in the page minimum, and the layout takes the difference
from a neighbour (D48). Put long wrapped text in the fixed-width side
panel, or use a table or an elided subtitle. Even in the side panel, a
wrapped `Note` gets the height of a guessed, wider line and can lose its
last line: give it the width it will have (`Note(..., width=...)`) and it
sets its own minimum height (D49). Check a new page's geometry (each
card's height against its `minimumSizeHint`, each table's columns against
its viewport) as well as its pixels. `DataTable.balance_columns` never
shrinks a column below its natural width; pin long text columns with
`fix_column` so they elide. A page's minimum width sets the window's:
the sidebar plus the open pages, where a tab group needs its widest page
and groups side by side add up. So keep every page within a 1280 px
window, half of a 2560 px monitor. A smoke test checks this with Windows
fonts. Data-dependent text in a row of controls goes in an `ElidedLabel`,
or it widens the page as the data grows.

Card grids (D56, `gui/card_grid.py`):
- **A new card goes on the page's grid** with a stable name (it keys
  the saved layout) and a default place. Side-panel cards use
  `add_column(..., min_width=SIDE_PANEL_WIDTH)`. Renaming a card drops
  its saved place.
- **No fixed widths on cards.** The grid sizes them, so a card's width
  comes from its columns, never `setFixedWidth`.
- **Let the grid settle in tests.** It lays out once more after content
  changes (one event-loop turn), so a test that measures or hovers right
  after a render calls `_settle(app)` first.

Docked pages (D55, `gui/workspace.py`):
- **Shown is the workspace's call.** Qt parks a group's back tabs outside
  the workspace instead of hiding them, so a back tab's `isVisible()` is
  true. Ask `window._workspace.shown()`.
- **Navigate with `show_page`.** It opens a closed page as a tab of the
  active one, and it has run the page's `on_show` when it returns (once the
  window is shown).
- **Splits in tests.** Split a page that's alone or the front tab
  (`splitDockWidget(left, right)` right after `show_page(right)`). Qt nests
  a split of a back tab inside the tab group, which leaves a page that's
  neither a tab nor beside the others. Offscreen, the screen is 800 px and
  every page is wider, so the fit check turns any split into a tab. Tests
  that need pages side by side give it a wide screen (`_wide_screen`).

Qt WebEngine (the 3D surface, D32):
- **Load order.** Import `QtWebEngineWidgets` before the `QApplication`
  exists (`app.py` does, through the page imports).
- **No draws while hidden.** Chromium stalls drawing in a hidden view, so
  `Surface3D` only sends a figure while shown, and its loading cover sits
  over the view instead of hiding it.
- **Offscreen tests.** Offscreen WebGL is reliable only for a process's
  first web view, and even then shader compiles sometimes fail. That's
  why the real-draw test runs in a subprocess and skips on WebGL errors.
- **Screenshots.** `window.grab()` does capture the web view.

## Lessons from past sessions (D113)

Each of these went wrong at least once. Most are now checked; the rest are
habits.

- **Lint, then test.** `py -3.12 -m ruff check .` before committing (CI runs
  it, pinned to the version in the dev extra), then the full suite.
- **Edit files with a script you write to a file,** then run it. Shell
  heredocs and nested quoting mangle backslashes: `\n` and `\b` came out
  doubled or lost, and once a regex silently matched nothing. When a test
  checks a pattern, give it a line it must catch.
- **Example tickers are MSFT or AAPL,** never one the maintainer holds. The
  pre-commit hook (`.githooks/pre-commit`, on once
  `git config core.hooksPath .githooks` is set) runs the holdings scan,
  `tools/holdings_scan.py` (D131). It refuses a commit that carries a held
  symbol, an account id or a balance, read fresh from the profile's
  download folders. Change the example; never bypass the hook.
- **Tests don't expire.** Dates are relative to today, never fixed: a fixed
  window once passed and failed the suite.
- **GUI tests wait for a condition** (`wait_for`), never a fixed number of
  event-loop passes: a worker's result can land on any pass.
- **Share fixtures through `conftest.py`,** not by importing one test
  module from another.
- **An optional package's tests skip without it** (`pytest.importorskip`).
  CI installs `.[dev,ibkr]` so they run there too.
- **Command lines call `safe_console()` first** (`quant_hub/console.py`). A
  redirected Windows console is cp1252, where a β crashed a run.
- **A stored snapshot is cited by its stored hash.** One stored before a
  field existed hashes differently once loaded again.
- **Real-data checks run on a scratch copy of the store**
  (`QUANT_HUB_SETTINGS` pointing at a copied `settings.toml`), never on the
  live one.
- **Nothing private in this public repository:** the private package's
  name, its plan files and its rule file stay out
  (`tests/test_public_hygiene.py`, and the hook's `--public` scan).
  Neither does anything named like a user's personal state files
  (`profile.toml`, `thesis.md`): those live in the state folder.

## Repo layout note

Generated artifacts (`__pycache__/`, `*.pyc`, local DBs) are `.gitignore`d,
untracked, and never project state. Commit only when the maintainer asks.
