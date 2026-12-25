"""The Screener's data: gathered from the store, and its two fetches (EQSa, D180).

``ScreenerService`` serves the Screener page (EQSb, to come); ``data/screen.py``
holds the math.

- **Reading** (``view``) needs no network. The rows are the newest stored
  session's, with Movers' own market caps (``MarketSummaryService.view``), so
  the two pages can't disagree. The screen is kept until a fetch or a new
  session changes what's stored.
- **"Fetch fundamentals"** (``fundamentals_steps``): the frames not fetched in
  a week, one a step, then the listing of the SEC's quarterly data sets. That
  step finds the ones not stored among the newest four; each is one step of
  three small requests (``providers/sec_datasets.py``).
- **"Fetch cash flows"** (``cash_flow_steps``): one request a step, for each
  company and tag the frames can't settle, the largest companies first. What
  was asked for is recorded with the period end it ran to, whether or not
  anything came. So the plan resumes where it stopped, and later asks only for
  companies with a newer quarter. A cash flow the first tag doesn't settle
  either is asked for under the second (D186), as the next request: only the
  first one's answer says whether it's needed.

Both are plans for ``StepChain`` (D142): stoppable, a request a task, so the
worker stays free between them. ``fatal`` stops a chain when the SEC can't be
reached or refuses. Views and steps run on the task-worker thread.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from quant_hub.data.fundamentals import Fact
from quant_hub.data.market_summary import DILUTED_FRAME, EPS_FRAME
from quant_hub.data.screen import (
    CASH_FLOW,
    CONTINUING,
    EQUITY,
    NET_INCOME,
    REVENUE,
    Screen,
    build,
    group_facts,
    own_cash_flow,
    own_figures_needed,
    screen_frames,
    settles,
)
from quant_hub.data.statements import FORMS
from quant_hub.providers.massive import SOURCE
from quant_hub.providers.sec_datasets import (
    LISTING_URL,
    SUBMISSIONS,
    DataSet,
    industries,
    listing,
    member,
)
from quant_hub.providers.sec_edgar import SecError, SecNotFound, facts_from_concept
from quant_hub.services.market_summary import (
    LIST_STALE,
    MarketSummaryService,
    Step,
    StepResult,
)
from quant_hub.services.not_stored import NotStoredError
from quant_hub.storage.market_store import (
    DATA_SETS,
    FRAME,
    INDUSTRIES,
    SEC,
    MarketStore,
)

NO_IDENTITY = ('The SEC\'s data needs [sec] identity = "Your Name you@example.com" in '
               "settings.toml, then a restart")
#: A company's own figures are kept this far back: two fiscal years, and the
#: quarters since, with room for a late filer.
OWN_DAYS = 1100
LABELS = {CASH_FLOW[0]: "operating cash flow", NET_INCOME[0]: "net income",
          CONTINUING: "cash flow from continuing operations"}


@dataclass(frozen=True)
class ScreenerView:
    """The screen on the newest stored session, and what it stands on."""

    day: date
    screen: Screen = field(repr=False)
    frames_fetched: datetime | None          # the oldest of the newest frames' fetches
    industries_fetched: datetime | None
    to_fetch: int                            # requests "Fetch cash flows" would make
    note: str = ""


class ScreenerService:
    def __init__(self, market: MarketSummaryService, store: MarketStore) -> None:
        self._market = market
        self._store = store
        self._kept: tuple[tuple, ScreenerView, list[tuple[int, str, date]]] | None = None

    @property
    def has_identity(self) -> bool:
        return self._market.has_identity

    # ---------------------------------------------------------------- view
    def view(self) -> ScreenerView:
        """The screen on the newest stored session. Raises ``NotStoredError``
        with no session or no fundamentals stored."""
        return self._read()[0]

    def _read(self) -> tuple[ScreenerView, list[tuple[int, str, date]]]:
        coverage = self._market.coverage()
        if not coverage.sessions:
            raise NotStoredError("No session stored", "press Fetch latest on Movers")
        held = self._store.fetches(SEC, FRAME)
        wanted = ["/".join(f) for f in screen_frames(self._market.latest_session())]
        # Movers fetches the market cap's frames; revenue's are only the Screener's.
        if not any(rows for key, (_, rows) in held.items() if key.split("/")[1] in REVENUE):
            raise NotStoredError("No fundamentals stored", "press Fetch fundamentals")
        stamp = (coverage.last, self._store.stamp(SEC), self._store.stamp(SOURCE))
        if self._kept is None or self._kept[0] != stamp:
            session = self._market.view(coverage.last)
            tags = (*REVENUE, *NET_INCOME, *CASH_FLOW, *EQUITY)
            sources = [("us-gaap", c, "USD") for c in tags] + [EPS_FRAME, DILUTED_FRAME]
            own: dict[int, dict[str, list]] = defaultdict(dict)
            for (cik, concept), facts in self._store.company_facts().items():
                own[cik][concept] = facts
            asked = self._store.company_fetches()
            for cik, concept in asked:           # asked for, and none came
                own[cik].setdefault(concept, [])
            screen = build(session.movers,
                           group_facts((s[1], self._store.frame_rows(*s)) for s in sources),
                           own, self._store.industries(), session.day)
            needed = own_figures_needed(screen, asked)
            self._kept = (stamp, self._describe(session.day, screen, held, wanted, len(needed)),
                          needed)
        return self._kept[1], self._kept[2]

    def _describe(self, day: date, screen: Screen, held: Mapping[str, tuple[datetime, int]],
                  wanted: list[str], to_fetch: int) -> ScreenerView:
        notes = []
        missing = [key for key in wanted if key not in held]
        if missing:
            notes.append(f"{len(missing)} of the {len(wanted)} frames were never fetched, so some "
                         "figures are missing: press Fetch fundamentals")
        # Movers fetches the net income's frames alone, and its newest quarter ends the
        # twelve months for every figure.
        at = {income: [held[k][0] for k in wanted if k in held
                       and (k.split("/")[1] in NET_INCOME) is income] for income in (True, False)}
        if at[True] and at[False] and max(at[True]) - min(at[False]) > LIST_STALE:
            notes.append(f"the net income is newer than the other figures, from "
                         f"{min(at[False]):%Y-%m-%d}, so ratios may be missing for companies that "
                         "have reported since: press Fetch fundamentals")
        codes = self._store.fetches(SEC, INDUSTRIES)
        if not codes:
            notes.append("no industry codes stored, so no sectors, and banks aren't told apart: "
                         "press Fetch fundamentals")
        return ScreenerView(day, screen, min((held[k][0] for k in wanted if k in held),
                                             default=None),
                            max((at for at, _ in codes.values()), default=None), to_fetch,
                            "; ".join(notes))

    # --------------------------------------------------- Fetch fundamentals
    def fundamentals_steps(self) -> list[Step]:
        """The stale frames, then the industry codes (module docstring)."""
        self._require_identity()
        steps = self._market.frame_steps(screen_frames(self._market.latest_session()))
        steps.append(Step("the SEC's data sets", 0.0, self._plan_industries))
        return steps

    def _plan_industries(self) -> StepResult:
        page = self._market.sec_client().get(LISTING_URL).decode("utf-8", "replace")
        newest = listing(page)[:DATA_SETS]
        held = self._store.fetches(SEC, INDUSTRIES)
        absent = [d for d in newest if not held.get(d.name, (None, 0))[1]]
        return StepResult(f"the SEC's data sets: {len(absent)} of the newest {len(newest)} to "
                          "read", tuple(Step(f"the industry codes, {d.name}", 0.0,
                                             lambda d=d: self._fetch_industries(d))
                                        for d in absent))

    def _fetch_industries(self, dataset: DataSet) -> StepResult:
        text = member(self._market.sec_client().part, dataset.url, SUBMISSIONS)
        rows = industries(text, dataset.name)
        if not rows:
            raise SecError(f"{dataset.name}'s list of filings is empty")
        kept = self._store.save_industries(dataset.name, rows, self._market.stamp())
        return StepResult(f"the industry codes, {dataset.name}: {kept:,} filers")

    # ----------------------------------------------------- Fetch cash flows
    def cash_flow_steps(self) -> list[Step]:
        """A request for each figure the frames can't settle, the largest
        companies first (module docstring)."""
        self._require_identity()
        view, needed = self._read()
        names = {r.cik: r.ticker for r in reversed(view.screen.rows)}

        def step(cik: int, concept: str, through: date) -> Step:
            what = f"{names[cik]}'s {LABELS[concept]}"
            return Step(what, 0.0, lambda: run(cik, concept, through, what))

        def run(cik: int, concept: str, through: date, what: str) -> StepResult:
            facts = self._fetch_own(cik, concept, through)
            # the first tag doesn't settle it: the second is the next request
            unsettled = concept == CASH_FLOW[0] and not settles(own_cash_flow(facts), view.day)
            return StepResult(f"{what}: {len(facts):,} figures",
                              (step(cik, CONTINUING, through),) if unsettled else ())

        return [step(cik, concept, through) for cik, concept, through in needed]

    def _fetch_own(self, cik: int, concept: str, through: date) -> list[Fact]:
        """One request: the filer's own figures for a tag, stored."""
        try:
            doc = self._market.sec_client().concept(cik, "us-gaap", concept)
        except SecNotFound:                      # it never tagged it: recorded as none
            doc = {}
        since = (through - timedelta(days=OWN_DAYS)).isoformat()
        filed = [f for f in facts_from_concept(doc) if f.form in FORMS]
        facts = [f for f in filed if f.end >= since]     # all too old: it uses another tag now
        if not filed and self._store.has_company_facts(cik, concept):
            raise SecError("the SEC gave no figures, so the ones stored are kept")
        self._store.save_company_facts(cik, concept, facts, through, self._market.stamp())
        return facts

    def _require_identity(self) -> None:
        if not self.has_identity:
            raise SecError(NO_IDENTITY)


def fatal(exc: Exception) -> bool:
    """Whether a failed step should stop the chain: the SEC unreachable, or
    refusing every request."""
    return isinstance(exc, SecError) and exc.fatal
