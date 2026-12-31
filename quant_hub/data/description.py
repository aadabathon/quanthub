r"""A company's description (DES): one page that gathers the rest.

**Status: approved 2026-12-02, every review point as proposed, and built
(D141).** What building added is in "As built", at the end. DES is the
last milestone
of tranche A in ``docs/godel-priority-3-plan.md`` (D137). Godel's DES
shows a company's market info, company stats, valuation ratios,
dividends and risk, with a price chart and keys to the pages beside it.
This is that, on what tranche A stored:

- the SEC's profile and filing index (S1, D139);
- the statements and cover page (FA1, D135);
- Massive's dividends and short interest (S2, D140);
- the stored daily bars.

Little here is new arithmetic. Most figures are another page's, read
the same way, so DES and that page always agree. The new parts are β
on one fixed setting (Review A), the payout ratio (B), the public float
(C), and short interest as a share of shares outstanding (D). This
module holds the pure parts. The service gathers the inputs, and the
page lays them out.

1. The sections
---------------
**Company** (the SEC profile, S1): the name, CIK, SIC code and
description, tickers and exchanges, fiscal-year end, state of
incorporation, business address, phone, website and former names.

**Price** (the stored closes as quoted, the traded basis, D38, through
``WorkstationService.quoted_closes``):
- the last close and its date, the 52-week high and low, and the
  1-year change;
- a one-year chart of the closes (Review F).

**Size** (the cover page, FA1's stored facts):
- the shares outstanding, with the date the filing gives;
- the public float as filed, with its date, and the shares it implies
  (Review C).

**Valuation:** EM's "Last 4Q" column, unchanged (D138, section 5):
- market cap, the latest stored close × the latest cover-page shares;
- enterprise value, market cap + current and long-term debt − cash −
  short-term investments;
- trailing P/E, P/S, P/B, EV/EBITDA and EV/Sales (Godel's EV/R), each
  over market cap or EV.

The same function computes them, so DES and EM can't disagree. Each
keeps its note (which shares, which quarters, n/m and why).

**Dividends** (DVD's ``summarize``, D140, on the same records and
closes):
- the 12-month yield (Godel's trailing yield);
- the indicated yield (Godel's forward yield: the latest recurring
  dividend × its payments a year, over the close);
- the frequency;
- the latest dividend's ex and pay dates, or the next one's when it has
  been declared;
- the payout ratio (Review B).

**Risk:**
- β against SPY, raw and Blume-adjusted (Review A);
- the latest short-interest report: shares short, days to cover
  (Godel's short ratio), the settlement date, and the shares short as a
  share of shares outstanding (Review D).

**Open:** buttons that open FA, EM, DVD, SI, CF, Prices and Regression
on the same ticker (Review G), and the latest 10-K on EDGAR.

**Not shown** (Review H): named once, in one note, not as empty rows.

2. β (Review A)
---------------
One fixed setting, so the number means the same thing for every stock:

- **The sample:** two years of weekly simple returns on adjusted closes,
  the stock against SPY. The Regression service fits it (R2, D124): a
  window of "2Y", weekly, no leads or lags, since both close at 16:00
  New York.
- **Shown:** :math:`\hat\beta` with its Newey–West standard error, the
  Blume-adjusted :math:`0.67\hat\beta + 0.33` beside it (R1's
  ``blume``), :math:`R^2`, the number of weeks, and the dates.

**Why weekly over two years:**
- **A common convention.** Two years of weekly returns, Blume-adjusted,
  is Bloomberg's default, for one, so the number can be compared.
- **Asynchrony.** Daily returns understate a thinly traded stock's β
  (Scholes and Williams, 1977; Dimson, 1979). Weekly sampling shrinks
  that bias without the Dimson sum's extra terms.
- **The data.** Two years is Massive's free plan's depth, so any synced
  stock reaches it. That's about 104 weeks, above the service's floor of
  60.

**With less stored** (fewer than 60 weeks), β is missing, and the
reason says to sync more history. A daily figure doesn't stand in,
since that would change the number's meaning from stock to stock. The
Regression page shows the rest (β by sampling, rolling β, diagnostics),
one click away.

**SPY** is read from any source, the one reaching latest. Without SPY
stored, β is missing, and the reason says to sync it.

**The alternative:** one year of daily returns. That's more
observations, but the asynchrony bias comes back, and the convention is
lost.

3. The payout ratio (Review B)
------------------------------
.. math:: \text{payout} = \frac{\text{dividends paid}_\text{TTM}}
                                {\text{net income}_\text{TTM}},

both the trailing twelve months of FA1's cells
(``trailing_twelve_months``). Dividends paid is the cash-flow line, as
filed (positive).

- **"n/m"** on a loss or zero net income (EM's Review C).
- **Missing** when either side is, with the reason.
- **No dividends paid** in the twelve months gives 0%, and it says so.

**The alternative:** the indicated dividend over trailing diluted EPS.
The four quarterly EPS are often missing, since FA1 never derives a
per-share quarter (D135). Their sum also mixes four share counts.

4. The public float (Review C)
------------------------------
``dei:EntityPublicFloat`` is on every 10-K's cover:

    The aggregate market value of the voting and non-voting common
    equity held by non-affiliates ... as of the last business day of the
    registrant's most recently completed second fiscal quarter.

It's in dollars, dated that day. So DES shows:
- **the float as filed:** dollars, with its date;
- **the shares it implies,** marked "≈": the float over the stored close
  on or before that date (``_close``'s slack, as EM's). With no close
  stored that far back, only the dollars are shown.

**Not derived: the share held by affiliates**, one minus the float's
shares over the shares outstanding. Filers round the float. Microsoft's
latest is $3.6 trillion, to two figures, so it's ±1.4%. In a large
company, insiders often hold that much or less. The rounding would be
as large as the figure it measured.

**New data:** ``("dei", "EntityPublicFloat")`` joins the SEC facts kept
(``sec_edgar.WANTED``). Companies stored before this gain it at their
next "Fetch from SEC". Until then, the Size card says so.

5. Short interest as a share (Review D)
---------------------------------------
.. math:: \text{short \%} = \frac{\text{shares short (latest report)}}
                                 {\text{shares outstanding (latest cover page)}}

The two dates differ by up to a quarter, and the tooltip names both. A count
over ``COVER_AGE`` older than the report isn't used (D207): a company with
two classes of shares files a count for each, which the SEC's facts leave out,
so its newest here can be from before it did. BRK.B's was from 2011. Nor is a
20-F's count: it's of ordinary shares, and what trades here is often an ADR
that holds several (one of TSM's holds five).
**Not a share of the float:** the float is annual and in dollars
(section 4), so it would be a year stale and an estimate.

6. Fetching (Review E)
----------------------
- **"Show"** reads the store, with no network. Each section shows what's
  stored.
- **"Fetch all"** refreshes, in order:
  - the SEC's facts, then its filing index (the SEC identity);
  - Massive's dividends, then its short interest (the Massive key).

  Massive's free plan spaces calls 12.5 s apart, so a fetch takes about
  half a minute. The status line says so while it runs.
- **Each part fails on its own.** A missing identity or key, a failed
  fetch, or nothing stored leaves that section showing its reason. The
  rest still shows. A failed refresh serves the stored copy and says so,
  as each source's own page does.

**The alternative:** one fetch button per source, as their pages have.
DES gathers, so one button refreshes everything it gathers.

7. The price chart (Review F)
-----------------------------
Godel's DES has a price chart, which the plan didn't list. Here it's one
year of closes as quoted, with no controls. The Prices shortcut opens
the full table.

**The alternative:** no chart, only the shortcut.

8. The shortcuts (Review G)
---------------------------
Each button raises a page through the shell's ``navigate`` and gives it
the ticker:
- **FA, EM, CF, DVD and SI** set their ticker field and show from the
  store. Each gains a public ``show_ticker``.
- **Prices** selects the ticker's series. ``select_series`` waits for the
  list, as ``Regression.select_pair`` does.
- **Regression** fits the ticker on SPY (``select_pair``).
- **The latest 10-K** opens on EDGAR, from the stored filing index. Its
  Item 1 is the business overview, which Godel's DES shows as text.

9. What isn't shown (Review H)
------------------------------
One note names what Godel's DES has and no free source gives:
- **the employee count.** Microsoft's filings don't tag
  ``dei:EntityNumberOfEmployees``, checked 2026-12-02;
- **insider and institutional ownership;**
- **forward P/E,** which needs estimates (D137);
- **the business overview as text:** it's in the 10-K, linked;
- **the 5-year average yield:** it needs five years of dividends. Massive
  serves them (MSFT's from 2004, D162), but it isn't computed yet.

10. Where the code goes
-----------------------
- **``data/description.py``** (this module, pure):
  - ``price_summary(closes)``: the last close, the 52-week range, the
    1-year change;
  - ``public_float(facts, closes)``: section 4;
  - ``payout_ratio(quarterly)``: section 3, a ``Cell``;
  - ``short_share(report, cover)``: section 5;
  - ``dividend_dates(records, as_of)``: the latest or next ex and pay
    dates.
- **``services/description.py``:**
  - ``DescriptionService(fundamentals, corporate, workstation,
    regression)``;
  - ``.load(identifier, refresh)`` returns one ``Description``. Each part
    is its value or its reason (section 6).
- **``services/fundamentals.py``:** ``CompanyStatements.cover_float``, the
  stored public-float facts, beside ``cover_shares``.
- **``providers/sec_edgar.py``:** ``COVER_FLOAT`` joins ``WANTED``.
- **``gui/pages/description.py``:** the page (Ctrl+K: DES).
  - **The main column:** Price, Valuation, Dividends and Risk.
  - **The side column:** the ticker, Company, Size, Open and the note
    on what isn't shown.
  - Notes on hover, as on EM.
- **FA, EM, CF, DVD, SI and Prices** gain the public selection methods
  in section 8.

11. Tests
---------
On synthetic inputs:
- the price summary, with a short history;
- the public float and its implied shares, without a close that far
  back, and without the fact;
- the payout ratio, with n/m on a loss, 0% with no dividends, and
  missing;
- short % and its two dates;
- the dividend dates, latest and declared-next.

On a temporary store (the service):
- every section from stored data with no network;
- β matching ``RegressionService.run`` on the same request;
- β missing without SPY, and with under 60 weeks;
- each part failing alone:
  - no identity;
  - no key;
  - a failed fetch served from the store;
  - nothing stored.
- valuation equal to EM's "Last 4Q" column.

In ``tests/test_gui_smoke.py``:
- the page's sections from a stored company;
- a section's reason when its part is missing;
- each shortcut raising its page with the ticker.

Review points
-------------
- **A. β:** two years of weekly returns against SPY, raw with its
  Newey–West error, and Blume-adjusted beside it. Missing below 60
  weeks, not replaced by a daily figure.
- **B. The payout ratio:** dividends paid over net income, both trailing
  twelve months; n/m on a loss.
- **C. The public float:** as filed, in dollars with its date, plus the
  shares it implies, marked ≈. No affiliate share, since the rounding is
  as large as the figure. ``dei:EntityPublicFloat`` joins the facts kept.
- **D. Short interest** as a share of shares outstanding, not of the
  float.
- **E. One "Fetch all"** for the SEC and Massive. Each part fails on its
  own.
- **F. A one-year price chart,** which the plan didn't list.
- **G. The shortcuts** open each page on the ticker. Six pages gain a
  public selection method.
- **H. One note** names what no free source gives.

As built (2026-12-02, D141)
---------------------------
- **The 1-year change** is over the close on or before the same date a
  year back, within EM's seven days' slack. The 52-week range is of the
  closes, not the intraday highs and lows.
- **A CIK finds its ticker** from the SEC's data, so Massive's parts and
  β still load.
- **Without a Massive key,** "Fetch all" still shows the stored dividends
  and short interest. The note says the Massive fetch was skipped.
- **The layout:**
  - **Profile and Size sit under the three figure cards.** The company
    field, Open and Not shown are at the side, so at 1920 px the columns
    end near each other.
  - **A figures card is at least 300 px wide,** so no value is clipped.
    At 1280 px the cards flow around the side column, as on every page
    with one.
- **Tests:** 15 in ``tests/test_description.py`` and 5 in
  ``tests/test_gui_smoke.py``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd

from quant_hub.data.dividends import DividendRecord, Figure
from quant_hub.data.earnings_matrix import CLOSE_SLACK_DAYS, NM
from quant_hub.data.fundamentals import Fact
from quant_hub.data.short_interest import ShortInterest
from quant_hub.data.statements import Cell, Statements, Status, trailing_twelve_months

YEAR = pd.DateOffset(years=1)
COVER_AGE = timedelta(days=200)         # two quarters' filings and some slack (section 5)


def _close_on(closes: pd.Series | None, on: date) -> tuple[date, float] | None:
    """The close on or before ``on``, at most ``CLOSE_SLACK_DAYS`` before it."""
    if closes is None or closes.empty:
        return None
    usable = closes[closes.index <= pd.Timestamp(on)].dropna()
    if usable.empty:
        return None
    day = usable.index[-1].date()
    if (on - day).days > CLOSE_SLACK_DAYS:
        return None
    return day, float(usable.iloc[-1])


# ------------------------------------------------------------------ price
@dataclass(frozen=True)
class PriceSummary:
    """The Price card (section 1): the last close, the 52-week range of the
    closes, the 1-year change, and the year's closes for the chart."""

    last: date
    close: float
    high: float
    low: float
    change: Figure
    year: pd.Series = field(repr=False)


def price_summary(closes: pd.Series | None) -> PriceSummary | None:
    """The Price card from the closes as quoted, by date; None without any."""
    if closes is None:
        return None
    closes = closes.dropna().sort_index()
    if closes.empty:
        return None
    end = closes.index[-1]
    start = end - YEAR
    year = closes[closes.index > start]
    base = _close_on(closes, start.date())
    if base is None:
        change = Figure(None, f"the stored closes start {closes.index[0].date()}, less than a "
                              "year back")
    else:
        change = Figure(float(closes.iloc[-1]) / base[1] - 1.0,
                        f"from {base[1]:,.2f} on {base[0]}")
    return PriceSummary(end.date(), float(closes.iloc[-1]), float(year.max()), float(year.min()),
                        change, year)


# ----------------------------------------------------------- public float
@dataclass(frozen=True)
class PublicFloat:
    """The cover page's public float (section 4): dollars as filed, with
    its date, and the shares it implies at that day's close."""

    value: float
    as_of: date
    form: str
    filed: str
    shares: Figure


def public_float(facts: Sequence[Fact], closes: pd.Series | None) -> PublicFloat | None:
    """The latest ``dei:EntityPublicFloat`` (the latest date, then the
    latest filed), and its implied shares, marked ≈ (section 4)."""
    usd = [f for f in facts if f.unit == "USD" and f.start is None]
    if not usd:
        return None
    latest = max(usd, key=lambda f: (f.end, f.filed))
    as_of = date.fromisoformat(latest.end)
    close = _close_on(closes, as_of)
    if close is None:
        shares = Figure(None, f"no stored close on or just before {as_of}")
    else:
        shares = Figure(latest.value / close[1],
                        f"≈ the float over the close {close[1]:,.2f} on {close[0]}; the "
                        "filer may round the float")
    return PublicFloat(latest.value, as_of, latest.form, latest.filed, shares)


# ------------------------------------------------------------ payout ratio
def payout_ratio(quarterly: Statements) -> Cell:
    """Dividends paid over net income, both the trailing twelve months
    (section 3): n/m on a loss, 0% with none paid, else missing and why."""
    paid = trailing_twelve_months(quarterly, "dividends_paid")
    income = trailing_twelve_months(quarterly, "net_income")
    if paid.value is None:
        return Cell(Status.MISSING, None, (), f"no dividends paid: {paid.note}")
    if income.value is None:
        return Cell(Status.MISSING, None, (), f"no net income: {income.note}")
    if not income.value > 0:
        return Cell(Status.MISSING, None, (), f"{NM}: net income over the trailing twelve "
                                              "months is zero or negative")
    span = paid.note.removeprefix("computed: ")
    if paid.value == 0:
        return Cell(Status.COMPUTED, 0.0, paid.facts + income.facts,
                    f"computed: no dividends paid, {span}")
    return Cell(Status.COMPUTED, paid.value / income.value, paid.facts + income.facts,
                f"computed: dividends paid ÷ net income, {span}")


# ----------------------------------------------------- short interest share
def short_share(report: ShortInterest | None, cover: Sequence[Fact]) -> Figure:
    """The latest report's shares short over the latest cover-page shares
    outstanding, both dates named (section 5)."""
    if report is None:
        return Figure(None, "no short-interest report stored")
    if report.shares is None:
        return Figure(None, f"the report settled {report.settled} has no share count")
    counts = sorted((f.end, f.filed, f.value, f.form) for f in cover if f.unit == "shares")
    if not counts:
        return Figure(None, "no cover-page share count stored")
    end, _filed, outstanding, form = counts[-1]
    if not outstanding > 0:
        return Figure(None, f"the cover page's count on {end} isn't positive")
    if report.settled - date.fromisoformat(end) > COVER_AGE:
        return Figure(None, f"the newest cover-page share count stored is from {end}, too old to "
                            f"set against a report settled {report.settled}")
    if form.startswith("20-F"):
        return Figure(None, "its cover page counts ordinary shares, and what's sold short here "
                            "may be ADRs that hold several each")
    return Figure(report.shares / outstanding,
                  f"{report.shares:,.0f} shares short (settled {report.settled}) over "
                  f"{outstanding:,.0f} outstanding (cover page, {end})")


# ---------------------------------------------------------- dividend dates
@dataclass(frozen=True)
class DividendDates:
    """The dividend to name on the card: the next declared one, else the
    latest gone ex."""

    upcoming: bool
    record: DividendRecord


def dividend_dates(records: Sequence[DividendRecord], as_of: date) -> DividendDates | None:
    """The earliest dividend going ex after ``as_of`` (declared, not yet
    ex), else the latest gone ex on or before it; None without any."""
    ahead = [r for r in records if r.ex_date > as_of]
    if ahead:
        return DividendDates(True, min(ahead, key=lambda r: r.ex_date))
    past = [r for r in records if r.ex_date <= as_of]
    if past:
        return DividendDates(False, max(past, key=lambda r: r.ex_date))
    return None
