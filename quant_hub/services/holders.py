"""Holders (HDSa, D170, D172): the SEC's 13F windows imported, and a
company's holders read from the store.

``data/holders.py`` has the rules, ``providers/sec_13f.py`` reads the
SEC's files, and ``storage/holders_store.py`` keeps them; the design is
``docs/godel-holders-design.md``. HDSb adds the page and the read command
on this service.

Fetching (the design's section 7)
---------------------------------
On request only: the data sets come quarterly, so nothing runs at launch.
``plan`` returns ``Step`` objects for a ``StepChain`` (D142), one window
a task:
- **The listing page first,** read each time (two folders).
- **"Fetch holders"** (``plan()``): the newest window, and the window of
  the quarter before it, so changes have something to compare to: each
  when it isn't imported, or when a CUSIP mapped since it was read is held
  in its quarter and has no rows (it's read again, the design's section
  7). About 200 MiB the first time.
- **"Fetch 8 quarters"** (``plan(eight=True)``): every window whose main
  period is among the newest eight, newest first, for the totals.
  Per-holder rows stay the newest two quarters' (D170, answer 1).
- **Each window:** downloaded to a temporary file through
  ``SecClient.download`` (the identity and throttle), imported, and the
  file deleted, whatever happens. The zip is never kept.

Importing one window (``import_window``)
----------------------------------------
1. **The filings:** every filing in the window, with the stored filings of
   the same periods, and rule 2 over them all: which stand.
2. **The periods kept:** the newest window's main period :math:`P`
   (stored or this one): rows for :math:`P` and the quarter before, totals
   for :math:`P` and the seven before.
3. **The lines,** streamed one filing at a time (``holdings``), only for
   filings that stand and whose period is kept:
   - **rows** for each standing filing in the two newest quarters and
     each mapped CUSIP (``cusip_tickers`` with a ticker); the filing's
     earlier rows are cleared first, so a window read twice stores once;
   - **totals** for every CUSIP, from the filings this import counts.
4. **Counting into the totals.** A standing filing is counted once, and
   a counted filing is never taken back out:
   - **a base** (an original or a restatement) is counted unless another
     base of its filer and quarter already is;
   - **a new-holdings amendment** is counted when it stands, as an
     addition, its CUSIPs as new holdings for the filer (what such an
     amendment is for).

   Within one window, and across windows imported newest first (as both
   plans do), this is rule 2 exactly. The one case it isn't: a restatement
   that arrives in a *later* window than the report it replaces, which
   next quarter's window brings for the quarter before. Its rows replace
   the report's exactly (rule 2 needs no lines of a filing that's out),
   but the totals keep the report as first counted, since its lines for
   unmapped CUSIPs aren't stored to take out. The figures for the two
   kept quarters are read from the rows (``view``), so they're exact; the
   totals of older quarters and of unmapped names carry it, and the
   import says how many it kept (``Imported.kept_as_counted``).
5. **One transaction** writes the filings and their flags, adds the
   totals, deletes the rows of filings that no longer stand, prunes rows
   and totals outside the periods kept, and records the window.

Reading (``view``)
------------------
**A split that isn't stored** (section 4.6, HDSb). Last quarter's shares
are split-adjusted from S3's stored splits. Where none is stored between
the two quarter ends, the view runs D57's gap test (``data/splits.py``)
over the ticker's closes between them: S3's sessions, which are as
traded, and any traded daily bars. A split-sized overnight gap there means
the splits weren't fetched for that stretch, so the view warns, naming the
day and the ratio. Massive's daily bars are split-adjusted, so they never
show one; S3's sessions are what can. Where a session between two of them
isn't stored, the test doesn't cross (D179): weeks apart isn't overnight.

From the store only. A ticker's CUSIPs are the map's rows for it (more
than one across a CUSIP change), summed. For the quarter shown and the one
before: each filer's rows summed (its report and any additions), last
quarter's shares split-adjusted (rule 5), each holder's change and kind,
the value at the quarter's price (rule 4), the share of shares outstanding
(rule 6) and how complete the quarter is. Over the quarters: the two kept
quarters from the rows, older ones from the totals.

**Without the quarter before** nobody's change is known, so every holder
is "not compared" and a note says why. The older quarter kept is always
so: the one before it isn't kept (D170, answer 1). The newest is until the
window before it is read, or read again for a ticker mapped since.

A filer with options and no shares in either quarter isn't listed as a
holder (rule 6: holders hold shares); its options are in the quarter's
puts and calls.

Measured (2026-12-16, the two newest windows, on a scratch store)
-----------------------------------------------------------------
- **A window** takes about 35 s to import (the stream, 760,000 to 780,000
  rows, the totals), at a peak working set of 179 MiB for the whole
  process, 83 MiB before it. The design's bare parse peaked at 24 MiB:
  the rest is the totals for every CUSIP, the filings and a batch of rows.
- **Two quarters** grew the store by 118 MiB: 1,519,723 rows.
- **Read in either order,** the rows were identical. Read oldest first,
  64 restatements in the newer window replaced reports already in the
  older window's totals (step 4): Q2's summed shares differed by 0.09%
  across 30,204 CUSIPs.
- **New-holdings amendments counted as new holdings** (step 4) put 4
  filers twice in MSFT's Q2 totals and 4 in AAPL's, of about 6,290
  holders each; the shares agree exactly. The view reads both kept
  quarters from the rows, so it shows the exact count.

Every call runs on the TaskRunner.
"""

from __future__ import annotations

import logging
import tempfile
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from quant_hub.data.fundamentals import Fact
from quant_hub.data.holders import (
    CLOSE_REACH_DAYS,
    NOT_COMPARED,
    Change,
    Completeness,
    Figures,
    Filing,
    Holding,
    Price,
    change,
    close_on,
    completeness,
    figures,
    filing_status,
    median_price,
    outstanding_for,
    previous_quarter,
    quarter_price,
    quarters_back,
    resolve,
    share_factor,
)
from quant_hub.data.share_count import NOT_STORED
from quant_hub.data.splits import SplitGap, split_gaps
from quant_hub.data.trading_calendar import trading_days
from quant_hub.data.types import PriceBasis
from quant_hub.providers.massive import SOURCE
from quant_hub.providers.sec_13f import (
    LISTING_URL,
    ThirteenFError,
    Window,
    holdings,
    listing,
    open_window,
    read_filings,
)
from quant_hub.providers.sec_edgar import SecClient, SecError
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.market_summary import Step, StepResult
from quant_hub.services.not_stored import NotStoredError
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.holders_store import (
    HoldersStore,
    StoredFiling,
    StoredWindow,
    Total,
)
from quant_hub.storage.market_store import MarketStore

_logger = logging.getLogger(__name__)

HOLDINGS_QUARTERS = 2         # D170, answer 1: per-holder rows
TOTALS_QUARTERS = 8           # D170, answer 1: per-name totals
ROW_BATCH = 50_000            # rows a write, so an import never holds a window's rows
NO_IDENTITY = ('fetching 13F holdings needs your SEC identity: add [sec] identity = "Your Name '
               'you@example.com" to settings.toml and restart')
# What the page says when it can't show holders (the design's section 8),
# each naming its fix, so the guide can quote it (D159).
NO_DATA = ("No 13F data stored", "press Fetch holders")
NOT_MAPPED_FIX = ("fetch the S&P 500's holdings on the Heatmap, or a fund that holds it with "
                  "Ctrl+K's Fetch fund holdings…")
MAPPED_LATER = "{ticker} was mapped after this quarter was read: press Fetch holders to read it again"
PREVIOUS_NOT_KEPT = ("changes aren't shown: holders are kept for two quarters, and {previous}'s "
                     "aren't among them")
PREVIOUS_NOT_READ = ("changes aren't shown: {previous}'s holders haven't been read: press Fetch "
                     "holders")
SPLIT_NOT_STORED = ("the closes show a {ratio} split on {day} that isn't stored, so last "
                    "quarter's shares aren't adjusted for it: press Fetch latest on the Movers "
                    "page, which stores the splits")
ROWS, TOTALS = "holders", "totals"          # where a quarter's figures came from


@dataclass(frozen=True)
class Imported:
    """What one window gave."""

    window: str
    period: date                    # its main period
    filings: int                    # in the window
    standing: int                   # of them, standing (rule 2)
    rows: int                       # holdings rows written
    totals: int                     # (CUSIP, period) totals added to
    lines: int                      # holdings lines in the window
    principal: int                  # PRN lines left out
    untyped: int                    # amendments without a type, skipped
    unreadable: int                 # filings or lines that couldn't be read
    dropped: int                    # stored filings that no longer stand
    kept_as_counted: int            # restatements of a counted report (step 4)
    seconds: float

    @property
    def note(self) -> str:
        parts = [f"{self.window}: {self.filings:,} filings ({self.standing:,} standing), "
                 f"{self.rows:,} holdings rows, totals for {self.totals:,} CUSIPs and quarters"]
        if self.untyped:
            parts.append(f"{self.untyped} amendments without a type skipped")
        if self.unreadable:
            parts.append(f"{self.unreadable} unreadable")
        if self.kept_as_counted:
            parts.append(f"{self.kept_as_counted} restatements of reports already in the totals "
                         "(rows replaced, totals kept)")
        return "; ".join(parts)


@dataclass(frozen=True)
class Holder:
    """One manager's holding of the company in the quarter shown, beside
    the quarter before (rule 5)."""

    cik: int
    manager: str
    accession: str                  # the report a row opens: the base, else an addition
    shares: float
    shares_sole: float
    puts: float
    calls: float
    filed_value: float              # the filer's own number, in dollars
    value: float | None             # shares x the quarter's price
    share_outstanding: float | None
    change: Change


@dataclass(frozen=True)
class QuarterFigures:
    """One quarter over the quarters: from the rows, or the totals.
    ``own_window`` says whether the window of the quarter's filings was
    read; without it, the quarter holds only late filings found in later
    windows (a few percent of its holders) until "Fetch 8 quarters"."""

    figures: Figures
    source: str                     # ROWS or TOTALS
    own_window: bool = True


@dataclass(frozen=True)
class CompanyHolders:
    """What the Holders page (HDSb) and its command show for a ticker."""

    ticker: str
    cusips: tuple[str, ...]
    period: date
    previous: date
    periods: tuple[date, ...]                   # quarters with holders kept, newest first
    holders: tuple[Holder, ...] = field(repr=False)   # by value, then shares
    figures: Figures = field(repr=False)
    price: Price | None = None
    completeness: Completeness = Completeness(0, 0)
    quarters: tuple[QuarterFigures, ...] = field(default=(), repr=False)   # newest first
    split_factor: float = 1.0       # last quarter's shares were multiplied by it
    note: str = ""
    # Split-sized gaps between the quarters with no stored split (HDSb).
    unstored_splits: tuple[SplitGap, ...] = field(default=(), repr=False)
    compared: bool = True           # whether the quarter before's holders are stored

    def count(self, kind: str) -> int:
        return sum(1 for h in self.holders if h.change.kind == kind)


class HoldersService:
    def __init__(self, store: HoldersStore, market: MarketStore,
                 fundamentals: FundamentalsService, workstation: WorkstationService,
                 identity: str, client_factory: Callable[[str], SecClient] = SecClient,
                 now: Callable[[], datetime] = datetime.now) -> None:
        self._store = store
        self._market = market
        self._fundamentals = fundamentals
        self._workstation = workstation
        self._identity = identity.strip()
        self._client_factory = client_factory
        self._client: SecClient | None = None
        self._now = now

    @property
    def has_identity(self) -> bool:
        return bool(self._identity)

    # --------------------------------------------------------------- fetch
    def plan(self, eight: bool = False) -> list[Step]:
        """"Fetch holders", or with ``eight`` "Fetch 8 quarters", as steps
        (module docstring). Raises ``ValueError`` without an identity."""
        if not self.has_identity:
            raise ValueError(NO_IDENTITY)
        return [Step("the SEC's list of 13F windows", 0.0, lambda: self._listing_step(eight))]

    def _listing_step(self, eight: bool) -> StepResult:
        windows = listing(self._sec().get(LISTING_URL).decode("utf-8", "replace"))
        if not windows:
            raise ThirteenFError("the SEC's listing page links to no 13F windows")
        stored = self._store.windows()
        periods = quarters_back(windows[0].period, TOTALS_QUARTERS if eight else HOLDINGS_QUARTERS)
        first: dict[date, Window] = {}
        for w in windows:                               # newest first: one window a period
            first.setdefault(w.period, w)
        wanted = [first[p] for p in periods if p in first
                  and (first[p].name not in stored or self._reread(first[p], stored))]
        more = tuple(Step(f"{w.label}" + (f" ({w.size_mib:.0f} MiB)" if w.size_mib else ""),
                          0.0, lambda w=w: self._window_step(w)) for w in wanted)
        return StepResult(f"{len(wanted)} 13F window{'' if len(wanted) == 1 else 's'} to read "
                          f"({len(windows)} listed, {len(stored)} read)", more)

    def _reread(self, window: Window, stored: dict[str, StoredWindow]) -> bool:
        """Whether a CUSIP mapped since the window was read is held in its
        quarter with no rows (the design's section 7)."""
        held = stored.get(window.name)
        if held is None:
            return False
        later = [c for c, m in self._market.cusips().items()
                 if m.ticker and m.fetched_at > held.fetched_at]
        return bool(later) and bool(self._store.unread(later, window.period.isoformat()))

    def _window_step(self, window: Window) -> StepResult:
        with tempfile.NamedTemporaryFile(prefix="quant_hub_13f_", suffix=".zip",
                                         delete=False) as handle:
            path = Path(handle.name)
            try:
                size, sha256 = self._sec().download(window.url, handle)
            except BaseException:
                handle.close()
                path.unlink(missing_ok=True)
                raise
        try:
            return StepResult(self.import_window(path, window, size, sha256).note)
        finally:
            path.unlink(missing_ok=True)

    def import_window(self, path: str | Path, window: Window, size: int = 0,
                      sha256: str = "") -> Imported:
        """One window's zip at ``path`` into the store (module docstring,
        steps 1-5). Raises ``ThirteenFError`` for a file that isn't the
        SEC's layout."""
        started = time.perf_counter()
        with open_window(path) as archive:
            read = read_filings(archive, window.name)
            stored_windows = self._store.windows()
            newest = max([date.fromisoformat(w.period) for w in stored_windows.values()]
                         + [window.period])
            rows_periods = {p.isoformat() for p in quarters_back(newest, HOLDINGS_QUARTERS)}
            totals_periods = {p.isoformat() for p in quarters_back(newest, TOTALS_QUARTERS)}
            stored = {s.filing.accession: s
                      for s in self._store.filings({f.period for f in read.filings})}
            known: dict[str, Filing] = {a: s.filing for a, s in stored.items()}
            known.update((f.accession, f) for f in read.filings)
            resolution = resolve(known.values())
            standing = resolution.standing
            counted = {a for a, s in stored.items() if s.counted}
            counted_bases = {(s.filing.cik, s.filing.period) for s in stored.values()
                             if s.counted and s.filing.is_base}
            mine = [f for f in read.filings if f.accession in standing]
            counts_now = {f.accession for f in mine
                          if f.period in totals_periods and f.accession not in counted
                          and not (f.is_base and (f.cik, f.period) in counted_bases)}
            kept_as_counted = sum(1 for f in mine if f.is_base and f.accession not in counted
                                  and f.period in totals_periods
                                  and (f.cik, f.period) in counted_bases)
            with_rows = {f.accession for f in mine if f.period in rows_periods}
            mapped = {c for c, m in self._market.cusips().items() if m.ticker}
            self._store.clear_rows(with_rows, window.name)
            lines = Counter()
            totals: dict[tuple[str, str], list] = {}
            groups = Counter((known[a].cik, known[a].period) for a in counts_now)
            merged: dict[tuple[int, str], dict[str, Holding]] = {}
            names: dict[str, tuple[str, str]] = {}
            batch: list[tuple[str, int, str, Holding]] = []
            written = 0
            for part in holdings(archive, {a: known[a].filed for a in counts_now | with_rows},
                                 lines):
                f = known[part.accession]
                if part.accession in with_rows:
                    batch += [(f.period, f.cik, f.accession, h) for c, h in part.holdings.items()
                              if c in mapped]
                    if len(batch) >= ROW_BATCH:
                        written += self._store.save_rows(batch)
                        batch = []
                if part.accession not in counts_now:
                    continue
                for cusip, issuer in part.names.items():
                    names.setdefault(cusip, issuer)
                key = (f.cik, f.period)
                if groups[key] > 1:            # a report and its additions, merged first
                    into = merged.setdefault(key, {})
                    for c, h in part.holdings.items():
                        into[c] = into[c] + h if c in into else h
                else:
                    _count(totals, f.period, part.holdings.values())
            for (_cik, period), held in merged.items():
                _count(totals, period, held.values())
            written += self._store.save_rows(batch)
            flags = [StoredFiling(f, f.accession in standing,
                                  f.accession in counted or f.accession in counts_now)
                     for f in read.filings]
            mine_names = {f.accession for f in read.filings}
            changed = [StoredFiling(s.filing, s.filing.accession in standing, s.counted)
                       for a, s in stored.items()
                       if a not in mine_names and s.standing != (a in standing)]
            dropped = [a for a, s in stored.items() if s.standing and a not in standing]
            self._store.finish(
                StoredWindow(window.name, window.url, window.period.isoformat(), size, sha256,
                             len(read.filings), lines["lines"], self._now()),
                flags + changed,
                [Total(c, p, *names.get(c, ("", "")), *v) for (c, p), v in totals.items()],
                dropped, sorted(rows_periods), sorted(totals_periods))
        if resolution.untyped:
            _logger.warning("13F %s: %d amendments without a type skipped (%s…)", window.name,
                            len(resolution.untyped), ", ".join(resolution.untyped[:3]))
        result = Imported(window.name, window.period, len(read.filings), len(mine), written,
                          len(totals), lines["lines"], lines["principal"],
                          len(resolution.untyped), read.unreadable + lines["unreadable"],
                          len(dropped), kept_as_counted, time.perf_counter() - started)
        _logger.info("13F %s", result.note)
        return result

    # ---------------------------------------------------------------- read
    def periods(self) -> list[date]:
        """The quarters with holders kept, newest first; none before a
        window is read."""
        windows = self._store.windows()
        if not windows:
            return []
        return quarters_back(max(date.fromisoformat(w.period) for w in windows.values()),
                             HOLDINGS_QUARTERS)

    def view(self, ticker: str, period: date | None = None) -> CompanyHolders:
        """A ticker's holders for ``period`` (the newest kept when None),
        from the store only (module docstring). Raises ``NotStoredError``
        with no window read or a ticker outside the CUSIP map, and
        ``ValueError`` for a quarter whose holders aren't kept."""
        ticker = ticker.strip().upper()
        if not ticker:
            raise ValueError("enter a ticker")
        kept = self.periods()
        if not kept:
            raise NotStoredError(*NO_DATA)
        cusips = tuple(sorted(c for c, m in self._market.cusips().items() if m.ticker == ticker))
        if not cusips:
            raise NotStoredError(f"{ticker} isn't in the CUSIP map", NOT_MAPPED_FIX)
        period = period or kept[0]
        if period not in kept:
            raise ValueError(f"holders are kept for {' and '.join(p.isoformat() for p in kept)}, "
                             f"not {period.isoformat()}: press Fetch holders for newer quarters")
        previous = previous_quarter(period)
        now_key, before_key = period.isoformat(), previous.isoformat()
        filers = _by_filer(self._store.rows(cusips, [now_key, before_key]))
        why_not = self._not_compared(cusips, previous, kept)
        this, last = filers.get(now_key, {}), {} if why_not else filers.get(before_key, {})
        reports, notices = self._statuses(now_key)
        splits = self._market.splits(SOURCE).get(ticker, ())
        factor = 1.0 if why_not else share_factor(splits, previous, period)
        cover = self._fundamentals.cover_shares(ticker)
        outstanding, no_count = outstanding_for(cover, period, splits)
        price = quarter_price(self._close(ticker, period, splits),
                              median_price((h.shares, h.value) for h, _f in this.values()))
        holders = []
        for cik in set(this) | set(last):
            held, filing = this.get(cik, (None, None))
            before, before_filing = last.get(cik, (None, None))
            shares = held.shares if held else 0.0
            earlier = before.shares * factor if before else 0.0
            if not (shares > 0 or earlier > 0):
                continue
            shown = filing or before_filing
            holders.append(Holder(
                cik, shown.manager, shown.accession, shares,
                held.shares_sole if held else 0.0, held.puts if held else 0.0,
                held.calls if held else 0.0, held.value if held else 0.0,
                shares * price.value if price is not None and held else None,
                shares / outstanding.shares if outstanding is not None and held else None,
                Change(NOT_COMPARED, 0.0, None, None) if why_not else
                change(shares, earlier, filing_status(cik, now_key, reports, notices))))
        holders.sort(key=lambda h: (-(h.value or 0.0), -h.shares, -h.change.before, h.cik))
        notes = []
        if self._store.unread(cusips, now_key):
            notes.append(MAPPED_LATER.format(ticker=ticker))
        elif why_not:
            notes.append(why_not)
        gaps = () if why_not else self._unstored_splits(ticker, previous, period, splits)
        notes += [SPLIT_NOT_STORED.format(ratio=g.ratio, day=g.day.date().isoformat())
                  for g in gaps]
        if price is None:
            notes.append("no close stored near the quarter's end and too few filers for a median "
                         "price, so values are left out: the filed values stand")
        if outstanding is None:
            notes.append(no_count + (": Fetch from SEC on Financials" if no_count == NOT_STORED
                                     else ", so the institutional share is left out"))
        return CompanyHolders(
            ticker, cusips, period, previous, tuple(kept), tuple(holders),
            figures(period, (h for h, _f in this.values()), outstanding, no_count), price,
            completeness((cik for cik, (h, _f) in last.items() if h.shares > 0), now_key, reports,
                         notices),
            self._quarters(cusips, filers, kept[0], cover, splits), factor, "; ".join(notes), gaps,
            not why_not)

    def _not_compared(self, cusips: tuple[str, ...], previous: date, kept: list[date]) -> str:
        """Why the holders can't be compared with ``previous``'s, or "" when
        they can: its rows are kept, its own window was read, and every
        CUSIP held in it has rows."""
        key = previous.isoformat()
        if previous not in kept:
            return PREVIOUS_NOT_KEPT.format(previous=key)
        if (key not in {w.period for w in self._store.windows().values()}
                or self._store.unread(cusips, key)):
            return PREVIOUS_NOT_READ.format(previous=key)
        return ""

    def _quarters(self, cusips: tuple[str, ...], filers: dict, newest: date,
                  cover: tuple[Fact, ...], splits) -> tuple[QuarterFigures, ...]:
        """Over the quarters: the kept two from the rows, older from the totals."""
        by_period: dict[str, list[Total]] = {}
        for t in self._store.totals(cusips):
            by_period.setdefault(t.period, []).append(t)
        read = {w.period for w in self._store.windows().values()}
        out = []
        for p in quarters_back(newest, TOTALS_QUARTERS):
            key = p.isoformat()
            outstanding, no_count = outstanding_for(cover, p, splits)
            if filers.get(key):
                out.append(QuarterFigures(figures(p, (h for h, _f in filers[key].values()),
                                                  outstanding, no_count), ROWS, key in read))
            elif key in by_period:
                ts = by_period[key]
                out.append(QuarterFigures(Figures(
                    p, sum(t.holders for t in ts), sum(t.shares for t in ts),
                    sum(t.shares_sole for t in ts), sum(t.puts for t in ts),
                    sum(t.calls for t in ts), outstanding, no_count), TOTALS, key in read))
        return tuple(out)

    def _statuses(self, period: str) -> tuple[set[tuple[int, str]], set[tuple[int, str]]]:
        """Who filed a report for ``period``, and who a notice."""
        reports, notices = set(), set()
        for s in self._store.filings([period]):
            if s.filing.has_lines:
                reports.add((s.filing.cik, period))
            elif s.filing.is_notice:
                notices.add((s.filing.cik, period))
        return reports, notices

    def _close(self, ticker: str, period: date, splits) -> tuple[date, float] | None:
        """Rule 4's close: S3's session on or before the quarter's end, else
        the ticker's stored traded daily bars, within the reach. A 13F's
        shares are on the quarter's scale, as S3's sessions are. Daily bars
        are on their fetch's (D38), so with a split since the quarter ended
        they aren't used, and the median filer's price stands in."""
        earliest = period - timedelta(days=CLOSE_REACH_DAYS)
        sessions = {d: c for d, _o, c in self._market.ticker_days(SOURCE, ticker, earliest,
                                                                     period)}
        found = close_on(sessions, period)
        if found is not None:
            return found
        if any(s.executed > period for s in splits):
            return None
        for frame in self._traded_bars(ticker):
            found = close_on({ts.date(): float(c) for ts, c in frame["close"].items()}, period,
                             CLOSE_REACH_DAYS)
            if found is not None:
                return found
        return None

    def _traded_bars(self, ticker: str) -> list[pd.DataFrame]:
        """The ticker's stored traded daily bars, each source's series, the
        latest-reaching first."""
        found = sorted((s for s in self._workstation.stored_series("1 day")
                        if s.symbol.upper() == ticker and s.basis is PriceBasis.TRADED),
                       key=lambda s: s.last, reverse=True)
        return [self._workstation.history(s, "ALL").frame for s in found]

    def _unstored_splits(self, ticker: str, previous: date, period: date,
                         splits) -> tuple[SplitGap, ...]:
        """Split-sized gaps between the quarter ends with no stored split
        there (module docstring); none when a split is stored."""
        if any(previous < s.executed <= period for s in splits):
            return ()
        rows = self._market.ticker_days(SOURCE, ticker, previous, period)
        frames = [pd.DataFrame({"open": [o for _d, o, _c in run], "close": [c for _d, _o, c in run]},
                               index=pd.DatetimeIndex([pd.Timestamp(d) for d, _o, _c in run]))
                  for run in _unbroken(rows, set(self._market.sessions(SOURCE)))]
        start, end = pd.Timestamp(previous), pd.Timestamp(period) + pd.Timedelta(days=1)
        frames += [f[(f.index >= start) & (f.index < end)] for f in self._traded_bars(ticker)]
        found: dict[date, SplitGap] = {}
        for frame in frames:
            for gap in split_gaps(frame) if len(frame) > 1 else ():
                found.setdefault(gap.day.date(), gap)
        return tuple(found[d] for d in sorted(found))

    def _sec(self) -> SecClient:
        if self._client is None:
            self._client = self._client_factory(self._identity)
        return self._client


def _unbroken(rows, stored: set[date]) -> list[list[tuple[date, float, float]]]:
    """``rows`` (a ticker's stored sessions, oldest first) cut wherever a
    session between two of them isn't stored. World's Fetch stores lone
    sessions (D179), and a price that halved over the weeks between two of
    them isn't a split. A day the ticker didn't trade doesn't cut."""
    runs: list[list[tuple[date, float, float]]] = []
    for row in rows:
        day = timedelta(days=1)
        between = trading_days(runs[-1][-1][0] + day, row[0] - day) if runs else ()
        if not runs or any(d not in stored for d in between):
            runs.append([])
        runs[-1].append(row)
    return runs


def _count(totals: dict[tuple[str, str], list], period: str, held) -> None:
    """Add one filer's holdings to the totals: holders, shares, sole
    shares, puts and calls."""
    for h in held:
        t = totals.setdefault((h.cusip, period), [0, 0.0, 0.0, 0.0, 0.0])
        t[0] += 1 if h.shares > 0 else 0
        t[1] += h.shares
        t[2] += h.shares_sole
        t[3] += h.puts
        t[4] += h.calls


def _by_filer(rows) -> dict[str, dict[int, tuple[Holding, Filing]]]:
    """Each period's filers, their rows summed across CUSIPs and filings
    (a report and its additions), with the filing a row opens: the base,
    else the latest addition."""
    out: dict[str, dict[int, tuple[Holding, Filing]]] = {}
    for r in rows:
        flat = Holding("", *(getattr(r.holding, f) for f in (
            "shares", "shares_sole", "puts", "puts_sole", "calls", "calls_sole", "value")))
        held = out.setdefault(r.period, {})
        if r.cik in held:
            total, shown = held[r.cik]
            better = (r.filing.is_base, r.filing.order) > (shown.is_base, shown.order)
            held[r.cik] = (total + flat, r.filing if better else shown)
        else:
            held[r.cik] = (flat, r.filing)
    return out


def fatal(exc: Exception) -> bool:
    """A chain stops on an SEC error (the network, the identity) or a bad
    plan; a window that can't be read is noted and the chain goes on."""
    return isinstance(exc, (SecError, ValueError)) and not isinstance(exc, ThirteenFError)
