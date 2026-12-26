"""Made-up 10-Ks and 10-Qs for Filing compare's tests (FC, D196): a report's
HTML, laid out as EDGAR's are, with any section's text put in by the test."""

BUSINESS = [
    "We make garden tools and sell them through hardware stores in three regions.",
    "Our largest customer accounted for 12% of net sales in 2025.",
    "We employ about 4,100 people, most of them at our plant in the valley.",
    "Demand for garden tools is highest in the spring, and we build stock through the winter.",
    "We compete on price and on how long a tool lasts, and several competitors are larger.",
    "Our tools are forged at one plant, finished by hand and shipped to stores by truck. We hold "
    "patents on two of the hinges and on the way we temper a blade, and the first of them runs "
    "out in eight years. We license nothing from others.",
    "Hardware stores order in the autumn for the season ahead. We ship most of those orders "
    "between January and April, and the rest follow as the weather warms. Orders can be "
    "cancelled until they ship, so we don't report a backlog as though it were sold."]
RISK = [
    "<b>We may lose our largest customer</b>",
    "Our largest customer can cancel its orders at any time. The loss of its orders would "
    "reduce our sales and could leave us with stock we cannot sell.",
    "<b>Steel prices could rise</b>",
    "Steel is the main material in our tools. We buy it on the open market, and we may not be "
    "able to pass higher prices on to our customers.",
    "Our plant sits beside a river that floods. A flood could stop production for several weeks, "
    "and our insurance might not cover the whole loss.",
    "A failure of our computer systems could delay orders and shipments to every region.",
    "We depend on a small number of managers, and losing any of them could hurt our business.",
    "New rules on the coatings we use could make our tools dearer to make, and we might have to "
    "stop selling some of them in one or more states until a safer coating is ready."]
LEGAL = ["We are party to lawsuits from time to time, most of them about injuries. None of them is likely to have a material "
         "effect on our financial position, in the opinion of management and its counsel."]
MDA = [
    "Net sales rose 9% to $812 million in 2025, on higher volume in every region.",
    "Gross margin was 31.4% of net sales, compared with 30.2% a year earlier, as freight costs "
    "fell and the plant ran closer to its capacity.",
    "Selling expenses rose with the number of stores we serve and the cost of visiting them.",
    "We ended the year with cash of $96 million and nothing drawn on our credit line.",
    "We expect to spend $40 million on the plant next year, paid for from operations.",
    "Our critical estimates concern stock that sells slowly and the returns our customers make.",
    "We review slow stock each quarter and write it down when we expect to sell it below cost. "
    "The estimate rests on the last three seasons of sales for each line of tools, and a cold "
    "spring can leave us with more of it than we expected when we built it.",
    "Customers may return unsold tools at the end of the season. We set aside an amount for "
    "returns from what came back in earlier seasons, and adjust it as the season closes."]
CONTROLS = ["Our management evaluated the disclosure controls and procedures at the end of the "
            "period and concluded that they were effective at the reasonable assurance level. Nothing in "
            "our internal control changed in the last quarter."]
NOTES = {
    "DebtDisclosureTextBlock": ("Note 4. Debt", [
        "The credit line lets us borrow up to $150 million until June 30, 2028, at a floating rate "
        "that depends on our leverage. We were in compliance with its covenants at year end.",
        "The bank may ask for its money at once if we break a covenant. It holds a claim on our "
        "stock and on what customers owe us, and we may not sell the plant without its consent. "
        "We pay a small fee on the part of the line that we leave unused each quarter."]),
    "RevenueRecognitionTextBlock": ("Note 2. Revenue", [
        "We record revenue when a customer takes delivery of the tools. Payment is due within "
        "sixty days, and we grant no longer terms.",
        "Stores may return what they haven't sold when the season closes. We lower revenue by "
        "what we expect to come back, and hold the cost of those tools as stock on its way home. "
        "We pay stores to show our tools near the door, and count that against revenue too.",
        "A contract covers one season. We have nothing left to deliver on it at year end."])}
EXHIBITS = [("10.1", "Credit agreement dated June 30, 2023, incorporated by reference to our "
                     "Form 8-K of July 3, 2023."),
            ("10.2", "Form of stock option agreement for officers, filed herewith."),
            ("10.3", "Supply agreement for steel bar dated March 1, 2024, filed herewith."),
            ("21", "List of the companies we own, with the state each was formed in."),
            ("23", "Consent of our independent auditors to the use of their report on our "
                   "accounts in the forms we have filed to sell shares to our employees."),
            ("31.1", "Certification of our chief executive officer, as the rules require."),
            ("31.2", "Certification of our chief financial officer, as the rules require."),
            ("32", "Certification of both officers under section 906, furnished herewith."),
            ("99.1", "Letter to the holders of our shares about the sale of the northern "
                     "warehouse and the date by which they must return their old certificates."),
            ("99.2", "Description of the shares we have registered, with the votes each carries "
                     "and what its holder would get if we were wound up or sold to another."),
            ("101", "The accounts in this report as tagged data, for a computer to read.")]

_TITLES = {"business": ("1", "Business"), "risk": ("1A", "Risk Factors"),
           "cyber": ("1C", "Cybersecurity"), "legal": ("3", "Legal Proceedings"),
           "mda": ("7", "Management's Discussion and Analysis"),
           "market": ("7A", "Quantitative and Qualitative Disclosures About Market Risk"),
           "fs": ("8", "Financial Statements and Supplementary Data"),
           "controls": ("9A", "Controls and Procedures"),
           "exhibits": ("15", "Exhibits and Financial Statement Schedules")}
_QUARTERLY = {"fs": ("I", "1", "Financial Statements"),
              "mda": ("I", "2", "Management's Discussion and Analysis"),
              "market": ("I", "3", "Quantitative and Qualitative Disclosures About Market Risk"),
              "controls": ("I", "4", "Controls and Procedures"),
              "legal": ("II", "1", "Legal Proceedings"), "risk": ("II", "1A", "Risk Factors"),
              "exhibits": ("II", "6", "Exhibits")}
_BREAK = '<div style="page-break-after:always"></div>'


def paragraphs(texts) -> str:
    return "".join(f"<p>{t}</p>" for t in texts)


def row(*cells) -> str:
    return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


def note(name, title, texts, number) -> str:
    return (f'<ix:nonNumeric name="us-gaap:{name}" id="n{number}"><p><b>{title}</b></p>'
            f"{paragraphs(texts)}</ix:nonNumeric>")


def _bodies(texts, notes, exhibits) -> dict[str, str]:
    accounts = ("<table>" + row("Net sales", "$", "812", "$", "745")
                + row("Cost of sales", "", "557", "", "520") + "</table>"
                + "".join(note(name, *body, i) for i, (name, body) in enumerate(notes.items())))
    listed = "<table>" + "".join(row(*e) for e in exhibits) + "</table>"
    return {**{k: paragraphs(v) for k, v in texts.items()}, "fs": accounts, "exhibits": listed}


def annual(leave_out=(), notes=None, exhibits=None, **texts) -> str:
    """A 10-K. ``texts`` replaces a section's paragraphs, by its key; a
    section in ``leave_out`` has neither heading nor contents row."""
    texts = {"business": BUSINESS, "risk": RISK, "legal": LEGAL, "mda": MDA,
             "controls": CONTROLS, "cyber": ["Our board reviews the security of our computer "
             "systems twice a year, and an outside firm tests them each autumn for weaknesses "
             "that a thief could use against us. We haven't had a break-in that mattered."],
             "market": ["A rise of one point in interest rates would cost us nothing, since we "
             "owe nothing on the credit line, and we sell only in dollars and hold no other "
             "currency or commodity contracts of any kind."], **texts}
    bodies = _bodies(texts, notes or NOTES, exhibits or EXHIBITS)
    keys = [k for k in _TITLES if k not in leave_out]
    contents = "".join(row(f'<a href="#{k}">Item {_TITLES[k][0]}.</a>', _TITLES[k][1], i + 3)
                       for i, k in enumerate(keys))
    pages = [f"<p>FORM 10-K</p><p>Annual report of a company that doesn't exist, for the year "
             f"it made up for these tests.</p><p>TABLE OF CONTENTS</p><table>{contents}</table>"]
    pages += [f'<p id="{k}"><b>Item {_TITLES[k][0]}. {_TITLES[k][1]}</b></p>{bodies[k]}'
              for k in keys]
    return _html(pages, "Made Up Tools 2025 Form 10-K")


def quarterly(notes=None, exhibits=None, **texts) -> str:
    """A 10-Q, by the same rules."""
    texts = {"mda": MDA, "market": ["There were no material changes in our market risk since the "
             "end of last year."], "controls": CONTROLS, "legal": LEGAL,
             "risk": ["There have been no material changes to the risk factors in our annual "
             "report."], **texts}
    bodies = _bodies(texts, notes or NOTES, exhibits or EXHIBITS)
    contents = "".join(row(f'<a href="#{k}">Item {n}.</a>', title, i + 2)
                       for i, (k, (_part, n, title)) in enumerate(_QUARTERLY.items()))
    pages = [f"<p>FORM 10-Q</p><p>TABLE OF CONTENTS</p><table>{contents}</table>"]
    part = ""
    for k, (in_part, n, title) in _QUARTERLY.items():
        head = "" if in_part == part else f"<p>PART {in_part}</p>"
        part = in_part
        pages.append(f'{head}<p id="{k}"><b>Item {n}. {title}</b></p>{bodies[k]}')
    return _html(pages, "Made Up Tools Form 10-Q")


def _html(pages, foot) -> str:
    body = "".join(f"{page}<p>{foot} {i + 1}</p>{_BREAK}" for i, page in enumerate(pages))
    return ("<html><head><title>x</title></head><body><div style='display:none'><ix:header>"
            f"hidden facts</ix:header></div>{body}</body></html>")


# ------------------------------------------------------- a made-up filer, served
CIK, TICKER, COMPANY = 1234567, "MUT", "MADE UP TOOLS INC"
_KEYS = ("accessionNumber", "form", "filingDate", "reportDate", "acceptanceDateTime", "items",
         "primaryDocument", "primaryDocDescription", "size", "isXBRL", "isXBRLNumeric")
SEASON = "Spring orders came late because the northern stores opened a month after the others."


def filed(accession, form, report_date, day, document="") -> tuple:
    return (accession, form, day, report_date, f"{day}T20:00:00.000Z", "",
            document or f"{form.lower().replace('/', '')}-{report_date}.htm", form, 1000, 1, 1)


#: The index, newest first as the SEC gives it: three 10-Ks, five 10-Qs, an amendment.
INDEX = [
    filed("0001-26-000009", "10-Q", "2026-09-26", "2026-10-30"),
    filed("0001-26-000008", "4", "2026-08-01", "2026-08-03", "form4.xml"),
    filed("0001-26-000007", "10-Q", "2026-06-27", "2026-07-31"),
    filed("0001-26-000006", "10-K/A", "2025-12-31", "2026-04-20"),
    filed("0001-26-000005", "10-Q", "2026-03-28", "2026-05-01"),
    filed("0001-26-000004", "10-K", "2025-12-31", "2026-02-20"),
    filed("0001-25-000003", "10-Q", "2025-09-27", "2025-10-31"),
    filed("0001-25-000002", "10-K", "2024-12-31", "2025-02-21"),
    filed("0001-00-000001", "10-K", "1999-12-31", "2000-02-21", "annual.txt")]


def documents() -> dict[str, str]:
    """Each report's HTML, by accession number."""
    new_risk = ("A new law would tax imported steel, and our two foreign suppliers might stop "
                "shipping to us.")
    return {
        "0001-26-000009": quarterly(mda=[*MDA, SEASON, "We closed the old forge in August."]),
        "0001-26-000007": quarterly(),
        "0001-25-000003": quarterly(mda=[*MDA, SEASON]),
        "0001-26-000005": quarterly(),
        "0001-26-000004": annual(risk=[*RISK, new_risk],
                                 business=[t.replace("12%", "18%") for t in BUSINESS]),
        "0001-25-000002": annual()}


class FakeSec:
    """The SEC's side: an index and its documents, and what was asked for.
    ``FakeSec()`` in place of a ``SecClient``: ``client_factory=lambda _: sec``."""

    def __init__(self, index=INDEX, texts=None) -> None:
        self.index, self.texts = list(index), documents() if texts is None else texts
        self.asked: list[str] = []

    def tickers(self) -> dict:
        return {TICKER: (CIK, COMPANY)}

    def submissions(self, cik) -> tuple[dict, list]:
        self.asked.append("index")
        arrays = {key: [row[i] for row in self.index] for i, key in enumerate(_KEYS)}
        return {"cik": f"{cik:010d}", "name": COMPANY, "tickers": [TICKER], "exchanges": ["NYSE"],
                "entityType": "operating", "sic": "3420", "addresses": {}, "formerNames": [],
                "filings": {"recent": arrays, "files": []}}, []

    def get(self, url) -> bytes:
        accession = next(a for a in self.texts if a.replace("-", "") in url)
        self.asked.append(accession)
        return self.texts[accession].encode("utf-8")


def fetch(service, identifier=TICKER, accession="") -> list[str]:
    """Run a fetch's steps as the page's chain does; each one's note."""
    steps, notes = service.plan(identifier, accession), []
    while steps:
        result = steps.pop(0).run()
        notes.append(result.note)
        steps[:0] = result.more
    return notes
