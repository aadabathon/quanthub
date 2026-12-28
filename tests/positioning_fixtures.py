"""Made-up positioning reports, and the CFTC's replies that would carry them
(D198).

The column names are written out again here, not taken from
``providers/cftc.py``, so a swapped or misspelled one there fails a test.
"""

from __future__ import annotations

from datetime import date, timedelta

from quant_hub.data.positioning import BY_CODE, FINANCIAL, Report
from quant_hub.providers.cftc import CFTCError

SP500, GOLD = "13874+", "088691"
COLUMNS = {
    "financial": {
        "longs": ["dealer_positions_long_all", "asset_mgr_positions_long",
                  "lev_money_positions_long", "other_rept_positions_long",
                  "nonrept_positions_long_all"],
        "shorts": ["dealer_positions_short_all", "asset_mgr_positions_short",
                   "lev_money_positions_short", "other_rept_positions_short",
                   "nonrept_positions_short_all"],
        "spreads": ["dealer_positions_spread_all", "asset_mgr_positions_spread",
                    "lev_money_positions_spread", "other_rept_positions_spread", None]},
    "commodity": {
        "longs": ["prod_merc_positions_long", "swap_positions_long_all",
                  "m_money_positions_long_all", "other_rept_positions_long",
                  "nonrept_positions_long_all"],
        "shorts": ["prod_merc_positions_short", "swap__positions_short_all",
                   "m_money_positions_short_all", "other_rept_positions_short",
                   "nonrept_positions_short_all"],
        "spreads": [None, "swap__positions_spread_all", "m_money_positions_spread",
                    "other_rept_positions_spread", None]},
}


def made(code: str = SP500, day: date = date(2026, 12, 21), net: float = 0.0,
         interest: int = 100_000, posted: str = "", changed: str = "") -> Report:
    """A report that balances, its speculators net ``net`` of open interest (up
    to 30% either way) against the second group."""
    x = round(net * interest)
    side = [interest * p // 100 for p in (5, 30, 30, 5, 10)]
    spreads = (0, interest // 10, interest // 20, interest // 20, 0)
    longs = (side[0], side[1] - x, side[2] + x, side[3], side[4])
    when = f"{day + timedelta(days=2)}T20:30:06.535Z"
    return Report(code, day, interest, longs, tuple(side), spreads, 0.06, 0.18,
                  posted or when, changed or posted or when)


def reply(r: Report) -> dict:
    """The row the CFTC would send for ``r``: every value text, no blanks."""
    columns = COLUMNS[BY_CODE[r.code].report]
    row = {"cftc_contract_market_code": r.code,
           "report_date_as_yyyy_mm_dd": f"{r.day}T00:00:00.000",
           "open_interest_all": str(r.open_interest),
           ":created_at": r.posted, ":updated_at": r.changed}
    for side in ("longs", "shorts", "spreads"):
        row |= {name: str(n) for name, n in zip(columns[side], getattr(r, side)) if name}
    for name, share in (("long", r.top_long), ("short", r.top_short)):
        if share is not None:
            row[f"conc_net_le_4_tdr_{name}_all"] = f"{100 * share:.1f}"
    return row


class FakeCFTC:
    """The CFTC, holding ``reports``: answers as the API does, by report and by
    ``since``. ``down`` names the reports it won't serve."""

    def __init__(self, *reports: Report) -> None:
        self.held = {(r.code, r.day): r for r in reports}
        self.down: dict[str, str] = {}
        self.asked: list[tuple[str, str | None]] = []

    def publish(self, *reports: Report) -> None:
        self.held |= {(r.code, r.day): r for r in reports}

    def rows(self, report: str, since: str | None = None) -> list[dict]:
        self.asked.append((report, since))
        if report in self.down:
            raise CFTCError(self.down[report])
        return [reply(r) for r in self.held.values()
                if BY_CODE[r.code].report == report and (since is None or r.changed >= since)]


def every_market(day: date, net: float = 0.0, leave_out: tuple[str, ...] = (),
                 only: str = "", **kw) -> list[Report]:
    """A report of each market on ``day``, all alike."""
    return [made(code, day, net, **kw) for code, m in BY_CODE.items()
            if code not in leave_out and only in ("", m.report)]


def weekly(code: str, nets: list[float], last: date) -> list[Report]:
    """A report a week, ending on ``last``."""
    return [made(code, last - timedelta(weeks=len(nets) - 1 - i), net)
            for i, net in enumerate(nets)]


__all__ = ["COLUMNS", "FINANCIAL", "GOLD", "SP500", "FakeCFTC", "every_market", "made", "reply",
           "weekly"]
