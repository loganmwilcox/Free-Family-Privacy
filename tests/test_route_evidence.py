"""Recompute the brief's scope matrix. No contact or fixture qualifies a removal."""

from dataclasses import replace
from email import message_from_bytes, policy

from app import autopilot, courier, registry, routes
from app.crypto import unseal
from tests import test_autopilot as mail

house, server = mail.house, mail.server
CANDIDATES = {
    "filed": {
        "truepeoplesearch",
        "peoplefinders",
        "familytreenow",
        "beenverified",
        "whitepages",
        "mylife",
    },
    "corroborated": {"spokeo", "optery-21436"},
    "listed": {"fastpeoplesearch", "usphonebook", "thatsthem"},
}
NO_MATCH = {"optery-21234", "optery-21212", "clustrmaps", "optery-21224"}
OBSERVED = {"intelius", "optery-22236", "optery-21374"}


def candidates():
    by_site = {}
    for site in routes.guided():
        bid = site["id"]
        if not site["priority"] or bid in OBSERVED:
            continue
        group = {bid, *site["covers"]}
        matches = [r for r in routes.book().values() if bid in r.brokers]
        if bid in NO_MATCH:
            assert not matches
        elif bid == "optery-21237":
            assert set(matches[0].brokers) - group == {"delistd-mississippi-tornado-alley-llc"}
            assert not any(r.covers_target(bid, group) for r in matches)
        else:
            (route,) = [r for r in matches if r.covers_target(bid, group)]
            assert route.brokers == (bid,)
            by_site[bid] = route
    return by_site


def test_route_evidence_scope_matrix():
    found = candidates()
    assert len(found) == 11
    assert {k: {b for b, r in found.items() if r.group == k} for k in CANDIDATES} == CANDIDATES
    assert "radaris" in registry.HOLDS
    assert all("radaris" not in r.brokers for r in routes.book().values())
    assert {r["id"] for r in routes.guided() if r["priority"]} == (
        OBSERVED | set(found) | NO_MATCH | {"optery-21237"}
    )


def test_eleven_individual_letters_and_out_of_order_replies(db, house, adult, server, monkeypatch):
    # Retain the scopes and evidence classes, replace every destination before approval.
    book = {r.id: replace(r, mailbox=f"privacy@{bid}.test") for bid, r in candidates().items()}
    monkeypatch.setattr(routes, "book", lambda: book)
    mail.connect(db, house.id)
    mail.approve(db, adult, house, groups=list(routes.DEFAULT_GROUPS), warmup=False)
    for _ in book:
        mail.ready(db, house.id)
        assert courier.send_one(house.id)
    assert len(server.sent) == 11
    assert {str(message_from_bytes(raw, policy=policy.default)["To"]) for raw in server.sent} == {
        r.mailbox for r in book.values()
    }
    rows = mail.requests(db, state="sent")
    assert len(rows) == 11
    cases = [
        ("We received your request.", "acknowledged", None),
        ("Please complete the online form on our website.", "needs_you", "web_form"),
        ("Your request was denied.", "denied", "appeal"),
        ("We have removed one listing. Other listings remain visible.", "needs_you", "partial"),
        ("Your listing has been suppressed.", "done", None),
    ]
    # A directory listing cannot establish what the real recipient accepts.
    # Repeat the identical labeled corpus for every synthetic correspondent,
    # then deliver one of the five base cases per request over IMAP below.
    for row in rows:
        for text, label, _ in cases + [
            ("We have removed a different product.", "needs_you", None),
            ("We have partially removed your information.", "needs_you", None),
            (
                "We have removed your record but still need you to use our online portal.",
                "needs_you",
                None,
            ),
            ("No matching records were found.", "no_record", None),
        ]:
            result = courier.inspect_reply(
                mail.reply(row, text, sender=book[row.route_id].mailbox), known={row.id}
            )
            assert result["ref"] == row.id and result["category"] == label, text
    expected = {}
    for i, row in enumerate(reversed(rows)):
        text, state, action = cases[i % len(cases)]
        server.receive(mail.reply(row, text, sender=book[row.route_id].mailbox))
        expected[row.id] = (state, action)
    assert courier.poll(house.id) == len(rows)
    for row in mail.requests(db):
        details = unseal(row.encrypted, row.context)
        assert details["brokers"] == list(book[row.route_id].brokers)
        assert (row.state, details["reply"].get("action_type")) == expected[row.id]
    assert autopilot.counts(db, house.id)["settled"] == 2


def test_shared_mail_claim_requires_product_evidence(db, house, adult, monkeypatch):
    shared = routes.Route(
        "shared", "privacy@shared.test", "filed", ("spokeo", "optery-21232"), ("A", "B"), 0, (1,)
    )
    monkeypatch.setattr(routes, "book", lambda: {shared.id: shared})
    mail.connect(db, house.id)
    mail.approve(db, adult, house)
    assert courier.send_one(house.id, transport=lambda *_: None)
    (row,) = mail.requests(db)
    autopilot.note_reply(db, row, "done", "shared.test", row.sent_at)
    assert row.state == "needs_you"
    assert unseal(row.encrypted, row.context)["reply"]["action_type"] == "scope_review"
    autopilot.note_reply(db, row, "acknowledged", "shared.test", row.sent_at + 1)
    assert unseal(row.encrypted, row.context)["reply"]["action_type"] == "scope_review"
    autopilot.note_reply(db, row, "no_record", "shared.test", row.sent_at + 2)
    assert row.state == "needs_you"
    assert autopilot.counts(db, house.id)["settled"] == 0
