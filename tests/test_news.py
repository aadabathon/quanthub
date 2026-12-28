"""News (S5 + N, D149), following ``data/news.py``'s validation plan.

Every article here is synthetic: Massive's articles never go into the
repository (its terms; ``data/news.py``). Replies follow Massive's
documented shape for ``/v2/reference/news``.
"""

import json
import sqlite3
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest

from desk_fixtures import NoIdeas, NoPositioning, sources_for
from quant_hub.data.company_events import (
    CATEGORIES,
    DEFAULT_CATEGORIES,
    NEWS,
    CompanyRecords,
    timeline,
)
from quant_hub.data.news import (
    Article,
    Insight,
    matches,
    select,
    symbols,
    tagged,
    words_of,
)
from quant_hub.providers.massive import MassiveError, MassiveUnreachable
from quant_hub.services.news import (
    ENTERED,
    HELD,
    NO_KEY,
    WATCHLIST,
    NewsService,
    fatal,
    held_symbols,
)
from quant_hub.storage.news_store import NewsStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store
from test_massive import Server, client

NOW = datetime(2026, 12, 3, 15, 0, tzinfo=UTC)
TODAY = date(2026, 12, 3)


def article(ident="a1", when="2026-12-02T14:30:00Z", tickers=("MSFT", "AAPL"),
            title="Microsoft expands its cloud", publisher="Example Wire",
            labels=(("MSFT", "positive", "More cloud capacity."),), **kw) -> Article:
    return Article(ident, datetime.fromisoformat(when.replace("Z", "+00:00")), publisher,
                   title, f"https://news.example.com/{ident}", kw.get("author", "A. Writer"),
                   kw.get("description", "A synthetic description."),
                   tuple(kw.get("keywords", ("cloud",))), tuple(tickers),
                   tuple(Insight(*x) for x in labels))


def row(ident="a1", when="2026-12-02T14:30:00Z", tickers=("MSFT", "AAPL"), **kw) -> dict:
    """An article as Massive sends it (its documentation's fields)."""
    base = {"id": ident, "published_utc": when, "title": f"Synthetic headline {ident}",
            "article_url": f"https://news.example.com/{ident}", "author": "A. Writer",
            "description": "A synthetic description.", "keywords": ["cloud", "AI"],
            "tickers": list(tickers), "image_url": "https://img.example.com/x.jpg",
            "amp_url": "https://amp.example.com/x",
            "publisher": {"name": "Example Wire", "homepage_url": "https://example.com/",
                          "logo_url": "https://example.com/logo.png",
                          "favicon_url": "https://example.com/favicon.ico"},
            "insights": [{"ticker": tickers[0], "sentiment": "positive",
                          "sentiment_reasoning": "Synthetic reasoning."}]}
    base.update(kw)
    return base


# ----------------------------------------------------------------- reading
def test_a_page_reads_every_field_but_the_images():
    server = Server((200, {"status": "OK", "results": [
        row(), row("a2", tickers=("AAPL",), insights=None, keywords=None, author=None),
        row("bad1", title=""), row("bad2", published_utc="yesterday"), row("bad3", id=None),
        "not a row"], "next_url": "https://api.massive.com/v2/reference/news?cursor=abc"}))
    articles, next_url = client(server).news(
        "MSFT", datetime(2026, 9, 4, tzinfo=UTC), datetime(2026, 12, 4, tzinfo=UTC))
    url = server.requests[0].full_url
    assert "/v2/reference/news?" in url and "ticker=MSFT" in url and "limit=1000" in url
    assert "published_utc.gte=2026-09-04T00%3A00%3A00Z" in url and "order=desc" in url
    assert "published_utc.lt=2026-12-04T00%3A00%3A00Z" in url
    assert "apiKey" not in url                          # the key travels in a header
    first, second = articles
    assert (first.id, first.publisher, first.tickers, first.keywords) == (
        "a1", "Example Wire", ("MSFT", "AAPL"), ("cloud", "AI"))
    assert first.published == datetime(2026, 12, 2, 14, 30, tzinfo=UTC)
    assert first.insights == (Insight("MSFT", "positive", "Synthetic reasoning."),)
    assert (second.author, second.keywords, second.insights) == ("", (), ())
    assert next_url.endswith("cursor=abc")
    more = Server((200, {"status": "OK", "results": []}))
    assert client(more).news("MSFT", url=next_url) == ([], None)
    with pytest.raises(MassiveError, match="outside"):
        client(Server()).news("MSFT", url="https://elsewhere.example.com/next")


# ---------------------------------------------------------- about and filters
def test_about_it_is_listed_first():
    a = article(tickers=("MSFT", "AAPL", "JPM"))
    assert a.about("msft") and not a.about("AAPL")
    assert tagged(a, ["AAPL", "KO"], about_only=True) == ()
    assert tagged(a, ["AAPL", "MSFT"], about_only=False) == ("MSFT", "AAPL")
    assert a.label("MSFT") == "positive" and a.label("AAPL") == ""
    assert article(author="Not Specified").byline == "" and a.byline == "A. Writer"


def test_words_start_a_word_in_the_title_description_or_keywords():
    a = article(title="Chips and the cloud", description="Said nothing new.",
                keywords=("data centers",))
    assert matches(a, words_of("CHIP cloud"))                    # any case, word starts
    assert matches(a, words_of("data"))                          # a keyword
    assert not matches(a, words_of("ai"))                        # not inside "said"
    assert not matches(a, words_of("cloud gaming"))              # every word must appear
    assert words_of("  ") == []


def test_select_filters_by_ticker_publisher_and_window_newest_first():
    a = article("a", "2026-12-01T10:00:00Z")
    b = article("b", "2026-12-02T10:00:00Z", tickers=("AAPL", "MSFT"), publisher="Other")
    c = article("c", "2026-11-01T10:00:00Z")
    since = datetime(2026, 11, 26, tzinfo=UTC)
    assert [x.id for x in select([a, b, c, a], ["MSFT"], True, since=since)] == ["a"]
    assert [x.id for x in select([a, b, c], ["MSFT"], False, since=since)] == ["b", "a"]
    assert [x.id for x in select([a, b, c], ["MSFT"], False, publishers=["Other"])] == ["b"]
    until = datetime(2026, 12, 2, tzinfo=UTC)
    assert [x.id for x in select([a, b, c], ["MSFT", "AAPL"], True, until=until)] == ["a", "c"]
    assert symbols(["msft", "BRK.B", "0000789019", "MSFT 261218C00400000", "MSFT"]) == [
        "MSFT", "BRK.B"]


# ------------------------------------------------------------------- store
def test_an_article_is_stored_once_and_a_refetch_replaces_it(tmp_path):
    store = NewsStore(tmp_path / "s.db")
    shared = article(tickers=("MSFT", "AAPL"),
                     labels=(("MSFT", "positive", "Up."), ("AAPL", "neutral", "Flat."),
                             ("KO", "neutral", "Untagged.")))
    assert store.save([shared, shared], NOW) == 1
    assert store.save([shared], NOW) == 0                         # fetched again for AAPL
    assert store.count() == 1
    (read,) = store.articles(["AAPL"])
    assert read == shared                                        # whole, labels in order
    assert store.articles(["AAPL"], about_only=True) == []
    assert store.articles(["KO"]) == [shared]                    # labelled, not tagged
    revised = article(labels=(("MSFT", "negative", "Revised."),))
    store.save([revised], NOW)
    assert store.articles(["MSFT"])[0].label("MSFT") == "negative"
    assert store.articles(["MSFT"], since=datetime(2026, 12, 3, tzinfo=UTC)) == []
    store.record_fetch("MSFT", date(2026, 9, 4), datetime(2026, 12, 2, 14, 30, tzinfo=UTC), NOW)
    store.record_fetch("MSFT", date(2026, 11, 1), None, NOW)
    held = store.coverage("MSFT")
    assert (held.covers_from, held.newest) == (date(2026, 9, 4),
                                               datetime(2026, 12, 2, 14, 30, tzinfo=UTC))
    assert store.coverage("AAPL") is None
    store.close()


def test_version_20_gains_the_news_tables_shaped_like_a_new_files(tmp_path):
    from test_schema import clock, seeded_store
    from test_schema import rows as sql_rows
    old, new = tmp_path / "old.db", tmp_path / "new.db"
    seeded_store(old, version=20)
    result = prepare_store(old, clock)
    assert (result.migrated_from, result.version) == (20, SCHEMA_VERSION)
    assert result.backup.is_file()
    prepare_store(new, clock)
    NewsStore(new).close()
    sql = "SELECT type, name, sql FROM sqlite_master WHERE name LIKE 'news%' ORDER BY name"
    shapes = [sql_rows(p, sql) for p in (old, new)]
    assert shapes[0] == shapes[1] and len(shapes[0]) == 4


# ----------------------------------------------------------------- service
class FakeNews:
    """Massive's news, pages from a list; records what was asked."""

    def __init__(self, pages=None, fail=None):
        self.pages, self.asked, self.fail = pages or {}, [], fail

    def news(self, ticker, since=None, until=None, url=None):
        self.asked.append((ticker, since, until, url))
        if self.fail is not None and ticker in self.fail:
            raise self.fail[ticker]
        key = url or (ticker, until is not None)
        articles, next_url = self.pages.get(key, ([], None))
        return list(articles), next_url


def run(steps):
    """Run a plan as the page's chain would: each step, then what it found."""
    notes, queue = [], list(steps)
    while queue:
        result = queue.pop(0).run()
        notes.append(result.note)
        queue[:0] = list(result.more)
    return notes


@pytest.fixture
def store(tmp_path):
    opened = NewsStore(tmp_path / "s.db")
    yield opened
    opened.close()


def service(store, fake=None, watchlist=(), held=()):
    return NewsService(store, fake, watchlist=lambda: list(watchlist),
                       held=lambda: list(held), now=lambda: NOW)


def test_a_first_fetch_reaches_90_days_in_pages_then_asks_from_the_newest(store):
    page_two = "https://api.massive.com/v2/reference/news?cursor=2"
    fake = FakeNews({("MSFT", False): ([article("n1", "2026-12-02T14:30:00Z"),
                                        article("n2", "2026-11-20T09:00:00Z")], page_two),
                     page_two: ([article("n3", "2026-09-10T12:00:00Z")], None)})
    news = service(store, fake)
    steps = news.plan(["msft", "0000789019"])               # a CIK isn't a ticker
    assert [(s.label, s.spacing_s) for s in steps] == [("MSFT's news", 12.5)]
    assert run(steps) == ["MSFT: page 1, 2 articles",
                          "MSFT: 3 new articles since 2026-09-04"]
    assert fake.asked[0][1] == datetime(2026, 9, 4, tzinfo=UTC) and fake.asked[1][3] == page_two
    held = store.coverage("MSFT")
    assert (held.covers_from, held.newest) == (date(2026, 9, 4),
                                               datetime(2026, 12, 2, 14, 30, tzinfo=UTC))
    fake.asked.clear()
    fake.pages = {}                                          # nothing new since
    assert run(news.plan(["MSFT"])) == ["MSFT: 0 new articles since 2026-12-01"]
    assert fake.asked[0][1] == datetime(2026, 12, 1, 14, 30, tzinfo=UTC)   # less a day
    fake.asked.clear()
    run(news.plan(["MSFT"], two_years=True))                # and the older part
    assert [(a[1], a[2]) for a in fake.asked] == [
        (datetime(2026, 12, 1, 14, 30, tzinfo=UTC), None),
        (datetime(2024, 12, 3, tzinfo=UTC), datetime(2026, 9, 4, tzinfo=UTC))]
    assert store.coverage("MSFT").covers_from == date(2024, 12, 3)


def test_an_empty_watchlist_reads_as_on_events(store):
    # G5b item 11: one wording for News and Events.
    with pytest.raises(ValueError) as raised:
        service(store).names([], WATCHLIST)
    assert str(raised.value) == "the Markets watchlist is empty: add symbols on Markets"


def test_the_view_reads_the_store_with_its_filters_and_names_whats_missing(store):
    store.save([article("m1", "2026-12-02T14:30:00Z"),
                article("m2", "2026-12-01T13:00:00Z", tickers=("AAPL", "MSFT"),
                        publisher="Other", title="Apple and Microsoft"),
                article("m3", "2026-11-01T13:00:00Z")], NOW)
    store.record_fetch("MSFT", date(2026, 11, 28), None, NOW)
    news = service(store, None, watchlist=["msft", "AAPL", "^VIX"])
    view = news.load(["MSFT"], days=7)
    assert [a.id for a in view.articles] == ["m1"] and view.about_only
    assert view.gaps == ("MSFT: stored from 2026-11-28: Fetch 2 years reaches further",)
    mentions = news.load(["MSFT"], days=7, about_only=False)
    assert [a.id for a in mentions.articles] == ["m1", "m2"]
    assert mentions.publishers == ("Example Wire", "Other")
    assert [a.id for a in news.load(["MSFT"], 7, False, excluded=["Other"]).articles] == ["m1"]
    assert [a.id for a in news.load(["MSFT"], 7, False, words="apple").articles] == ["m2"]
    assert [a.id for a in news.load(["MSFT"], 7, False, until=date(2026, 12, 1)).articles] == [
        "m2"]
    watch = news.load(scope=WATCHLIST, about_only=False)
    assert watch.tickers == ("MSFT", "AAPL") and watch.skipped == ("^VIX",)
    assert watch.gaps[1] == "AAPL: no news stored: Fetch (needs [massive] key)"
    with pytest.raises(ValueError, match="enter a ticker"):
        news.load(["0000789019"])
    with pytest.raises(ValueError, match="no tickers"):
        service(store).load(scope=HELD)
    with pytest.raises(ValueError, match=r"\[massive\] key"):
        news.plan(["MSFT"])
    assert NO_KEY.startswith("fetching news needs") and ENTERED == "entered"


def test_the_daily_run_fetches_held_names_and_notes_failures(store):
    fake = FakeNews({("MSFT", False): ([article("d1")], None)},
                    fail={"AAPL": MassiveError("Massive returned HTTP 404 for AAPL", 404)})
    notes = service(store, fake).refresh(["MSFT", "AAPL", "MSFT 261218C00400000"])
    assert notes == ["news: 1 new articles for 1 of 2 names",
                     "news failed for AAPL (Massive returned HTTP 404 for AAPL)"]
    assert store.coverage("MSFT") is not None and store.coverage("AAPL") is None
    down = FakeNews(fail={"MSFT": MassiveUnreachable("couldn't reach Massive: offline")})
    assert service(store, down).refresh(["MSFT", "AAPL"]) == [
        "news: 0 new articles, then couldn't reach Massive: offline"]
    assert len(down.asked) == 1                              # offline: no more asks
    assert service(store).refresh(["MSFT"]) == ["news: skipped, no [massive] key"]
    assert held_symbols(lambda: SimpleNamespace(book=SimpleNamespace(
        holdings=(SimpleNamespace(symbol="MSFT"),)))) == ["MSFT"]
    assert held_symbols(lambda: (_ for _ in ()).throw(LookupError("no snapshot"))) == []
    assert fatal(MassiveUnreachable("x")) and fatal(MassiveError("x", 401))
    assert not fatal(MassiveError("x", 404)) and not fatal(ValueError("x"))


def test_the_snapshot_run_fetches_after_the_snapshot_unless_told_not_to(monkeypatch, capsys):
    from quant_hub import snapshot as cli
    asked = []

    class Desk:
        runs = []

        def resolve(self):
            return SimpleNamespace(stored=0, pending=(), unresolvable=0)

        def take(self, source):
            book = SimpleNamespace(holdings=(), unpriced=())
            snap = SimpleNamespace(book=book, voices=(), as_of=TODAY, sha256="0" * 64)
            return SimpleNamespace(snapshot=snap, id=7, silent=(), path=None)

        def snapshot(self, snapshot_id=None):
            return SimpleNamespace(book=SimpleNamespace(
                holdings=(SimpleNamespace(symbol="MSFT"), SimpleNamespace(symbol="KO"))))

        def record_run(self, run):
            self.runs.append(run)

    class News:
        def refresh(self, tickers):
            asked.append(list(tickers))
            return ["news: 3 new articles for 2 of 2 names"]

    class Core:
        config = type("Config", (), {"ibkr_enabled": False, "massive_key": ""})()
        market_service = sources_for(config)
        desk, news, ideas, positioning = Desk(), News(), NoIdeas(), NoPositioning()

        def shutdown(self):
            pass
    monkeypatch.setattr(cli, "build_core", Core)
    assert cli.main(["--no-backup"]) == 0
    assert asked == [["MSFT", "KO"]]
    assert "news: 3 new articles for 2 of 2 names" in Core.desk.runs[-1].notes
    assert cli.main(["--no-backup", "--no-news"]) == 0 and len(asked) == 1


# --------------------------------------------------------------------- EVT
def test_evt_shows_news_about_the_company_only_when_asked():
    records = CompanyRecords("MSFT", 789019, news=(
        article("e1", "2026-12-02T14:30:00Z"),
        article("e2", "2026-12-02T15:00:00Z", tickers=("AAPL", "MSFT"))))
    assert NEWS in CATEGORIES and NEWS not in DEFAULT_CATEGORIES
    assert timeline([records], TODAY, 90, 30) == []
    (row,) = timeline([records], TODAY, 90, 30, news=True)
    assert (row.category, row.what, row.detail) == (
        NEWS, "Microsoft expands its cloud", "Example Wire · Massive: positive")
    assert (row.time, row.session, row.link) == ("09:30", "during the session",
                                                 "https://news.example.com/e1")


def test_evt_service_reads_news_and_fetches_it(tmp_path):
    from quant_hub.storage.corporate_store import CorporateStore
    from quant_hub.storage.fundamentals_store import FundamentalsStore
    from quant_hub.storage.insider_store import InsiderStore
    from quant_hub.storage.market_store import MarketStore
    from test_company_events import events_service, seed
    db = tmp_path / "e.db"
    prepare_store(db)
    opened = SimpleNamespace(fundamentals=FundamentalsStore(db), insiders=InsiderStore(db),
                             corporate=CorporateStore(db), market=MarketStore(db))
    opened.fundamentals.save_tickers({"MSFT": (789019, "MICROSOFT CORP")}, NOW)
    seed(opened)
    news_store = NewsStore(db)
    news_store.save([article("v1", "2026-12-02T14:30:00Z")], NOW)
    evt = events_service(opened)
    evt._news = service(news_store, None)
    view = evt.load(["MSFT", "AAPL"], 90, 30)
    assert any(e.kind == "news" for e in view.events)
    assert "no news stored: Fetch (needs [massive] key)" in view.companies[0].gaps
    evt._news = service(news_store, FakeNews())
    evt._corporate = SimpleNamespace(has_key=True, stored=evt._corporate.stored)
    labels = [s.label for s in evt.plan(["MSFT"])]
    assert labels[-1] == "MSFT's news"
    for s in (*vars(opened).values(), news_store):
        s.close()


# ----------------------------------------------------------------- command
def test_the_command_prints_text_and_json(store, monkeypatch, capsys):
    from quant_hub import news as cli
    store.save([article("c1", "2026-12-02T14:30:00Z")], NOW)
    news = service(store, None, held=["MSFT"])
    view = news.load(["MSFT"], 7)
    text = cli.text(view)
    assert text.splitlines()[0] == "News about MSFT, Nov 26 to Dec 3 (1 article)"
    assert "2026-12-02 Wed 09:30 during the session  MSFT  Example Wire: Microsoft expands " \
           "its cloud  [Massive: MSFT positive]" in text
    doc = json.loads(json.dumps(cli.to_dict(view)))
    assert doc["articles"][0]["massive_labels"] == [
        {"ticker": "MSFT", "sentiment": "positive", "reasoning": "More cloud capacity."}]
    assert doc["articles"][0]["new_york"] == "2026-12-02 09:30"
    core = SimpleNamespace(news=news, shutdown=lambda: None)
    monkeypatch.setattr(cli, "build_core", lambda: core)
    assert cli.main(["--held", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["scope"] == HELD
    assert cli.main(["0000789019"]) == 1
    assert "nothing to show: enter a ticker" in capsys.readouterr().err


# -------------------------------------------------------------------- page
@pytest.fixture
def news_app(tmp_path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from quant_hub.app import create_app
    from quant_hub.config import AppConfig
    db = tmp_path / "market_data.db"
    prepare_store(db)
    seeded = NewsStore(db)
    recent = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=3)
    seeded.save([article("p1", recent.strftime("%Y-%m-%dT%H:%M:%SZ")),
                 article("p2", (recent - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                         publisher="Other", title="A second synthetic headline",
                         labels=(("MSFT", "negative", "Synthetic worry."),))], NOW)
    seeded.close()
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    yield app, window
    from test_gui_smoke import _close
    _close(app, window)


def test_n_shows_the_articles_the_reader_and_opens_one(news_app):
    from test_gui_smoke import wait_for
    app, window = news_app
    page = window.show_page("News")
    page._tickers.set_text("MSFT")
    page.show()
    wait_for(app, lambda: page.view is not None)
    rows = page.table_rows()
    assert [r[2:6] for r in rows] == [
        ["MSFT", "Example Wire", "Microsoft expands its cloud", "positive"],
        ["MSFT", "Other", "A second synthetic headline", "negative"]]
    assert "More cloud capacity." in page.reader_text()
    assert "MSFT: no news stored: Fetch" in page.stored_text()
    opened = []
    page._open_url = opened.append
    page._table.cellDoubleClicked.emit(1, 0)
    assert opened == ["https://news.example.com/p2"]
    page.set_excluded(["Other"])
    wait_for(app, lambda: len(page.table_rows()) == 1)
    window._top.search._commands["N: go to News"]()
    assert window._active == "News"


def test_the_store_file_is_sqlite(tmp_path):
    """The news tables live in the one store file, as every store's do."""
    NewsStore(tmp_path / "x.db").close()
    with sqlite3.connect(tmp_path / "x.db") as conn:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
    assert {"news_articles", "news_tickers", "news_fetches"} <= names
