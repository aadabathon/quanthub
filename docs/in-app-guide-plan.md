# The user guide inside the app: F1 opens the page's entry — the plan

**Status: approved 2026-12-09 (D163), every decision as recommended.
Planning only: nothing is built.** Each milestone needs the maintainer's
go (**do not build ahead**, AGENTS.md hard rule 5). The examples use
MSFT and AAPL.

**Why.** The user guide is done (D150 to D162,
[docs/guide/](guide/README.md)): every page has an entry in five parts,
and every empty page names the page and button that fill it. But it's
read on GitHub or in an editor, away from the page it describes. D150 put
in-app help off "once the guide exists"; the roadmap kept it under
"Later". This plan brings the guide into the window: F1 on any page
opens that page's entry, at "Shows nothing?" when the page is empty, and
Ctrl+K finds the guide and each entry. It adds no dependency: Qt renders
the Markdown.

Contents:
1. Where it lives
2. Rendering, with Qt's own Markdown
3. Links
4. Packaging
5. Each page's entry
6. Extensions' pages
7. Threading
8. The milestones
9. What stays out
10. The questions
11. Fit with the hard rules

## 1. Where it lives

Three places were weighed:
- **A Guide page in the sidebar,** a 33rd page in `_sections`. F1 would
  open it as a tab of the active page, hiding the page it describes. It
  would also be a page the guide must cover (`tests/test_guide.py` wants
  a row of `data.md` that it reads, and an entry).
- **A dialog.** Modal, it blocks the page. Modeless, it's a second window
  the workspace doesn't know: not docked, not saved with the layout.
- **A dock in the workspace, owned by the window (recommended).** The
  guide opens in the workspace like a page, docked to the right of the
  active page, not tabbed with it, so the page and its entry are side by
  side. It floats, tabs and is saved with the layout like any page (D55).
  It isn't one of the app's pages: the window adds it, as it adds Ctrl+K.

How it opens:
- **F1** opens the active page's entry (section 5).
- **Ctrl+K:** "Guide" opens the start page; "Guide: Heatmap", and one
  for every page, opens its entry; "Guide: the first run", "Guide: what
  feeds what" and "Guide: the commands" open those files.
- **A "?" button** in the top bar, beside the search, with the tooltip
  "Guide (F1)", so it can be found without knowing the key.

What it shows: the guide's file, with **Back** (also Alt+Left), **Start**
(the guide's start page) and **On GitHub** (the same file and heading in
the browser). Its width comes from the theme. When the screen has no room
for it beside the page, it joins the page's tabs, as any dropped page
does (`workspace.py`'s "Fit").

The window's own title, "Guide", is then taken: an extension's page with
that title is refused and reported, as any taken title is (section 6).

## 2. Rendering, with Qt's own Markdown

`QTextBrowser.setMarkdown` (PySide6 6.11.2, Qt's md4c importer, GitHub's
dialect) was tried on the eight files as they are. Offscreen, with the
theme applied, each file was loaded into a browser 1,000 and 640 pixels
wide. Its blocks, lists, tables and text fragments were then read back as
text and counted against the source. No screenshots were taken.

**What renders well:**
- **Tables:** all five, with the right rows and columns: the start page's
  codes (22 × 2), the first run's fetches (14 × 5), `data.md`'s table
  (26 × 4) and its second (7 × 2), and the desk's voices in `book.md`
  (6 × 2). Header cells are bold. At 640 pixels they wrap, with no
  sideways scroll.
- **Lists:** every item at its depth, one or two levels (book.md: 154 and
  32), and the numbered lists. A list item's second paragraph, and a code
  block inside a list item, are indented under it.
- **Code spans:** every one in a monospace font, including one that
  breaks across a line. `<date>`, `<SYM>` and `quant_hub.<name>` stay as
  text, not as tags.
- **Code blocks:** monospace lines, their language (`toml`, `text`,
  `python`) kept.
- **Links:** all 257 become links, each with its target as written.
- **Bold, italic,** and β, …, —, ± and $100,000. The quoted example
  address, `you@example.com`, isn't made a mail link.
- **Speed:** 0.6 to 2.4 ms a file. The largest, `companies.md`, is
  38 KB.

**What renders badly,** with each fix:
1. **Headings have no anchors.** Qt names none, so `#daily-bars` and every
   entry's anchor go nowhere, and `setSource` with an anchor stays at the
   top. Fix: after loading, each heading gets the anchor GitHub gives it,
   from the slug `tests/test_guide.py` already computes. Tried:
   `scrollToAnchor("heatmap")` then scrolls to the Heatmap heading.
2. **Links are the palette's default blue, `#0000ff`:** about 2:1 on the
   card surface, `#0f1522`, where the theme's inks are all 4.5:1 or more.
   Visited links are `#ff00ff`. Fix: the theme sets the palette's link
   colors, to `accent_hover` (`#388bfd`, about 5.5:1).
3. **Code is only a change of font,** to the generic "monospace", with no
   background, not the theme's Cascadia Mono. A code span reads like body
   text in another font. Fix: the theme's mono font, on the `raised`
   surface.
4. **Tables have 1-pixel gray (`#808080`) outset borders,** no header
   fill and 4 pixels of padding. Fix: borders in the theme's `border`,
   solid; `SPACE_S` padding; the header row on `raised`.
5. **Headings are bold, a step or more larger, with no space above:** a
   `####` is body size, and sections run together. Fix: sizes from the
   theme's title sizes, and margins from its spacing scale.
6. **With links left to Qt, a link to a `.py` file loads the source into
   the browser as text.** Fix: Qt opens no link (`setOpenLinks(False)`).
   Each click comes to the app as the link written in the file (tried: a
   click gave `../../guide-plan.md#3-a-pages-entry`), and section 3 says
   where it goes.

**Styling goes through `theme.py`.** Fixes 2 to 5 are one function there,
which styles a loaded document from the palette and the spacing scale.
The palette's link colors are set in `apply_theme`. The viewer calls the
function after each load, and carries no color or size of its own.

## 3. Links

The viewer decides where each link goes:

| Link | Example | Opens |
|---|---|---|
| An anchor | `#daily-bars` | the same file, at that heading |
| Another guide file | `../data.md#daily-bars` | that file in the viewer, at that heading |
| Any other file in the repository | `../../../quant_hub/models/garch.py`, `../../../DECISIONS.md#d143--…`, `../../guide-plan.md` | that file on GitHub, in the browser, at `main` |
| A web address | none in the guide today | the browser |
| Anything else (`mailto:`) | none | nothing; it's logged |

Why GitHub for the rest, rather than the file on disk:
- **A copy installed without the clone has no files.** GitHub always has
  them.
- **On Windows, opening a `.py` file through the system runs it.** The
  Python launcher is its default program, so a link to a command's module
  would start the command.
- **GitHub renders `DECISIONS.md` and the plans** with the anchors the
  guide's links use: the test's slug is GitHub's.

The cost: it needs the network, and `main` can be ahead of the installed
code. Quant Hub has no release tags, so there's no version to link to
instead. The repository's address is one constant, the public one the
README's "Getting started" already gives.

## 4. Packaging

`docs/guide/` is outside the `quant_hub` package, so only a clone has it.
Three ways to have it at run time:

- **Move the guide into the package,** as `quant_hub/guide/`, package
  data read with `importlib.resources`, as the literature canon is
  (`quant_hub/data/canon/`). Every install would then have it. What
  changes:
  - eight files move. Their links to the root and to the code keep their
    depth (`quant_hub/guide/pages/` is as deep as `docs/guide/pages/`),
    but the five to the guide's plan change;
  - every link into the guide from elsewhere changes: 51, of which 45 are
    in the README and the rest in AGENTS.md, CLAUDE.md, ROADMAP.md and two
    plans, and the path wherever it's named in text (TRADING_CHAT.md
    too). DECISIONS.md's 13, in D150 to D162, would break on GitHub
    unless the history is edited;
  - the tests' `GUIDE` path moves;
  - on GitHub, the guide sits among the code, not under `docs/`.
- **setuptools data, without moving it:**
  - package data can't reach outside the package's folder;
  - `data-files` installs under the environment's prefix, setuptools
    discourages it, and an editable install skips it;
  - mapping `docs/guide/` in as a package of its own is a trick editable
    installs treat differently.

  Ruled out.
- **Read the clone's folder, with GitHub as the fallback
  (recommended).** The guide is `docs/guide/` beside the installed
  `quant_hub`, which is where it is in a clone installed with `pip install
  -e`, the README's only install. When it isn't there, F1 and Ctrl+K open
  the same file and heading on GitHub, in the browser. GitHub gives the
  same anchors, so F1 still lands on the entry. What changes:
  - for the tests: nothing. They read `docs/guide/` as today. One new
    test: with the folder missing, the guide's location says so and gives
    the GitHub address;
  - for GitHub's rendering of the links: nothing.

If Quant Hub is ever installed without a clone, moving the guide into
the package is the step to take then.

## 5. Each page's entry

**The map.** A page's entry is a heading. It's `## <page name>` in the
area's file, and its anchor is the slug of that name: Heatmap is
`pages/markets.md#heatmap`, and What-if is `pages/book.md#what-if`. The
Data page's is `data.md#the-data-page`. `tests/test_guide.py` already
keeps this list as `AREAS` and `DATA_PAGE`, with the slug. They move into
a small module the app and the test both import, `quant_hub/guide.py`.
It's toolkit-free, like `extensions.py`, so it's tested without a display.
It holds:
- the guide's location and its GitHub address (section 4);
- `AREAS`, `DATA_PAGE` and the slug;
- each page's entry, as a file and an anchor, or none;
- where a link goes (section 3).

**F1:**
- **On a page with an entry,** it opens the entry, scrolled to its heading.
- **On an empty page,** it opens the entry scrolled to its "Shows
  nothing?". That's a bold line, not a heading, so it has no anchor on
  GitHub. The viewer finds it after the entry's heading and gives it one.
  A page is empty when it shows what the quote test reads
  (`tests/test_guide_empty_states.py`): an `EmptyState`, or a `Note` not
  marked `reading`. Its header's status line doesn't count, since it also
  carries good news, such as Markets' "Updated 6 quotes".
- **On a page with no entry** (an extension's, section 6), it opens the
  start page, with a note above it: the page has no entry here; the
  extension that added it documents it.
- **From a floating page** too: the key works across the app, not just in
  the main window.

**The tests:**
- **Every registered page's F1 target exists:** for each page `_sections`
  registers, its entry's file exists, its anchor is one of that file's
  headings, and the entry has its "Shows nothing?". All 32, without a
  display.
- **F1 lands where it should,** offscreen on an empty scratch store: on an
  empty page at "Shows nothing?", on a page with something to show at the
  heading, and on the Data page at `data.md`'s entry.
- **Ctrl+K has a "Guide: <page>"** for every page.

A new page then needs its place in `AREAS`, in the same pull request as
its entry. The test already fails without the entry.

## 6. Extensions' pages

An extension documents its own pages, in its own repository (D150,
[guide-plan.md](guide-plan.md) section 4). Two ways for F1:
- **Nothing to add:** F1 on an extension's page opens the start page with
  the note of section 5. This needs no change to the hook, and comes with
  F1 (H2).
- **An optional `guide` on `PageSpec` (recommended, as its own last
  milestone, H3):** a path to a Markdown file that the extension ships.
  F1 opens it at the heading whose slug is the page's title, else at its
  top, and Ctrl+K lists it. Links in it to Markdown files beside it open
  in the viewer, and web addresses in the browser. Anything else is logged
  and left, since Quant Hub doesn't know the extension's repository. A
  file that's missing gives the note, and a warning in the log.

**The hook's surface changes twice,** each said in its pull request
(AGENTS.md hard rule 6):
- **H1:** the title "Guide" is taken, by the window.
- **H3:** `PageSpec` gains `guide`, optional, `None` by default. An
  extension that doesn't set it works as before. `extensions.py` stays
  free of Qt: it's a path.

## 7. Threading

AGENTS.md hard rule 3: never call a blocking service or broker method from
a widget callback; submit it to the TaskRunner. Opening the guide reads
one local file of at most 38 KB and parses it, in 0.6 to 2.4 ms. That's
no service and no network: **it runs on the GUI thread.** The TaskRunner
would make it worse. It has one worker thread (D1, D9), so help asked for
during Movers' Fetch latest would wait the fetch's 3½ minutes.

The file is read again each time it's opened, not kept, so an edit to the
guide shows at once. Links to GitHub and the web open through
`QDesktopServices`, as News, Filings and Insiders already open theirs.

## 8. The milestones

One pull request each, with its own decision:
1. **H1, the guide in a dock.** `quant_hub/guide.py` with the location,
   the slug (moved from the test) and where a link goes; the viewer in
   `gui/`, with Back, Start and On GitHub; the theme's styling and link
   colors; the workspace opening it beside the active page; Ctrl+K
   "Guide", and the "?" button. The guide's start page says how to open
   it.
   - **Tests, without a display:** the slug is GitHub's (the test's cases,
     moved); each kind of link goes where section 3 says; the location
     falls back to GitHub when the folder is missing.
   - **Tests, offscreen:** each of the eight files loads with an anchor on
     every heading; every link in them opens a guide file or a GitHub
     address, none nowhere; clicking a guide link changes the file, and
     clicking a code link hands the opener (faked) its GitHub address
     without leaving the file; Back returns; the link ink is 4.5:1 or more
     on the surface. The suite's test that nothing flashes as its own
     window at startup still passes.
2. **H2, F1 and the entries.** `AREAS` and `DATA_PAGE` move into
   `quant_hub/guide.py`; F1, at "Shows nothing?" on an empty page; Ctrl+K
   "Guide: <page>" and the three files; the note for a page with no
   entry. The guide's start page and `first-run.md` say F1.
   - **Tests:** section 5's three, and F1 from a floating page, and the
     note on a test extension's page.
3. **H3, an extension's own entry** (section 6, if wanted). `PageSpec`'s
   `guide`, passed to the window beside the Ctrl+K codes; F1 and Ctrl+K
   for it; `extensions.py`'s docstring and the README's "Extending Quant
   Hub".
   - **Tests:** `PageSpec` refuses a `guide` that isn't a Markdown path;
     F1 on a test extension's page opens its file, from a scratch folder,
     at its heading; a missing file gives the note.

## 9. What stays out

- **Search inside the guide.** Ctrl+K finds the files and the entries,
  not words in them. Ctrl+F within the open file would be small, later,
  if asked for.
- **A documentation site, a Markdown library, or rendering through
  WebEngine:** no new dependency (D150).
- **Help on each control or card,** tooltips beyond today's, or a "What's
  this?" mode.
- **A link from a message to its own line** in "Shows nothing?". F1 lands
  on the part, not the line.
- **Showing code, `DECISIONS.md` or the plans in the app.** They open on
  GitHub (section 3).
- **Editing the guide in the app.** It stays Markdown in the repository,
  changed with the code it describes.
- **Screenshots and images:** none, as D150 decided.
- **Linking to a release:** Quant Hub has no release tags.

## 10. The questions

Each has a recommendation; the maintainer decides. All seven were
approved as recommended (D163).
1. **Where it lives.** Recommended: a dock beside the active page, owned
   by the window, opened by F1, Ctrl+K and a "?" button in the top bar.
   The alternatives are a 33rd page in the sidebar, or a dialog.
2. **Packaging.** Recommended: read the clone's `docs/guide/`, and open
   GitHub when it isn't there. Nothing moves. The alternative is moving
   the guide into the package, so every install has it, at the cost of
   56 links (51 into the guide, 5 out of it) and 13 in the history.
3. **Links outside the guide.** Recommended: GitHub, at `main`. The
   alternative opens files on disk: Markdown in the viewer, and code in
   an editor, never through the system's default for `.py`, which runs
   it.
4. **F1 on an empty page.** Recommended: at "Shows nothing?". The
   alternative is the entry's top, every time.
5. **Extensions.** Recommended: H3's optional `guide`, as the last
   milestone. The alternative is nothing more than H2's note.
6. **The GUI thread.** Recommended: reading the guide's file there is
   within hard rule 3, since it's a local read of a few milliseconds and
   no service (section 7).
7. **The order.** Recommended: third in the roadmap's "Next", after
   Godel's priority 4 and priority 3's market tranche. H1 to H3 are small,
   and can go between two of those milestones instead.

## 11. Fit with the hard rules

1. **No orders:** the guide is read; nothing touches the broker.
2. **Layering:** `quant_hub/guide.py` imports only the standard library.
   The viewer, the styling and the shortcut are in `gui/`, so Qt stays
   there. `extensions.py` gains, at most, a path.
3. **The GUI thread:** section 7.
4. **Quant modules:** none.
5. **Do not build ahead:** H1 to H3, one at a time, each on the
   maintainer's go.
6. **For anyone:** nothing here is about one person's accounts. The
   repository's address is the public one, and an extension's pages are
   its own repository's to document.
