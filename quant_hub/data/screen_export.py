"""A screen written out, and a cell explained (EQSb, D181).

**The export** holds every match, not only the rows the page shows, with
values as they are: dollars, and ratios and growth as plain numbers (0.18 is
18%).

- **The CSV** is one row a company. A missing value and an "n/m" are both
  blank: a zero would be a figure.
- **The JSON** also has each value's reason or note, and the figures behind
  it: the pieces summed, their periods, accession numbers and tag. It says
  which session, fetches, filters and order gave the screen.

**On the page,** hovering a ratio shows the same pieces (``explain``).
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from pathlib import Path

from quant_hub.data.screen import MEASURES, ScreenRow, Trailing

#: The measures' names in the files.
COLUMNS = {"cap": "market_cap", "pe": "pe", "ps": "ps", "pb": "pb", "pcf": "pcf",
           "growth": "revenue_growth"}
HEADER = ("ticker", "name", "cik", "sic", "division", "group", "close", *COLUMNS.values(),
          "figures_to", "notes")


def behind(row: ScreenRow, key: str) -> tuple[tuple[str, Trailing], ...]:
    """The named figures a measure divides by, or grows from."""
    f = row.figures
    if f is None:
        return ()
    return {"pe": (("net income", f.net_income),), "ps": (("revenue", f.revenue),),
            "pb": (("equity", f.equity),), "pcf": (("operating cash flow", f.cash_flow),),
            "growth": (("revenue", f.revenue), ("revenue a year before", f.revenue_before)),
            }.get(key, ())


def _day(value: date | str | None) -> str:
    return "" if value is None else str(value)


def explain(row: ScreenRow, key: str) -> str:
    """A cell's hover text: its note, then the pieces summed, their dates
    and their tag."""
    value = row.values[key]
    note = value.note or value.reason
    lines = [note[:1].upper() + note[1:]]
    if value.value is None:
        return lines[0]
    for name, figure in behind(row, key):
        if len(figure.pieces) > 1:
            lines.append(f"{name[:1].upper()}{name[1:]}:")
            lines += [f"{'+' if sign > 0 else '−'} {f.value:,.0f}, {_day(f.start)} to {_day(f.end)}"
                      for sign, f in figure.pieces]
        if figure.concept:
            lines.append(f"Tag: {figure.concept}")
    return "\n".join(dict.fromkeys(lines))


def write_csv(rows: Iterable[ScreenRow], path: Path) -> Path:
    """One row a company (module docstring)."""
    path = Path(path)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADER)
        for r in rows:
            values = [r.values[k].value for k in COLUMNS]
            writer.writerow([r.ticker, r.name, r.cik, r.sic, r.division, r.group, r.close,
                             *("" if v is None else v for v in values), _day(r.through),
                             "; ".join(r.notes)])
    return path


def _figure(name: str, figure: Trailing) -> dict:
    return {"name": name, "value": figure.value, "to": _day(figure.through) or None,
            "tag": figure.concept, "note": figure.note, "pieces": [
                {"sign": sign, "value": f.value, "start": _day(f.start) or None,
                 "end": _day(f.end), "accession": f.accession} for sign, f in figure.pieces]}


def write_json(rows: Sequence[ScreenRow], path: Path, about: Mapping) -> Path:
    """The screen with its provenance; ``about`` is the session, the
    fetches, the filters and the order."""
    path = Path(path)
    companies = [{
        "ticker": r.ticker, "name": r.name, "cik": r.cik, "sic": r.sic, "division": r.division,
        "group": r.group, "close": r.close, "figures_to": _day(r.through) or None,
        "notes": list(r.notes), "values": {COLUMNS[k]: {
            "value": r.values[k].value, "reason": r.values[k].reason, "note": r.values[k].note,
            "marks": list(r.values[k].marks),
            "figures": [_figure(name, f) for name, f in behind(r, k)]} for k in MEASURES}}
        for r in rows]
    path.write_text(json.dumps({**about, "companies": companies}, indent=1, ensure_ascii=False,
                               allow_nan=False), encoding="utf-8")
    return path
