import re

from app import operations as ops
from app import routes
from app.registry import _read, load_catalog


def test_route_book_only_holds_role_mailboxes_with_evidence():
    book = routes.book()
    summary = routes.summary()
    assert summary["routes"]["filed"] == 493
    assert summary["brokers_by_mail"] >= 1100
    assert summary["brokers_reachable"] >= 1300
    assert len({r.mailbox for r in book.values()}) == len(book)
    filed = {row["mailbox"] for row in _read("ca-contacts.jsonl")}
    records = {r["id"]: r for r in load_catalog()}
    for route in book.values():
        assert re.fullmatch(r"[a-z0-9_.+-]+@[a-z0-9.-]+\.[a-z]{2,}", route.mailbox)
        assert not route.mailbox.endswith(("@gmail.com", "@yahoo.com", ".test"))
        assert route.brokers and route.names
        if route.group == "filed":
            assert route.mailbox in filed and route.filings
        else:
            # Without a filing, the mailbox must sit on the broker's own domain.
            assert any(routes._related(route.mailbox, records[b]["domains"]) for b in route.brokers)


def test_each_broker_has_one_group_and_filed_contact_wins():
    beenverified = [r for r in routes.book().values() if "beenverified" in r.brokers]
    assert [(r.group, r.mailbox) for r in beenverified] == [("filed", "privacy@beenverified.com")]
    shared = next(r for r in routes.book().values() if r.mailbox == "usprivacy@equifax.com")
    assert len(shared.brokers) >= 3


def test_local_overlay_cannot_add_a_recipient(tmp_path, monkeypatch):
    from app.config import settings
    from app.registry import _configured

    path = tmp_path / "catalog.csv"
    path.write_text("Broker,Website\nPlanted Broker,https://planted.example.com\n")
    monkeypatch.setattr(settings, "catalog_file", str(path))
    _configured.cache_clear()
    routes.book.cache_clear()
    try:
        assert not any("Planted Broker" in r.names for r in routes.book().values())
    finally:
        monkeypatch.undo()
        _configured.cache_clear()
        routes.book.cache_clear()


def test_guided_links_are_https_and_not_already_mailed():
    sites = routes.guided()
    assert [s["priority"] for s in sites] == sorted((s["priority"] for s in sites), reverse=True)
    assert len({s["id"] for s in sites}) == len(sites)
    mailed = {b for r in routes.book().values() for b in r.brokers}
    for site in sites:
        assert site["url"].startswith("https://")
        assert site["priority"] or site["id"] not in mailed


def test_catalog_exposes_route_flags():
    ops.catalog.cache_clear()
    rows = {b["id"]: b for b in ops.catalog(False)[1]}
    assert rows["beenverified"]["autopilot"] and rows["intelius"]["guided"]


def test_guided_steps_are_bounded_hints_and_never_release_quarantined_sites():
    sites = {site["id"]: site for site in routes.guided()}
    assert "radaris" not in sites
    assert sites["whitepages"]["requirements"] == ["listing_url", "phone_call"]
    assert sites["intelius"]["requirements"] == ["email"]
    for site in sites.values():
        assert set(site["requirements"]) <= {
            "listing_url",
            "email",
            "phone_call",
            "email_confirm",
            "record",
            "phone",
            "address",
        }
        assert site["dark_patterns"] and all(len(text) <= 120 for text in site["dark_patterns"])
