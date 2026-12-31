---
paths:
  - "quant_hub/gui/**/*.py"
  - "tests/*gui*.py"
  - "tests/*page*.py"
  - "tests/*chart*.py"
  - "tests/test_card_grid.py"
---

# GUI traps (Qt, pyqtgraph)

The conventions (components, theme, charts, card grid, docks) are in
ARCHITECTURE.md's "GUI conventions". These are the traps that aren't
visible in the code.

**Screenshots and scripts**
- Build with `quant_hub.app.create_app()`, `show()`, pump
  `app.processEvents()`, then `window.grab().save(path)`. It captures the
  window whatever is in front of it, web views included.
- Point `AppConfig(db_path=...)` at a copy of the store: pages save UI
  state on hide.
- Outside a running event loop, `deleteLater()` never fires. Flush it with
  `QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)`, or
  windows pile up.

**pyqtgraph 0.14**
- Enable `setClipToView`/`setDownsampling` on a curve only *after* adding it
  to a plot. An item created with `clipToView=True` crashes in `addItem`.
- `PlotCurveItem` ignores a plot's log mode: transform x yourself, or use
  `PlotDataItem`. An `AxisItem.tickStrings` override must send
  `self.logMode` to `logTickStrings` itself.
- Hover fires only with `mouseRateLimit=0` (set in the theme) and on real
  mouse-move events sent to the canvas viewport. `QTest.mouseMove` doesn't
  reach an inactive window.

**Sizes**
- Long wrapped text in a `ScrollPage`'s main column squeezes the cards below
  it (D48). Put it in the side panel, or use a table or an elided subtitle.
- A wrapped `Note` needs the width it will have (`Note(..., width=...)`), or
  it can lose its last line (D49).
- `DataTable.balance_columns` never shrinks a column below its natural
  width. Pin long text columns with `fix_column` so they elide.
- Data-dependent text in a row of controls goes in an `ElidedLabel`, or it
  widens the page as the data grows.
- Every page fits a 1280 px window. A smoke test checks it with Windows
  fonts.
- Check a new page's geometry as well as its pixels: each card's height
  against its `minimumSizeHint`, each table's columns against its viewport.

**Card grid (D56)**
- A new card needs a stable name, which keys the saved layout: renaming a
  card drops its saved place. Side-panel cards use
  `add_column(..., min_width=SIDE_PANEL_WIDTH)`.
- Never `setFixedWidth` on a card. The grid sizes them.

**Docks (D55)**
- Ask `window._workspace.shown()`, not `isVisible()`: Qt parks a group's back
  tabs outside the workspace, and they report visible.
- Navigate with `show_page`. The page's `on_show` has run when it returns,
  once the window is shown.

**Qt WebEngine (D32)**
- Import `QtWebEngineWidgets` before the `QApplication` exists.
- Chromium stalls drawing in a hidden view, so `Surface3D` sends a figure
  only while shown, and its loading cover sits over the view.
- Offscreen WebGL is reliable only for a process's first web view, so the
  real-draw test runs in a subprocess and skips on WebGL errors.

**GUI tests**
- Wait for a condition (`wait_for`), never a fixed number of event-loop
  passes.
- Call `_settle(app)` before measuring or hovering: the grid lays out once
  more after content changes.
- Split a page that's alone or the front tab (`splitDockWidget(left, right)`
  right after `show_page(right)`). Offscreen the screen is 800 px, so the
  fit check turns any split into a tab: use `_wide_screen` for pages side
  by side.
