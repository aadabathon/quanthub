"""Insiders' ownership filings (Forms 3, 4 and 5) as the SEC files them in
XML (S4a, D146; ``data/insiders.py`` has the design).

- **Where the XML is:** a filing's index (S1) names its styled copy,
  ``xslF345X06/form4.xml``. The raw XML is the same file without the
  ``xslF345X0n/`` folder, in the same accession's folder on EDGAR.
- **What's read:** the issuer, the period, an amendment's original date,
  each reporting owner and their relationship, the 10b5-1 box
  (``aff10b5One``, on the form since 2023; absent before), every Table I
  and Table II transaction with its footnote ids, the footnotes, and the
  remarks. Holdings lines are skipped (Review G).
- **Values** sit in ``<value>`` children. A missing or empty field is
  None, never a guess. Dates keep their first ten characters (ISO).

It parses with the standard library's ``xml.etree``, as N-PORT's provider
does, and fetches nothing itself: ``services/insiders.py`` fetches each
document through ``SecClient.get``, under the SEC's identity and throttle.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from quant_hub.data.filings import ARCHIVES
from quant_hub.data.insiders import Line, Owner, OwnershipFiling

_STYLED = re.compile(r"^xsl[A-Z0-9]+/", re.IGNORECASE)
_TRUE = {"1", "true"}


class OwnershipError(ValueError):
    """An ownership document can't be read; the message says which."""


def raw_document(primary_document: str) -> str:
    """The XML's file name from the index's styled one: "form4.xml"."""
    return _STYLED.sub("", primary_document.strip())


def document_url(cik: int, accession: str, primary_document: str) -> str:
    """The raw XML on EDGAR."""
    return f"{ARCHIVES}/{int(cik)}/{accession.replace('-', '')}/{raw_document(primary_document)}"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(element: ET.Element | None, *names: str) -> ET.Element | None:
    """The first child along ``names`` (namespaces ignored), or None."""
    for name in names:
        if element is None:
            return None
        element = next((c for c in element if _local(c.tag) == name), None)
    return element


def _children(element: ET.Element | None) -> list[ET.Element]:
    """An element's children, or none for a missing one (an empty element
    is falsy, so ``element or ()`` would misread it)."""
    return [] if element is None else list(element)


def _text(element: ET.Element | None, *names: str) -> str:
    """A field's text: the element's own, or its ``<value>`` child's."""
    found = _child(element, *names)
    if found is None:
        return ""
    value = _child(found, "value")
    return ((value.text if value is not None else found.text) or "").strip()


def _number(text: str) -> float | None:
    try:
        return float(text) if text else None
    except ValueError:
        return None


def _flag(text: str) -> bool:
    return text.strip().lower() in _TRUE


def _owner(element: ET.Element) -> Owner:
    relation = _child(element, "reportingOwnerRelationship")
    try:
        cik = int(_text(element, "reportingOwnerId", "rptOwnerCik"))
    except ValueError:
        raise OwnershipError("a reporting owner without a CIK") from None
    officer = _flag(_text(relation, "isOfficer"))
    other = _flag(_text(relation, "isOther"))
    title = _text(relation, "officerTitle") if officer else _text(relation, "otherText")
    return Owner(cik, _text(element, "reportingOwnerId", "rptOwnerName"),
                 _flag(_text(relation, "isDirector")), officer,
                 _flag(_text(relation, "isTenPercentOwner")), other, title)


def _line(element: ET.Element, seq: int, derivative: bool) -> Line:
    disposed = _text(element, "transactionAmounts", "transactionAcquiredDisposedCode").upper()
    footnotes = tuple(dict.fromkeys(f.get("id", "") for f in element.iter()
                                    if _local(f.tag) == "footnoteId" and f.get("id")))
    return Line(
        seq=seq, derivative=derivative,
        security=_text(element, "securityTitle"),
        date=_text(element, "transactionDate")[:10],
        code=_text(element, "transactionCoding", "transactionCode").upper(),
        shares=_number(_text(element, "transactionAmounts", "transactionShares")),
        price=_number(_text(element, "transactionAmounts", "transactionPricePerShare")),
        acquired={"A": True, "D": False}.get(disposed),
        after=_number(_text(element, "postTransactionAmounts",
                            "sharesOwnedFollowingTransaction")),
        direct=_text(element, "ownershipNature", "directOrIndirectOwnership").upper() != "I",
        nature=_text(element, "ownershipNature", "natureOfOwnership"),
        footnotes=footnotes)


def parse_ownership(payload: bytes, accession: str, filed: str,
                    accepted: str = "") -> OwnershipFiling:
    """One ownership document as an ``OwnershipFiling``. ``filed`` and
    ``accepted`` come from the filing index: the XML doesn't carry them.
    Raises ``OwnershipError`` naming what's wrong."""
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise OwnershipError(f"{accession}: not XML ({exc})") from None
    if _local(root.tag) != "ownershipDocument":
        raise OwnershipError(f"{accession}: not an ownership document ({_local(root.tag)})")
    form = _text(root, "documentType").upper()
    try:
        issuer = int(_text(root, "issuer", "issuerCik"))
    except ValueError:
        raise OwnershipError(f"{accession}: no issuer CIK") from None
    box_text = _text(root, "aff10b5One")
    lines: list[Line] = []
    for table, row, derivative in (("nonDerivativeTable", "nonDerivativeTransaction", False),
                                   ("derivativeTable", "derivativeTransaction", True)):
        for element in _children(_child(root, table)):
            if _local(element.tag) == row:
                lines.append(_line(element, len(lines) + 1, derivative))
    footnotes = tuple((f.get("id", ""), " ".join((f.text or "").split()))
                      for f in _children(_child(root, "footnotes"))
                      if _local(f.tag) == "footnote")
    return OwnershipFiling(
        accession=accession, issuer_cik=issuer,
        issuer_name=_text(root, "issuer", "issuerName"),
        symbol=_text(root, "issuer", "issuerTradingSymbol").upper(),
        form=form, filed=filed[:10], period=_text(root, "periodOfReport")[:10],
        original=_text(root, "dateOfOriginalSubmission")[:10],
        box=_flag(box_text) if box_text else None,
        remarks=" ".join(_text(root, "remarks").split()),
        owners=tuple(_owner(o) for o in root if _local(o.tag) == "reportingOwner"),
        lines=tuple(lines), footnotes=footnotes, accepted=accepted)
