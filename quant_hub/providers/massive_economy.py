"""Massive's economy data: the Treasury curve, inflation, labor and funding
rates, as outside series (F1, D144).

**Approved 2026-12-02 (D145), every review point as proposed;** what
building changed is under "As built", at the end.

Why
---
The Regression page takes outside series as regressors (French's,
Shiller's, FRED's). The rates were to come from FRED, which needs a key.
D144 found that Massive's free plan carries the same Federal Reserve data
with the key Quant Hub already has. F1 stores it as outside series, so the
Regression page lists the curve, inflation and the funding rates beside
everything else. Nothing new is drawn: the Data page lists them, and the
Regression page uses them.

What Massive sends (checked 2026-12-02)
---------------------------------------
Five endpoints under ``/fed/v1/``. Each is "included in all plans", is
not marked beta, and carries all history. One request each, made with
the free key, returned everything in a single reply (``limit=50000``, no
next page). Each row is a date and one field per series, with null where
a series has no value that day.

================================  ===================  =======================================
endpoint                          rows, span           fields with values (first date)
================================  ===================  =======================================
``treasury-yields``               16,213 trading days  ``yield_1_month`` (2001-07-31),
                                  1962-01-02 to        ``_3_month`` (1981-09-01), ``_1_year``,
                                  2026-12-01           ``_5_year``, ``_10_year`` (1962),
                                                       ``_2_year`` (1976-06-01),
                                                       ``_30_year`` (1977-02-15)
``inflation-expectations``        539 months           ``market_5_year``, ``market_10_year``,
                                  1982-01 to 2026-11   ``forward_years_5_to_10`` (2003-01);
                                                       ``model_1_year``, ``_5_``, ``_10_``,
                                                       ``_30_year`` (1982-01)
``inflation``                     958 months           ``cpi`` (1947), ``cpi_core`` (1957),
                                  1947-01 to 2026-10   ``pce``, ``pce_core``, ``pce_spending``
                                                       (1959); ``cpi_year_over_year`` stops
                                                       at 2025-04
``labor-market``                  946 months           ``unemployment_rate``,
                                  1948-01 to 2026-10   ``labor_force_participation_rate``
                                                       (1948); ``job_openings`` (2000-12);
                                                       ``avg_hourly_earnings`` (2006-03)
``funding-conditions``            26,454 calendar      ``effective_fed_funds_rate`` (1954);
                                  days, 1954-07-01 to  ``fed_funds_target_lower``, ``_upper``
                                  2026-12-03           (2008-12-16); the commercial paper
                                                       90-day rates (1997);
                                                       ``overnight_bank_funding_rate`` (2016);
                                                       ``secured_overnight_financing_rate``
                                                       (2018-04-03);
                                                       ``interest_on_reserve_balances``
                                                       (2021-07-29); volumes, percentiles,
                                                       the Fed's repo amounts
================================  ===================  =======================================

Monthly rows are dated the 1st of the month, as FRED dates them. The
yields skip holidays (no row for 2026-11-26). The funding rows run every
calendar day, as FRED's DFF does.

**Matched to FRED** on their latest observations, read from FRED's own
data tables in a browser:

- ``yield_10_year`` is DGS10, on 2026-11-27, 11-30 and 12-01. DGS10's "."
  for Thanksgiving is simply absent from Massive's reply.
- ``market_10_year`` is **T10YIEM**: the *monthly average* of the daily
  breakeven, on September to November 2026.
- ``model_10_year`` is the Cleveland Fed's EXPINF10YR, to seven
  significant digits.
- ``cpi`` is **CPIAUCSL** (seasonally adjusted), not CPIAUCNS.
- ``cpi_core`` is CPILFESL, ``pce`` is PCEPI, and ``unemployment_rate``
  is UNRATE.
- ``effective_fed_funds_rate`` is DFF, every calendar day.

**Where the docs and the replies differ:**

- **Four maturities are missing:** the docs list 6-month, 3-, 7- and
  20-year yields, but the reply has none of them.
- **The breakevens and the 5y5y are monthly averages,** not daily. D144's
  plan said daily. FRED's daily T10YIE, and the DFII10 real yield it's
  derived from, aren't in Massive's reply.
- **``cpi`` is seasonally adjusted,** although the docs say "not
  seasonally adjusted".
- **``cpi_year_over_year`` stops at 2025-04,** although CPI runs on.

So the catalog trusts the replies, not the docs. Each entry names the
FRED series it matches; the build checks every entry on FRED's table
pages, not just the eight above. No values from Massive appear here or in
the tests: the comparison was read in a browser, and the fixtures are
synthetic.

When each value is taken
------------------------
``data/aligned.py`` leaves FRED's close "unknown until F1". A regressor's
close sets the regression's automatic lead or lag.

- **Treasury yields** come from Treasury's par curve. Its inputs are
  "indicative, bid-side market price quotations … obtained by the Federal
  Reserve Bank of New York at or near 3:30 PM each trading day"
  (Treasury's methodology, revised 2025-02-18).
  - So the close is **15:30 New York**, half an hour before a stock's.
  - That's under the one-hour gap at which the regression shifts, so a
    stock and a yield on the same date are treated as synchronous. The
    data line says the yield closes at 15:30.
- **The funding rates** (EFFR, SOFR, OBFR) are medians of the day's
  trades, weighted by volume. They have no close: they're averages over
  the session.
- **The target range and IORB** are set by the Fed, not traded. They have
  no close either, and they move only on decision days.
- **Monthly series need no close:** they align by month.
  - **Averages:** CPI and PCE prices are collected through the month, and
    the market breakevens are averages of daily values. So Working's
    caveat (changes of averages, ``data/aligned.py``) applies, as it does
    to Shiller's.
  - **Not averages:** the Cleveland Fed's model and the labor series are
    one reading a month.

**Review A, the timing.** Each catalog entry carries its own ``Timing``
(a close or None, and whether it's an average).
``ExternalDataService.timing(source, series)`` serves it. The regression
service uses that instead of ``close_for(source)``, falling back to the
source's row for French's and Shiller's.
- It also gives FRED's DGS3MO its 15:30 close, from the same curve.
- The VIX and DTB3 stay unknown, since they aren't checked.
- **The alternative:** one source per endpoint in ``aligned.py``'s
  table. It can't mark the breakevens (averages) apart from the model
  (not), since they share one endpoint.

The series
----------
**Review B, which ones.** 32 series, under source ``massive-economy``.
The picker labels it "Economy".

- **The curve, daily, percent:** 1 and 3 months; 1, 2, 5, 10 and 30 years.
  - DGS1MO, DGS3MO, DGS1, DGS2, DGS5, DGS10, DGS30.
- **Inflation expectations, monthly, percent:**
  - the 5- and 10-year breakevens (T5YIEM, T10YIEM) and the 5y5y forward
    (T5YIFRM), all averages;
  - the Cleveland Fed's 1-, 5-, 10- and 30-year expectations (EXPINF1YR,
    EXPINF5YR, EXPINF10YR, EXPINF30YR).
- **Inflation, monthly, index levels:** CPI and core CPI (CPIAUCSL,
  CPILFESL); PCE prices and core (PCEPI, PCEPILFE); PCE spending (PCE).
- **Labor, monthly:**
  - unemployment and participation, in percent (UNRATE, CIVPART);
  - average hourly earnings, a level (CES0500000003);
  - job openings, a level (JTSJOL).
- **Funding, daily, percent:**
  - effective fed funds (DFF);
  - the target range's lower and upper bounds (DFEDTARL, DFEDTARU);
  - IORB;
  - SOFR;
  - the 90-day AA commercial paper rates, financial and nonfinancial
    (DCPF3M, DCPN3M).
- **Derived, monthly, percent:** the 5- and 10-year real yields
  (Review D).

**Left out:**
- ``cpi_year_over_year``: stale, and CPI's own change gives it;
- the volumes and the percentiles: not prices or rates;
- the Fed's repo and reverse-repo amounts: they sit at zero for long
  stretches, so their changes mean nothing to a regression;
- OBFR and TGCR: they shadow DFF and SOFR.

Units follow ``data/series.py``:
- yields and rates are ``percent``, a change in points (``Kind.RATE``);
- price indices, hourly earnings, job openings and PCE spending are
  ``index``, a level (``Kind.LEVEL``).

**Review C, the ids.** Massive's field names are the series ids
(``yield_10_year``), under source ``massive-economy``.
- **Why Massive's names:** they read plainly in the picker
  ("Economy · yield_10_year"), and the source keeps Massive's data apart.
  Its terms ask for stored copies to go within 30 days if the licence
  ends.
- **The FRED id** is in each series' note ("FRED DGS10") and its title.
- **The alternative:** FRED's ids (``dgs10``). They're familiar, but they
  would read as FRED's own data.

**Citations.** Each series cites its publisher, "via Massive":
- the curve: the U.S. Treasury (H.15);
- the breakevens and 5y5y: the Federal Reserve Bank of St. Louis (FRED
  marks T10YIE "Copyrighted: Citation Required");
- the model: the Federal Reserve Bank of Cleveland;
- CPI and labor: the BLS;
- PCE: the BEA;
- DFF, the target range, IORB and commercial paper: the Board of
  Governors;
- SOFR: the Federal Reserve Bank of New York. The build reads the New
  York Fed's terms for its reference rates; if they ask more than
  attribution, SOFR is dropped.

The real yields (Review D)
--------------------------
FRED defines the daily breakeven as "derived from" DGS10 and DFII10:
:math:`\\pi_d = y_d - r_d`, so the real yield is :math:`r_d = y_d - \\pi_d`.
Massive has no daily :math:`\\pi_d`, only its monthly average
:math:`\\bar\\pi_m`. Averaging is linear, so over the month's trading days
:math:`D_m`:

.. math::  \\bar r_m = \\frac{1}{|D_m|}\\sum_{d \\in D_m} y_d - \\bar\\pi_m.

This holds exactly when both averages run over the same days. It's off by
at most :math:`\\bar\\pi_m`'s rounding (0.005 points) otherwise.
- **The days can differ:** the breakeven needs both DGS10 and DFII10, so
  a day with a nominal yield and no real one drops out of
  :math:`\\bar\\pi_m`, not out of the nominal average.
- **The build checks it:** the derived 10-year series against FRED's
  monthly DFII10, on a dozen months, with FRED's own monthly aggregation
  confirmed from T10YIEM's notes.
- **What's stored:** ``real_5_year`` and ``real_10_year``, monthly,
  averages, from 2003-01. Months the breakeven lacks are left out. The
  note says how they're derived.

**Review D.**
- **Proposed:** the monthly real yields, as above.
- **FRED's catalog** also gains T10YIE, T5YIE, DFII10, DFII5 and DTWEXBGS
  (the broad dollar). They're five entries, fetched only once a FRED key
  is set; then the daily breakevens and real yields arrive with it.
- **The alternative:** neither. The real yields wait for the key.

Monthly releases (Review E)
---------------------------
A monthly value is dated by the month it measures, not when it's
published. CPI comes out about two weeks after its month, PCE about four,
unemployment on the next month's first Friday, and job openings about five
weeks later.
- **What that means:** a regression of a month's returns on the same
  month's CPI change explains, but nothing in it could have been traded.
- **Proposed:** dated as published (FRED's convention). Each series' note
  gives its usual lag, and the regression's data line repeats it for a
  monthly macro regressor.
- **The alternative:** date each value by its release. That needs a
  release calendar Massive doesn't give, so this is the honest default.

Fetching (Review F)
-------------------
- **The client:** ``MassiveClient.economy(endpoint)`` fetches one
  endpoint through the shared client (D140), so its spacing keeps every
  Massive call under five a minute.
- **What it returns:** the rows, and the SHA-256 of the reply's bytes,
  which the store keeps as each series' file hash.
- **Five calls, about a minute,** bring everything.
- **``ExternalDataService.refresh_economy(force=False)``:** as
  ``refresh_fred``.
  - It skips an endpoint fetched under 20 hours ago, unless forced.
  - A failure keeps the stored copy, and says so.
  - With no ``[massive] key``, it says how to set one.
- **Each fetch replaces the stored series whole,** as FRED's and French's
  do, since the Fed and the BLS revise history.

**Review F.**
- **Proposed:** on request only, from a "Fetch economy data" button on
  the Data page, and the Ctrl+K command "Fetch economy data (Massive)".
- **A correction to the plan:** D144's plan said the daily run refreshes
  them "as FRED's are". FRED's aren't: the daily run refreshes only
  French's. So the daily run gains this when a desk voice first reads a
  rate, not before (hard rule 5).
- **The alternative:** the daily run refreshes them when a day old (five
  calls, about a minute more).

API sketch
----------
- **``Entry(endpoint, field, title, unit, frequency, fred_id, publisher,
  timing, lag="")``:**
  - ``series`` is the field;
  - ``citation`` is "<publisher>, via Massive's economy data".
- **``CATALOG: dict[str, Entry]``**, by series id. ``ENDPOINTS`` is the
  five paths.
- **``parse_endpoint(endpoint, rows, sha256) -> list[FetchedSeries]``:**
  one per catalog entry of that endpoint.
  - Nulls are left out, never filled.
  - A field absent from every row gives no series, and is logged.
  - A row without an ISO date raises ``MassiveError``.
- **``real_yields(nominal_daily, breakeven_monthly) -> FetchedSeries``:**
  Review D's arithmetic, pure.
- **``Timing(close: Close | None, averaged: bool)``:** ``Close`` is
  ``data/aligned.py``'s.

Validation plan (tests)
-----------------------
1. **Parsing:** a synthetic reply in Massive's shape gives one series per
   catalog field:
   - nulls dropped;
   - an absent field skipped;
   - an unknown field ignored;
   - a bad date refused.
2. **The catalog:** every entry has a known unit, frequency and FRED id, a
   valid series id, a publisher, and a timing.
3. **The real yields:** on synthetic months the arithmetic is exact, a
   month without a breakeven is left out, and the days rule holds.
4. **Timing:** a yield's close is 15:30 New York. Against a 16:00 stock,
   that's 0.5 hours, under the regression's threshold, so there's no
   automatic shift. A funding rate has no close and is marked averaged.
5. **The service:** with a fake client:
   - fresh, stale and forced fetches;
   - a failure keeps the stored copy;
   - with no key, it says how to set one;
   - one shared client spaces the five calls.
6. **The Regression page's service:**
   - lists the series as "Economy · …";
   - reads a percent series as a rate and an index as a level;
   - refuses a monthly one at daily frequency;
   - its data line gives the 15:30 close and a monthly series' lag.
7. **The real-data check,** on a scratch store, reported in the PR:
   - a Treasury ETF's daily returns on the change in yield (IEF on the
     10-year, TLT on the 30-year), where β should come out near minus the
     fund's duration over 100 (per point of yield);
   - SPY on the 10-year, with its Newey–West error.
8. **Rendering:** the Data and Regression pages at 1920 and 1280 px, with
   synthetic series.

As built (2026-12-02)
---------------------
- **Every catalog entry was checked** against FRED's data tables, on
  their latest observations: all 32 match, the 30 fetched ones value for
  value.
- **The derived real yields** were checked against FRED's monthly FII10
  and FII5 over 14 months (2025-10 to 2026-11).
  - **10-year:** within 0.0082 points.
  - **5-year:** within 0.0050 points.
  - **The bound is 0.01, not 0.005** as Review D said: FII is rounded
    to two decimals too, so the two roundings add.
- **The New York Fed's terms** ask only for attribution, in its own form
  ("© Federal Reserve Bank of New York. Content from the New York Fed
  subject to the Terms of Use at newyorkfed.org"). So SOFR stays, cited
  that way.
- **The real-data check** ran on a scratch copy of the store, with the
  free key, through the Regression page's service: 2 years of daily
  changes, n = 494.
  - **IEF on the 10-year:** β = -0.0704 (Newey–West se 0.0008), R² 0.95.
    iShares gives IEF's effective duration as 6.93 years (as of
    2026-12-01), so -0.0693 is expected.
  - **TLT on the 30-year:** β = -0.155 (se 0.002), R² 0.95, against a
    duration of 14.88. TLT holds 20- to 30-year bonds, whose yields moved
    a little more than the 30-year's.
  - **SPY on the 10-year:** β = +0.001 (se 0.018), R² 0.00 over these
    two years.
  - **Both yields closed "within an hour"** of the funds: no shift.
  - **IEF's α was +4.9% a year:** that's the carry when the yield
    doesn't move, close to its coupon.
- **The sampling row's note was reworded:** "no shift needed: the closes
  match" became "no shift needed: each close is within an hour of the
  target's, or isn't known". It had also been shown for FRED's series,
  whose close isn't known.
- **The Data page's button** reads "Fetch economy", so four buttons fit
  at 1280 px. The Ctrl+K command is "Fetch economy data".
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from quant_hub.data.aligned import TREASURY_CLOSE, UNKNOWN, Timing
from quant_hub.data.series import FetchedSeries, SeriesMeta
from quant_hub.providers.massive import MassiveError

SOURCE = "massive-economy"
LABEL = "Economy"
ENDPOINTS = ("treasury-yields", "inflation-expectations", "inflation", "labor-market",
             "funding-conditions")
DERIVED = "derived"
"""The real yields' endpoint: computed from two others, never fetched."""

_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

# Timings (section "When each value is taken").
CURVE = Timing(TREASURY_CLOSE)                 # Treasury's quotes, at or near 15:30
TRADED = Timing(None, averaged=True)           # a median or average of the day's trades
SET = Timing()                                 # set by the Fed, not traded: no close
MARKET_MONTH = Timing(None, averaged=True)     # a month's average of daily values
MODEL_MONTH = Timing()                         # one model reading a month


def _released(lag: str, averaged: bool) -> Timing:
    return Timing(None, averaged=averaged, released=lag)


CPI_LAG, PCE_LAG = "about two weeks after its month", "about four weeks after its month"
JOBS_LAG = "usually on the next month's first Friday"
JOLTS_LAG = "about five weeks after its month"

# Publishers, for the citations.
TREASURY = "U.S. Department of the Treasury, daily par yield curve (Federal Reserve H.15)"
ST_LOUIS = "Federal Reserve Bank of St. Louis, FRED (copyrighted: citation required)"
CLEVELAND = "Federal Reserve Bank of Cleveland, inflation expectations"
BLS = "U.S. Bureau of Labor Statistics"
BEA = "U.S. Bureau of Economic Analysis"
BOARD = "Board of Governors of the Federal Reserve System (H.15)"
NEW_YORK_FED = ("© Federal Reserve Bank of New York. Content from the New York Fed subject "
                "to the Terms of Use at newyorkfed.org")


@dataclass(frozen=True)
class Entry:
    """One series: where it is in Massive's reply, what it is, which FRED
    series it matches, who publishes it, and its timing."""

    endpoint: str
    field: str
    title: str
    unit: str
    frequency: str
    fred_id: str
    publisher: str
    timing: Timing
    how: str = ""            # for a derived series: how it's computed

    @property
    def series(self) -> str:
        return self.field

    @property
    def citation(self) -> str:
        return f"{self.publisher}; via Massive's economy data"

    @property
    def note(self) -> str:
        parts = [f"FRED {self.fred_id}"]
        if self.how:
            parts.append(self.how)
        if self.timing.close is not None:
            parts.append(f"taken {self.timing.close.at:%H:%M} New York")
        if self.timing.released:
            parts.append(f"released {self.timing.released}")
        return "; ".join(parts)

    def meta(self) -> SeriesMeta:
        return SeriesMeta(SOURCE, self.series, self.title, self.unit, self.frequency,
                          self.citation, self.note)


def _curve(field: str, maturity: str, fred_id: str) -> Entry:
    return Entry("treasury-yields", field, f"{maturity} Treasury, constant maturity",
                 "percent", "daily", fred_id, TREASURY, CURVE)


_ENTRIES = (
    _curve("yield_1_month", "1-month", "DGS1MO"),
    _curve("yield_3_month", "3-month", "DGS3MO"),
    _curve("yield_1_year", "1-year", "DGS1"),
    _curve("yield_2_year", "2-year", "DGS2"),
    _curve("yield_5_year", "5-year", "DGS5"),
    _curve("yield_10_year", "10-year", "DGS10"),
    _curve("yield_30_year", "30-year", "DGS30"),
    Entry("inflation-expectations", "market_5_year",
          "5-year breakeven inflation, monthly average", "percent", "monthly", "T5YIEM",
          ST_LOUIS, MARKET_MONTH),
    Entry("inflation-expectations", "market_10_year",
          "10-year breakeven inflation, monthly average", "percent", "monthly", "T10YIEM",
          ST_LOUIS, MARKET_MONTH),
    Entry("inflation-expectations", "forward_years_5_to_10",
          "5-year, 5-year forward inflation expectation, monthly average", "percent", "monthly",
          "T5YIFRM", ST_LOUIS, MARKET_MONTH),
    *(Entry("inflation-expectations", f"model_{n}_year",
            f"Expected inflation over {n} year{'s' if n > 1 else ''} (Cleveland Fed model)",
            "percent", "monthly", f"EXPINF{n}YR", CLEVELAND, MODEL_MONTH)
      for n in (1, 5, 10, 30)),
    Entry("inflation", "cpi", "CPI, all items, seasonally adjusted", "index", "monthly",
          "CPIAUCSL", BLS, _released(CPI_LAG, True)),
    Entry("inflation", "cpi_core", "CPI less food and energy, seasonally adjusted", "index",
          "monthly", "CPILFESL", BLS, _released(CPI_LAG, True)),
    Entry("inflation", "pce", "PCE price index", "index", "monthly", "PCEPI", BEA,
          _released(PCE_LAG, True)),
    Entry("inflation", "pce_core", "PCE price index less food and energy", "index", "monthly",
          "PCEPILFE", BEA, _released(PCE_LAG, True)),
    Entry("inflation", "pce_spending",
          "Personal consumption expenditures, $ billions at an annual rate", "index", "monthly",
          "PCE", BEA, _released(PCE_LAG, True)),
    Entry("labor-market", "unemployment_rate", "Unemployment rate", "percent", "monthly",
          "UNRATE", BLS, _released(JOBS_LAG, False)),
    Entry("labor-market", "labor_force_participation_rate", "Labor force participation rate",
          "percent", "monthly", "CIVPART", BLS, _released(JOBS_LAG, False)),
    Entry("labor-market", "avg_hourly_earnings", "Average hourly earnings, total private, $",
          "index", "monthly", "CES0500000003", BLS, _released(JOBS_LAG, False)),
    Entry("labor-market", "job_openings", "Job openings, total nonfarm, thousands", "index",
          "monthly", "JTSJOL", BLS, _released(JOLTS_LAG, False)),
    Entry("funding-conditions", "effective_fed_funds_rate", "Effective federal funds rate",
          "percent", "daily", "DFF", BOARD, TRADED),
    Entry("funding-conditions", "fed_funds_target_lower",
          "Federal funds target range, lower bound", "percent", "daily", "DFEDTARL", BOARD, SET),
    Entry("funding-conditions", "fed_funds_target_upper",
          "Federal funds target range, upper bound", "percent", "daily", "DFEDTARU", BOARD, SET),
    Entry("funding-conditions", "interest_on_reserve_balances", "Interest on reserve balances",
          "percent", "daily", "IORB", BOARD, SET),
    Entry("funding-conditions", "secured_overnight_financing_rate",
          "Secured overnight financing rate (SOFR)", "percent", "daily", "SOFR", NEW_YORK_FED,
          TRADED),
    Entry("funding-conditions", "financial_commercial_paper_90d_rate",
          "90-day AA financial commercial paper", "percent", "daily", "DCPF3M", BOARD, TRADED),
    Entry("funding-conditions", "nonfinancial_commercial_paper_90d_rate",
          "90-day AA nonfinancial commercial paper", "percent", "daily", "DCPN3M", BOARD, TRADED),
    *(Entry(DERIVED, f"real_{n}_year", f"{n}-year real Treasury yield, monthly average (derived)",
            "percent", "monthly", f"FII{n}", f"{TREASURY}; {ST_LOUIS}", MARKET_MONTH,
            f"derived: the month's average yield_{n}_year less market_{n}_year")
      for n in (5, 10)),
)

CATALOG: dict[str, Entry] = {e.series: e for e in _ENTRIES}
"""Every series F1 stores, by id (module docstring, "The series")."""

REAL = {"real_5_year": ("yield_5_year", "market_5_year"),
        "real_10_year": ("yield_10_year", "market_10_year")}
"""Each real yield's nominal (daily) and breakeven (monthly average) series."""


def timing(series: str) -> Timing:
    """One series' timing, or ``UNKNOWN`` for an id not in the catalog."""
    entry = CATALOG.get(series)
    return entry.timing if entry is not None else UNKNOWN


def parse_endpoint(endpoint: str, rows: Iterable[dict]) -> list[FetchedSeries]:
    """One endpoint's rows as one ``FetchedSeries`` per catalog field.

    Nulls are left out, never filled. A field with no values gives no
    series (the caller names it). Fields not in the catalog are ignored.
    Raises ``MassiveError`` for a row without an ISO date, a value that
    isn't a finite number, or a date sent twice.
    """
    entries = [e for e in CATALOG.values() if e.endpoint == endpoint]
    if not entries or endpoint == DERIVED:
        raise MassiveError(f"{endpoint!r} isn't an economy endpoint")
    values: dict[str, dict[str, float]] = {e.field: {} for e in entries}
    for row in rows:
        day = str(row.get("date", "")) if isinstance(row, dict) else ""
        if not _DATE.fullmatch(day):
            raise MassiveError(f"{endpoint}: a row without an ISO date ({day!r})")
        for entry in entries:
            value = row.get(entry.field)
            if value is None:
                continue
            if (isinstance(value, bool) or not isinstance(value, int | float)
                    or not math.isfinite(value)):
                raise MassiveError(f"{endpoint}: {entry.field} on {day} isn't a number "
                                   f"({value!r})")
            if day in values[entry.field]:
                raise MassiveError(f"{endpoint}: {entry.field} has {day} twice")
            values[entry.field][day] = float(value)
    parsed = []
    for entry in entries:
        got = values[entry.field]
        if got:
            days = sorted(got)
            parsed.append(FetchedSeries(entry.meta(), tuple(days), tuple(got[d] for d in days)))
    return parsed


def real_yield(series: str, nominal: Sequence[tuple[str, float]],
               breakeven: Sequence[tuple[str, float]]) -> FetchedSeries | None:
    """Review D: each month's average nominal yield less its breakeven.

    ``nominal`` is daily (ISO date, percent); ``breakeven`` is monthly,
    dated the month's 1st. A month the breakeven lacks, or with no nominal
    day, is left out. None when no month is left.
    """
    entry = CATALOG[series]
    if entry.endpoint != DERIVED:
        raise ValueError(f"{series!r} isn't a derived series")
    by_month: dict[str, list[float]] = defaultdict(list)
    for day, value in nominal:
        by_month[day[:7]].append(value)
    days, values = [], []
    for day, value in sorted(breakeven):
        month = by_month.get(day[:7])
        if month:
            days.append(day)
            values.append(round(sum(month) / len(month) - value, 6))
    return FetchedSeries(entry.meta(), tuple(days), tuple(values)) if days else None
