"""The SEC's Financial Statement Data Sets: every filer's industry code (EQS, D180).

One zip a quarter, 65 to 128 MB. Only one of its files is wanted here,
``sub.txt``: a row for each filing, with the filer's CIK, name, SIC code and
form. The SEC's server gives parts of a file, and a zip keeps its index at
its end, so a quarter takes three requests and about 1.1 MB:

1. one byte, whose answer says how long the file is;
2. the last 64 KB, which hold the zip's index;
3. the bytes of ``sub.txt``, from its own header to the next file's.

``zipfile`` then reads them as it would the whole file, checksum included,
through ``_Parts``: a file that knows only the bytes fetched. A server that
ignores the range is refused, never downloaded whole (``SecClient.part``).
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin

from quant_hub.data.screen import FilerIndustry

LISTING_URL = ("https://www.sec.gov/data-research/sec-markets-data/"
               "financial-statement-data-sets")
SUBMISSIONS = "sub.txt"
#: The zip's last bytes, its index among them: four files' entries are under 1 KB.
TAIL_BYTES = 1 << 16
#: ``sub.txt`` is about 1 MB compressed and 3 MB not; far more isn't it.
MAX_PART = 16 << 20
MAX_TEXT = 64 << 20
_LINK = re.compile(r'href="([^"]*/(\d{4}q[1-4])\.zip)"', re.IGNORECASE)


class DataSetError(ValueError):
    """The listing or a quarter's zip can't be read; the message says what."""


@dataclass(frozen=True, order=True)
class DataSet:
    """One quarter's zip on the listing page: "2026q3"."""

    name: str
    url: str


def listing(html: str) -> list[DataSet]:
    """The quarters a listing page links to, newest first."""
    found = {m.group(2).lower(): urljoin(LISTING_URL, m.group(1)) for m in _LINK.finditer(html)}
    if not found:
        raise DataSetError(f"no quarterly zips on {LISTING_URL}: the page may have changed")
    return [DataSet(name, found[name]) for name in sorted(found, reverse=True)]


class _Parts(io.RawIOBase):
    """A file of which only some spans are held; reading any other raises."""

    def __init__(self, size: int) -> None:
        self._size, self._at, self._held = size, 0, []

    def add(self, start: int, data: bytes) -> None:
        self._held.append((start, data))

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._at

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        self._at = {io.SEEK_SET: 0, io.SEEK_CUR: self._at, io.SEEK_END: self._size}[whence] + offset
        if self._at < 0:
            raise OSError("before the start of the file")
        return self._at

    def read(self, count: int = -1) -> bytes:
        end = self._size if count is None or count < 0 else min(self._at + count, self._size)
        if end <= self._at:
            return b""
        for start, data in self._held:
            if start <= self._at and end <= start + len(data):
                piece = data[self._at - start:end - start]
                self._at = end
                return piece
        raise DataSetError(f"bytes {self._at} to {end} weren't fetched")


def member(part: Callable[[str, int, int], tuple[bytes, int]], url: str, name: str) -> bytes:
    """The file ``name`` from the zip at ``url``, from three parts of it
    (module docstring). ``part`` is ``SecClient.part``."""
    _, size = part(url, 0, 0)
    first = max(size - TAIL_BYTES, 0)
    tail, _ = part(url, first, size - 1)
    held = _Parts(size)
    held.add(first, tail)
    try:
        with zipfile.ZipFile(held) as archive:
            info = archive.getinfo(name)
            following = [i.header_offset for i in archive.infolist()
                         if i.header_offset > info.header_offset]
            end = min(following, default=archive.start_dir)
            if end - info.header_offset > MAX_PART or info.file_size > MAX_TEXT:
                raise DataSetError(f"{name} in {url} is far larger than expected")
            held.add(info.header_offset, part(url, info.header_offset, end - 1)[0])
            return archive.read(info)
    except KeyError:
        raise DataSetError(f"{url} has no {name}") from None
    except zipfile.BadZipFile as exc:
        raise DataSetError(f"{url} can't be read as a zip: {exc}") from exc


def industries(text: bytes, dataset: str) -> list[FilerIndustry]:
    """``sub.txt`` as one row a filer: the name and SIC code of its last
    filing in the quarter that has a code, and every form it filed."""
    rows = csv.DictReader(io.StringIO(text.decode("utf-8", errors="replace")), delimiter="\t",
                          quoting=csv.QUOTE_NONE)
    if rows.fieldnames is None or not {"cik", "name", "sic", "form", "filed"} <= set(
            rows.fieldnames):
        raise DataSetError(f"{dataset}'s {SUBMISSIONS} lacks a column it should have")
    latest: dict[int, tuple[tuple, str, str]] = {}
    forms: dict[int, set[str]] = {}
    for row in rows:
        try:
            cik = int(row["cik"])
        except (TypeError, ValueError):
            continue
        sic, name = (row["sic"] or "").strip(), (row["name"] or "").strip()
        forms.setdefault(cik, set()).add((row["form"] or "").strip())
        rank = (bool(sic), row["filed"] or "")
        if cik not in latest or rank >= latest[cik][0]:
            latest[cik] = (rank, sic, name)
    return [FilerIndustry(cik, sic, name, tuple(sorted(forms[cik] - {""})), dataset)
            for cik, (_, sic, name) in sorted(latest.items())]
