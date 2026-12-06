"""What's missing from the store, kept apart from the button that fills it (G5b, D161).

A service's "not stored" message is shared by several pages, and used to
name the button of only one of them: "no SEC filings stored for MSFT:
press Fetch from SEC" showed on Description, whose button is Fetch all.
``NotStoredError`` keeps the two parts apart:

- ``missing``: what isn't stored, as the service sees it ("no SEC filings
  stored for MSFT");
- ``fix``: what fills it, from the page the service was written for
  ("press Fetch from SEC");
- ``alternative``: another way round, when there is one ("use the CIK").

``str()`` joins them as before, "missing: fix, or alternative", so a page
that shows ``str(exc)`` reads as it did. A page with its own button calls
``fixed_by("press Fetch all")``. It's a plain ``ValueError``, so every
``except ValueError`` still catches it.
"""

from __future__ import annotations


class NotStoredError(ValueError):
    """Nothing stored to read: what's missing, and what fills it."""

    def __init__(self, missing: str, fix: str, alternative: str = "") -> None:
        self.missing, self.fix, self.alternative = missing, fix, alternative
        super().__init__(self.fixed_by(fix))

    def fixed_by(self, fix: str) -> str:
        """The message with ``fix`` in place of the service's own, such as
        a page's button: "no SEC filings stored for MSFT: press Fetch all"."""
        return f"{self.missing}: {fix}" + (f", or {self.alternative}" if self.alternative else "")
