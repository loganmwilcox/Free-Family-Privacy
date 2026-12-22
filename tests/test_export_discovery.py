"""Untrusted local evidence never grants access or constitutes a public check."""

import json
import secrets
import socket
from datetime import date

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select, update

from app import auth, cases, discovery, identity, registry, scheduler
from app import operations as ops
from app.autopilot import Outreach
from app.config import settings
from app.db import Audit, now
from app.models import BrowserWork, Job, Task
from app.workflows import assisted, exports
from app.workflows.store import File, Submission

REFERENCE = "https://www.spokeo.com/sample/fictional"
ROW = dict(url=REFERENCE, name="Taylor Example", email="taylor@example.test", birth_year="1987")
FIELDS = [dict(kind=k, value=v, discover=True) for k, v in ROW.items() if k != "url"] + [
    dict(kind="previous_name", value="Taylor Earlier", to_year=2018, discover=True),
    dict(kind="address", value="1 Former Street", to_year=2018, discover=True),
    dict(kind="phone", value="2025550187", discover=True),
]
HEADER = "Listing URL,Full Name,Email,Address,Year\n"
LINE = REFERENCE + ",Taylor Earlier,taylor@example.test,1 Former Street,2017\n"
PERSON = {
    "@type": "Person",
    "name": ROW["name"],
    "url": REFERENCE,
    "email": ROW["email"],
    "telephone": "202-555-0187",
}


@pytest.fixture()
def subject(db, adult, profile, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("Offline import attempted a network connection")

    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    identity.save_profile(db, adult, profile, {"identifiers": FIELDS})
    db.commit()
    return dict(
        profile_id=profile.id,
        broker_id="spokeo",
        policy_version=profile.policy_version,
        authorized=True,
        format="csv",
        evidence=HEADER + LINE,
    )


def analyze(db, adult, subject, **overrides):
    return discovery.import_evidence(discovery.Export(**(subject | overrides)), adult, db)


def item_list(*items):
    return json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "ItemList",
            "numberOfItems": len(items),
            "itemListElement": list(items),
        }
    )


def test_csv_deduplicates_minimizes_and_does_not_authorize(db, subject, profile, adult):
    bystander = "https://spokeo.com/other-person,Unrelated Bystander,other@example.test,,2016\n"
    result = analyze(db, adult, subject, evidence=HEADER + LINE * 2 + bystander)
    assert result["outcome"] == "candidate"
    assert result["confidence"] == "high"
    case = db.scalar(select(cases.Case))
    assert case.exposure == "possible" and case.verification == "limited"
    state = cases.case_states(db, profile)[0]
    assert state["urls"] == [] and state["last_valid_at"] is None
    assert state["assessment"]["method"] == "offline_csv"
    leads = state["assessment"]["candidates"]
    assert len(leads) == 1 and leads[0]["url"] == REFERENCE
    assert "historical_address" in leads[0]["signals"]
    assert "marked_submitted" not in state["actions"] and not state["preview"]
    assert not db.scalar(select(Outreach))
    assert not db.scalar(select(Submission))
    assert REFERENCE not in case.payload
    assert REFERENCE not in json.dumps(cases.case_states(db, profile, redacted=True))
    for secret in ("other-person", "Bystander", "@example.test", "1 Former Street", "Taylor"):
        assert secret not in json.dumps([result, state, File.load(case).data])
        assert all(secret not in str(row) for row in db.execute(Audit.__table__.select()))
    assert db.scalar(select(Task).filter_by(kind="check_review", case_id=case.id))
    assert db.scalar(select(Job).filter_by(kind="manual_review", broker_id=case.broker_id))
    cases.purge(db, profile, now() + 1)
    assert REFERENCE not in json.dumps(cases.case_states(db, profile))


def test_structured_person_and_list_normalize_independently(db, subject, profile, adult):
    person = dict(PERSON, **{"@context": "https://schema.org"})
    assert (
        analyze(db, adult, subject, format="jsonld", evidence=json.dumps(person))["outcome"]
        == "candidate"
    )
    second = dict(PERSON, url=REFERENCE + "-2")
    result = analyze(db, adult, subject, format="jsonld", evidence=item_list(PERSON, second))
    assert result["outcome"] == "candidate"
    assert len(cases.case_states(db, profile)[0]["assessment"]["candidates"]) == 2
    assert len(db.scalars(select(Task).filter_by(completed_at=None)).all()) == 1
    weak = dict(PERSON, email="", address="1 Former Street")
    for evidence in (
        item_list(weak),
        item_list(PERSON, dict(PERSON, email="conflict@example.test")),
        item_list(dict(PERSON, email=""), dict(PERSON, telephone="", url=REFERENCE + "-2")),
    ):
        result = analyze(db, adult, subject, format="jsonld", evidence=evidence)
        assert result["outcome"] == "ambiguous"
        assert not cases.case_states(db, profile)[0]["assessment"]["candidates"]


@pytest.mark.parametrize(
    "evidence",
    [
        HEADER,
        HEADER + LINE * 21,
        HEADER + LINE.replace("spokeo.com", "spokeo.com.evil.test"),
        HEADER + LINE.replace("https://www.spokeo.com", "https://127.0.0.1"),
        HEADER + LINE.replace(REFERENCE, REFERENCE + "?next=https://evil.test"),
        HEADER + LINE.replace(REFERENCE, "https://www.spokeo.com//evil.test"),
        HEADER + LINE.replace(REFERENCE, "https://www.spokeo.com/redirect/another-site"),
        HEADER + LINE.replace(REFERENCE, "https://www.spokeo.com/verify/opaque-token"),
        HEADER + LINE.replace(REFERENCE, REFERENCE + "/%2E%2e"),
        HEADER + LINE.replace(REFERENCE, "https://www.spokeo.com/"),
        HEADER + LINE.replace("Earlier", "<script>"),
        HEADER + LINE.replace("Earlier", "Earlier\x00"),
        HEADER + LINE.replace("2017", "3017"),
        "name,url,url\n" + LINE,
        HEADER.replace("Year", "submit") + LINE,
        '{"@type":"ItemList","numberOfItems":0,"itemListElement":[]}',
        item_list(PERSON).replace("https://schema.org", "https://127.0.0.1"),
        item_list(PERSON).replace('"numberOfItems": 1', '"numberOfItems": 2'),
        item_list(PERSON).replace('"numberOfItems": 1', '"numberOfItems": 0,"numberOfItems": 1'),
        item_list(dict(PERSON, redirect="https://spokeo.com/path")),
        item_list(dict(PERSON, **{"@context": "https://evil.test"})),
        item_list(dict(PERSON, name=["Taylor Example"])),
        item_list(dict(PERSON, birthDate="1987-01-01")),
        item_list(dict(PERSON, telephone="01")),
        item_list(dict(PERSON, email="@example.test")),
        "{" + "[" * 2000,
        "[" * 2000 + "]" * 2000,
    ],
)
def test_format_drift_or_unsafe_reference_is_inconclusive(db, subject, adult, evidence):
    result = analyze(
        db,
        adult,
        subject,
        format="jsonld" if evidence.startswith(("{", "[")) else "csv",
        evidence=evidence,
    )
    assert result["outcome"] == "technical_failure" and result["confidence"] == "unknown"
    assert "Taylor" not in str(result) and REFERENCE not in str(result)
    case = db.scalar(select(cases.Case))
    assert case.exposure == "unknown" and case.verification == "limited"
    assert case.health == "failed"
    assert not File.load(case).data["urls"]


def test_evidence_cannot_advance_absence_change_sightings_or_reopen_claims(
    db, subject, profile, adult
):
    at = now() - 20 * ops.DAY
    case = cases.record(db, profile, "spokeo", ROW, at)
    for action in ("marked_submitted", "marked_confirmed"):
        cases.advance(db, profile, case.id, action, {}, at)
    file = File.load(case)
    file.data.update(cleared=at + 14 * ops.DAY, checks={"first": at})
    file.save(db, "assisted_check", at + 14 * ops.DAY)
    result = analyze(db, adult, subject, format="jsonld", evidence=item_list())
    assert result["outcome"] == "empty_export" and not File.load(case).data.get("checks")
    result = analyze(db, adult, subject)
    assert result["outcome"] == "possible_return"
    assert case.progress == "completed" and case.response == "suppression_confirmed"
    assert case.exposure == "confirmed" and case.verification == "limited"
    data = File.load(case).data
    assert data["last_valid_at"] == at and data["observed_urls"] == {REFERENCE: at}
    assert data["cleared"] == at + 14 * ops.DAY
    assert "observation_policy" not in data
    assert not db.scalar(select(Task).filter_by(kind="returned"))
    cases.record(db, profile, "spokeo", ROW, now())
    assert case.exposure == "reappeared" and case.progress == "manual"


def test_discovery_permissions_and_scope(db, subject, profile, adult):
    for update_ in ({"authorized": 1}, {"evidence": "a" * 65537}, {"verified": True}):
        with pytest.raises(ValidationError):
            analyze(db, adult, subject, **update_)
    with pytest.raises(HTTPException):
        analyze(db, adult, subject, authorized=False)
    other = auth.create_user(db, "other", secrets.token_urlsafe(24), admin=True)
    db.add(identity.Delegation(profile_id=profile.id, user_id=other.id))
    db.commit()
    with pytest.raises(HTTPException):
        analyze(db, other, subject)
    for bid in ("demo-atlas", "radaris", "truepeoplesearch", "happierleads"):
        with pytest.raises(HTTPException):
            analyze(db, adult, subject, broker_id=bid)
    system = ops.installation(db)
    for item, key, blocked in (
        (system, "stopped", True),
        (system, "paused", '["spokeo"]'),
        (profile, "suspended", True),
        (profile, "authorized", False),
    ):
        original = getattr(item, key)
        setattr(item, key, blocked)
        db.commit()
        with pytest.raises(HTTPException):
            analyze(db, adult, subject)
        setattr(item, key, original)
        db.commit()
    fields = [dict(f, discover=False) if f["kind"] == "email" else f for f in FIELDS]
    identity.save_profile(db, adult, profile, {"identifiers": fields})
    db.commit()
    with pytest.raises(HTTPException):
        analyze(db, adult, subject)
    assert not db.scalar(select(cases.Case))
    result = analyze(db, adult, subject, policy_version=profile.policy_version)
    assert result["outcome"] == "ambiguous"


def test_scheduler_requests_fresh_work_without_duplicate_review(db, subject, adult, profile):
    analyze(db, adult, subject)
    at = now()
    job = db.scalar(select(Job).filter_by(kind="manual_review", broker_id="spokeo"))
    db.execute(update(Job).values(due_at=at + 500 * ops.DAY))
    job.due_at = at
    db.commit()
    assert scheduler.finish(db, scheduler.claim(db, at), at)
    open_tasks = select(Task).filter_by(completed_at=None)
    reviews = db.scalars(open_tasks).all()
    assert len(reviews) == 1 and reviews[0].kind == "check_review"
    reviews[0].completed_at, reviews[0].active_key = at, None
    case = cases.record(db, profile, "spokeo", ROW, at)
    scheduler.schedule(db, profile, at)
    db.commit()
    assert job.interval == 7 * ops.DAY
    due = job.due_at
    assert scheduler.finish(db, scheduler.claim(db, due), due)
    assert db.scalar(open_tasks).kind == "recheck"
    assert case.exposure == "confirmed" and case.verification == "limited"
    assert File.load(case).data["last_valid_at"] == at
    partial = discovery.Check(
        profile_id=profile.id,
        broker_id=case.broker_id,
        policy_version=profile.policy_version,
        reading=assisted.Reading(method="fresh_search", outcome="blocked"),
    )
    discovery.check(partial, adult, db)
    assert len(db.scalars(open_tasks).all()) == 1
    assert "observation_policy" not in File.load(case).data
    analyze(db, adult, subject)
    assert case.health == "restricted"


def test_owner_checks_cannot_settle_leased_browser_work(db, subject, adult, profile):
    result = analyze(db, adult, subject)
    task = ops.task(db, profile.id, "manual_discovery", "spokeo", result["case_id"])
    db.add(BrowserWork(task_id=task.id, grant_id="fixture", state="leased", encrypted="sealed"))
    body = discovery.Check(
        profile_id=profile.id,
        broker_id="spokeo",
        policy_version=profile.policy_version,
        reading=assisted.Reading(
            method="fresh_search", outcome="listings", complete=True, rows=[ROW]
        ),
    )
    assert discovery.check(body, adult, db)["outcome"] == "confirmed"
    assert task.completed_at is None and task.active_key
    assert db.get(BrowserWork, task.id).state == "leased"
    assert not db.scalar(select(Task).filter_by(completed_at=None, kind="check_review"))


def test_offline_matrix_keeps_commissioning_separate():
    records = registry.load_catalog()
    capabilities = registry.coverage(records)["capabilities"]
    assert capabilities["local_discovery"] == 16
    assert capabilities["restricted"] == 2 and capabilities["unavailable"] == 1
    assert capabilities["agent_assisted"] == capabilities["discoverable"] == 0
    assert capabilities["synthetic_tested"] == 16
    assert capabilities["tested"] == capabilities["verifiable"] == 0
    for broker in records:
        if broker["local_discovery"]:
            assert broker["category"] == "People Search Site" and broker["unsupported"]
            url = f"https://{broker['domains'][0]}/sample/fictional"
            result = exports.analyze("csv", HEADER + LINE.replace(REFERENCE, url), FIELDS, broker)
            assert result["outcome"] == "candidate"
            person = dict(
                PERSON,
                url=url,
                address={"@type": "PostalAddress", "streetAddress": "1 Former Street"},
            )
            assert (
                exports.analyze("jsonld", item_list(person), FIELDS, broker)["outcome"]
                == "candidate"
            )


def test_matrix_distinguishes_handoff_channels_and_shared_product_scope(monkeypatch):
    monkeypatch.setattr(settings, "demo", False)
    # Exercise the release-day view independently of the test machine's calendar.
    describe = assisted.describe
    monkeypatch.setattr(assisted, "describe", lambda broker: describe(broker, date(2026, 12, 22)))
    channels = registry.route_channels()
    assert {kind: len(brokers) for kind, brokers in channels.items()} == {
        "mail_route": 1110,
        "guided_route": 257,
        "browser_research": 14,
        "manual_helper": 7,
    }
    assert "intelius" in channels["browser_research"]
    assert "truthfinder" not in channels["browser_research"]
    assert "radaris" not in set().union(*channels.values())
    assert "spokeo" not in channels["manual_helper"]
    assert channels["manual_helper"] <= channels["browser_research"]


def test_backlog_includes_shared_products_and_every_guided_url(monkeypatch):
    from app import backlog, routes

    describe = assisted.describe
    monkeypatch.setattr(assisted, "describe", lambda broker: describe(broker, date(2026, 12, 22)))
    rows = backlog.inventory()
    assert rows["counts"] == dict(research=14, discovery=14, helper=7, agent_form=6)
    assert rows["guided_rows"] == 246 and rows["unique_urls"] == 179
    assert {item["url"] for item in rows["destinations"]} == {s["url"] for s in routes.guided()}
    products = {p["broker"]: p for r in rows["destinations"] for p in r["products"]}
    assert len(products) == 257
    assert all(
        p["next_test"] and p["gap"] and not p["approved_fallback"] for p in products.values()
    )
    assert products["optery-21232"]["steps"] == []
    assert products["spokeo"]["gap"] == "shared_scope"
    assert "discovery" in products["truepeoplesearch"]["steps"]
    assert set(rows["assisted_without_guided"]) == {"happierleads", "radaris"}
