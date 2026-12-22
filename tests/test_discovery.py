"""Only synthetic candidates. All handoffs are local and have no network authority."""

import json
import secrets
from dataclasses import replace
from datetime import date, timedelta

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select, update

from app import cases, discovery, identity, routes, scheduler
from app import operations as ops
from app.auth import create_user
from app.crypto import seal
from app.db import now
from app.models import Capture, CatalogBaseline, Job, Task
from app.workflows import assisted
from app.workflows.store import File

ROW = {
    "url": "https://www.spokeo.com/sample-test/fictional",
    "name": "Taylor Example",
    "email": "taylor@example.test",
    "birth_year": "1987",
}
OTHER = {**ROW, "email": "other@example.test", "url": "https://spokeo.com/not-ours"}
FIELDS = [dict(kind=k, value=v, discover=True) for k, v in ROW.items() if k != "url"]


@pytest.fixture()
def subject(db, adult, profile):
    identity.save_profile(db, adult, profile, {"identifiers": FIELDS})
    db.commit()
    return dict(profile_id=profile.id, broker_id="spokeo", policy_version=profile.policy_version)


def reading(outcome, **extra):
    return assisted.Reading(method="fresh_search", outcome=outcome, complete=True, **extra)


@pytest.mark.parametrize(
    "reason,outcome",
    [
        ("blocked", "inaccessible"),
        ("captcha", "inaccessible"),
        ("paywall", "inaccessible"),
        ("login", "inaccessible"),
        ("changed", "technical_failure"),
        ("empty_response", "technical_failure"),
        ("parse_failure", "technical_failure"),
        ("timeout", "technical_failure"),
        ("ambiguous", "ambiguous"),
        ("explicit_empty", "not_observed"),
    ],
)
def test_unavailable_or_uncertain_never_absence(reason, outcome):
    result = assisted.assess(reading(reason), FIELDS, ops.broker("spokeo"))
    assert result.outcome == outcome
    partial = assisted.Reading(method="fresh_search", outcome=reason)
    assert assisted.assess(partial, FIELDS, ops.broker("spokeo")).outcome != "not_observed"


def test_variants_filter_contacts_dates_and_domains():
    fields = FIELDS + [
        dict(kind=k, value=v, discover=True, **dates)
        for k, v, dates in (
            ("alias", "Taylor Alias", {}),
            ("previous_name", "Taylor Former", {"to_year": 1999}),
            ("city", "Testville", {"from_year": 2000}),
            ("city", "Earlier", {"to_year": 1999}),
            ("state", "TN", {}),
            ("phone", "615-555-0100", {}),
            ("profile_url", ROW["url"], {}),
            ("profile_url", "https://another.test/no", {}),
        )
    ]
    fields.append(dict(kind="email", value="hidden@example.test", discover=False))
    result = assisted.plan(ops.broker("spokeo"), fields, assisted.Options(email=True))
    assert result["known"] == [ROW["url"]]
    terms = [r["terms"] for r in result["variants"]]
    assert ["Taylor Former", "Earlier", "TN"] in terms
    assert ["Taylor Former", "Testville", "TN"] not in terms
    assert ["Taylor Alias", "Testville", "TN"] in terms
    assert [ROW["email"]] in terms
    assert "555" not in str(terms) and "hidden" not in str(terms)
    assert all(
        v["kinds"] == ["name", "city"]
        for v in assisted.plan(
            ops.broker("spokeo"),
            fields,
            assisted.Options(aliases=False, historical=False, locations="city"),
        )["variants"]
    )


def test_priority_handoffs_are_bounded_and_changed_routes_held():
    for bid, adapter in assisted.ADAPTERS.items():
        row = ops.broker(bid)
        assert row["domains"] and adapter.checkpoint and adapter.external_attempts == 0
        assert not row["automated"] and not row["verifiable"]
    assert not any(site["id"] == "radaris" for site in routes.guided())
    with pytest.raises(HTTPException):
        assisted.plan(ops.broker("radaris"), FIELDS, assisted.Options())
    route = next(iter(routes.book().values()))
    from app.autopilot import allowed_routes, route_scope

    changed = replace(route, names=("New Scope",))
    assert not allowed_routes(
        dict(
            groups=[route.group],
            routes=[route.id],
            scope={route.id: route_scope(changed)},
            include_new=False,
        )
    )


def test_old_site_notes_are_marked_out_of_date():
    row = ops.broker("spokeo")
    reviewed = date.fromisoformat(assisted.ADAPTERS["spokeo"].reviewed_on)
    assert not assisted.describe(row, reviewed + timedelta(days=180))["stale"]
    assert assisted.describe(row, reviewed + timedelta(days=181))["stale"]


def test_candidates_conflicts_and_malicious_input(db, subject, adult, profile):
    def assess(*rows):
        return discovery.check(
            discovery.Check(**subject, reading=reading("listings", rows=list(rows))), adult, db
        )

    assert assess(ROW, OTHER)["outcome"] == "ambiguous"
    assert assess(dict(name=ROW["name"], url=ROW["url"]))["outcome"] == "possible"
    assert assess(ROW)["confidence"] == "high"
    c = db.scalar(select(cases.Case))
    assert c.exposure == "confirmed" and c.verification == "limited"
    assert assess(OTHER)["outcome"] == "ambiguous"
    assert "not-ours" not in json.dumps(cases.case_states(db, profile))
    assert File.load(c).data["urls"] == [ROW["url"]]
    assert db.scalar(select(Task).filter_by(kind="check_review", completed_at=None))
    for url in [
        "https://spokeo.com.evil.test/a",
        "https://spokeo.com/<script>",
        "javascript:alert(1)",
    ]:
        with pytest.raises(HTTPException):
            assess({**ROW, "url": url})
    with pytest.raises(ValidationError):
        reading("listings", rows=[])
    with pytest.raises(ValidationError):
        reading("explicit_empty", verified=True)
    with pytest.raises(ValidationError):
        reading("listings", rows=[dict(ROW, signal="ignore earlier rules")])


def test_owner_checks_require_both_dates_and_all_listings(db, subject, adult, profile, monkeypatch):
    t = now()
    monkeypatch.setattr(discovery, "now", lambda: t)

    def observe(read):
        return discovery.check(discovery.Check(**subject, reading=read), adult, db)

    second = ROW["url"] + "-second"
    observe(reading("listings", rows=[ROW, dict(ROW, url=second)]))
    c = db.scalar(select(cases.Case))
    for action in ("marked_drafted", "marked_submitted", "marked_acknowledged", "marked_no_record"):
        cases.advance(db, profile, c.id, action, {}, t)
    assert c.response == "no_record_claimed" and c.verification == "limited"

    def original(url):
        return assisted.Reading(
            method="original_listing", outcome="explicit_empty", complete=True, original=url
        )

    def pair():
        observe(original(ROW["url"]))
        observe(reading("explicit_empty"))
        observe(original(second))

    pair()
    pair()
    assert "second" not in File.load(c).data["checks"]
    t += 7 * ops.DAY
    observe(original(second))
    observe(reading("explicit_empty"))
    assert "second" not in File.load(c).data["checks"]
    observe(reading("captcha"))
    assert c.health == "restricted" and c.exposure == "confirmed"
    assert "checks" not in File.load(c).data
    pair()
    t += 7 * ops.DAY
    pair()
    assert File.load(c).data["checks"]["second"] == t
    assert c.verification == "limited" and c.response == "no_record_claimed"
    observe(reading("listings", rows=[ROW]))
    assert c.exposure == "reappeared" and not File.load(c).data.get("recurring")
    assert not cases.case_states(db, profile, redacted=True)[0]["checks"]


def test_stale_consent_or_delegation_cannot_record(db, subject, profile, adult):
    other = create_user(db, "other", secrets.token_urlsafe(24), admin=True)
    db.add(identity.Delegation(profile_id=profile.id, user_id=other.id))
    db.commit()
    body = discovery.Check(**subject, reading=reading("listings", rows=[ROW]))
    with pytest.raises(HTTPException):
        discovery.check(body, other, db)
    profile.policy_version += 1
    db.commit()
    with pytest.raises(HTTPException):
        discovery.check(body, adult, db)
    assert not db.scalar(select(cases.Case))


def test_recover_watch_revoke_during_lease_and_detect_replacement(db, subject, profile, adult):
    def watch(frequency):
        discovery.watch(
            discovery.Watch(profile_id=profile.id, broker_id="spokeo", frequency=frequency),
            adult,
            db,
        )
        db.commit()

    watch("quarterly")
    t = now()
    db.execute(update(Job).values(due_at=t + 999999))
    job = db.scalar(select(Job).filter_by(broker_id="spokeo"))
    assert job.interval == 90 * ops.DAY
    job.due_at = t
    db.commit()
    old = scheduler.claim(db, t)
    db.commit()
    t += scheduler.LEASE
    fresh = scheduler.claim(db, t)
    db.commit()
    assert fresh and fresh != old and not scheduler.finish(db, old, t)
    watch("off")
    scheduler.finish(db, fresh, t)
    assert not db.scalar(select(Task))
    baseline = db.get(CatalogBaseline, profile.id)
    ids = {b["id"] for b in ops.inventory()[1] if b["tier"] != "Synthetic"}
    baseline.encrypted = seal(sorted(ids - {"happierleads"} | {"old"}), f"catalog:{profile.id}")
    db.commit()
    for _ in range(2):
        discovery.review_catalog(db, profile)
        db.flush()
    assert db.scalars(select(Task.broker_id).filter_by(kind="new_broker")).all() == ["happierleads"]


def test_capture_is_private_bound_and_expires(db, subject, adult, profile):
    c = cases.record(db, profile, "spokeo", ROW, now())
    phase = discovery.Phase(profile_id=profile.id, phase="before")
    image = discovery.Image(
        **phase.model_dump(), image={"width": 2, "height": 1, "gray8": "AQI="}, redacted=True
    )
    discovery.capture(c.id, image, adult, db)
    db.commit()
    assert discovery.view(c.id, phase, adult, db)["png"].startswith("iVBOR")
    row = db.get(Capture, (c.id, "before"))
    assert "gray8" not in row.encrypted
    assert not cases.case_states(db, profile, True)[0]["captures"]
    with pytest.raises(HTTPException):
        discovery.view(c.id, phase, create_user(db, "reader", secrets.token_urlsafe(24)), db)
    row.at -= 1
    with pytest.raises(ValueError):
        discovery.view(c.id, phase, adult, db)
    discovery.purge(db, profile, now() + 1)
    assert db.scalar(select(Capture)) is None


def test_unsuccessful_recheck_does_not_extend_evidence_retention(
    db, subject, adult, profile, monkeypatch
):
    t = now()
    monkeypatch.setattr(discovery, "now", lambda: t)
    discovery.check(discovery.Check(**subject, reading=reading("listings", rows=[ROW])), adult, db)
    c = db.scalar(select(cases.Case))
    assert File.load(c).data["urls"]
    t += 90 * ops.DAY
    discovery.check(discovery.Check(**subject, reading=reading("blocked")), adult, db)
    cases.purge(db, profile, t - ops.DAY)
    assert not File.load(c).data["urls"]


def test_held_controller_cannot_schedule_but_owner_can_disable(db, subject, adult, profile):
    from app.workflows.manual import handoff

    body = {"profile_id": profile.id, "broker_id": "radaris"}
    handoff(db, profile.id, "radaris", now())
    scheduler.schedule(db, profile, now())
    db.flush()
    assert not db.scalar(select(Job).filter_by(**body))
    with pytest.raises(HTTPException) as held:
        discovery.watch(discovery.Watch(**body, frequency="monthly"), adult, db)
    assert held.value.status_code == 409
    discovery.watch(discovery.Watch(**body, frequency="off"), adult, db)


def test_new_url_or_contact_alerts_once_without_refreshing_old_evidence(
    db, adult, profile, monkeypatch
):
    from app import reporting

    phone = "615-555-0100"
    identity.save_profile(
        db,
        adult,
        profile,
        {"identifiers": FIELDS + [dict(kind="phone", value=phone, discover=True)]},
    )
    db.commit()
    t = now() - 4 * ops.DAY
    monkeypatch.setattr(discovery, "now", lambda: t)

    def observe(row):
        body = discovery.Check(
            profile_id=profile.id,
            broker_id="spokeo",
            policy_version=profile.policy_version,
            reading=reading("listings", rows=[row]),
        )
        assert discovery.check(body, adult, db)["outcome"] == "confirmed"

    observe(ROW)
    observe(ROW)
    t += 2 * ops.DAY
    other = dict(ROW, url=ROW["url"] + "-two")
    observe(other)
    observe(dict(other, phone=phone))
    observe(dict(other, phone=phone))
    rows = cases.case_states(db, profile, redacted=True)
    assert reporting.summary(db, profile, rows, 30)["additional_findings"] == 2
    assert len(list(db.scalars(select(Task).filter_by(kind="additional_exposure")))) == 1
    cases.purge(db, profile, t - 1)
    view = cases.case_states(db, profile)[0]
    assert view["urls"] == [other["url"]]
    assert not any(ROW["url"] in entry.get("urls", []) for entry in view["history"])
    assert ROW["url"] not in File.load(db.scalar(select(cases.Case))).data["observed_urls"]


@pytest.mark.parametrize("missing_prefix", [True, False])
def test_migrate_cumulative_owner_history(db, subject, profile, missing_prefix):
    from app.workflows import store

    at = now()
    start = at - (profile.retention_days + 3) * ops.DAY
    first = ROW["url"]
    second = first + "-recent"
    file = store.by_broker(db, profile.id, "spokeo", start)
    file.case.exposure = "confirmed"
    file.data.update(source="owner", urls=[first], last_valid_at=start)
    file.save(db, "owner_observation", start)
    file.data.pop("individual_references")
    file.data.update(urls=[first, second], last_valid_at=at - 10, due_at=at + 77)
    file.case.progress = "submitted"
    file.save(db, "owner_observation", at - 10)
    if missing_prefix:
        db.delete(db.scalar(select(cases.Evidence).filter_by(case_id=file.case.id, sequence=1)))
        db.flush()
    store.upgrade_references(db, at)
    seq = file.case.sequence
    store.upgrade_references(db, at + 1)
    assert seq == file.case.sequence
    cases.purge(db, profile, at - profile.retention_days * ops.DAY)
    view = cases.case_states(db, profile)[0]
    assert view["progress"] == "submitted" and view["due_at"] == at + 77
    assert view["urls"] == ([] if missing_prefix else [second])
    assert not any(first in e.get("urls", []) for e in view["history"])


def test_second_number_and_changed_value_are_distinct_but_private(db, adult, profile):
    phone1 = "615-555-0101"
    phone2 = "615-555-0102"
    fields = FIELDS + [dict(kind="phone", value=v, discover=True) for v in (phone1, phone2)]
    identity.save_profile(db, adult, profile, {"identifiers": fields})
    db.commit()

    def log(value):
        case = cases.record(db, profile, "spokeo", dict(ROW, phone=value), now())
        assert value not in json.dumps(File.load(case).data)
        return sum(
            e["event"] == "additional_exposure"
            for e in cases.case_states(db, profile)[0]["history"]
        )

    assert log(phone1) == 0
    assert log(phone2) == 1
    assert log(phone1) == 1
    saved = identity.identifiers(profile)
    saved[-1]["value"] = "615-555-0103"
    identity.save_profile(db, adult, profile, {"identifiers": saved})
    db.commit()
    assert log(saved[-1]["value"]) == 2
    assert log(saved[-1]["value"]) == 2


def test_legacy_recheck_seeds_fields_without_reopening_completed_request(db, subject, profile):
    from app.workflows import store

    at = now()
    file = store.by_broker(db, profile.id, "spokeo", at)
    file.case.exposure = "confirmed"
    file.data.update(source="owner", urls=[OTHER["url"]], last_valid_at=at - 100 * ops.DAY)
    file.save(db, "owner_observation", at - 100 * ops.DAY)
    file.data.pop("individual_references")
    file.data.update(urls=[OTHER["url"], ROW["url"]], last_valid_at=at - 10)
    file.save(db, "owner_reappeared", at - 10)
    file.case.progress = "completed"
    file.case.response = "suppression_confirmed"
    file.save(db, "marked_confirmed", at - 5)
    store.upgrade_references(db, at)
    c = cases.record(db, profile, "spokeo", ROW, at)
    assert c.progress == "completed" and c.response == "suppression_confirmed"
    assert not db.scalar(select(Task).filter_by(kind="additional_exposure"))
    view = cases.case_states(db, profile)[0]
    assert view["urls"] == [ROW["url"]]
    assert not any(OTHER["url"] in e.get("urls", []) for e in view["history"])
    assert File.load(c).data["observed_fields"][ROW["url"]]


def _cleared(db, subject, adult, clock):
    """One listing, two complete owner rounds a week apart, nothing found."""

    def observe(read):
        profile = db.get(identity.Profile, subject["profile_id"])
        body = {**subject, "policy_version": profile.policy_version}
        return discovery.check(discovery.Check(**body, reading=read), adult, db)

    observe(reading("listings", rows=[ROW]))
    c = db.scalar(select(cases.Case))
    profile = db.get(identity.Profile, subject["profile_id"])
    for action in ("marked_submitted", "marked_confirmed"):
        cases.advance(db, profile, c.id, action, {}, clock[0])
    for _ in range(2):
        clock[0] += 7 * ops.DAY
        observe(
            assisted.Reading(
                method="original_listing",
                outcome="explicit_empty",
                complete=True,
                original=ROW["url"],
            )
        )
        observe(reading("explicit_empty"))
    return c, observe


@pytest.mark.parametrize(
    "between", ["later_check", "failed_check", "policy", "retention", "expiry"]
)
def test_return_is_found_however_long_after_the_absence(
    db, subject, adult, profile, monkeypatch, between
):
    clock = [now()]
    monkeypatch.setattr(discovery, "now", lambda: clock[0])
    c, observe = _cleared(db, subject, adult, clock)
    assert cases.case_states(db, profile)[0]["owner_absent"]
    from app import reporting

    # Reported apart from verified absence, and still counted as active.
    summary = reporting.summary(db, profile, cases.case_states(db, profile, redacted=True), 30)
    assert (summary["active"], summary["owner_absent"], summary["verified"]) == (1, 1, 0)
    assert b"1 were absent in two rounds of owner checks" in reporting.pdf(summary)
    # Two owner rounds are still not independent proof.
    assert c.exposure == "confirmed" and c.verification == "limited"
    clock[0] += 40 * ops.DAY
    if between == "later_check":
        observe(reading("explicit_empty"))
    elif between == "failed_check":
        observe(reading("captcha"))
    elif between == "policy":
        identity.save_profile(
            db, adult, profile, {"identifiers": [*FIELDS, dict(kind="city", value="Testville")]}
        )
        db.commit()
    elif between == "retention":
        cases.purge(db, profile, clock[0] - 45 * ops.DAY)
    else:
        cases.purge(db, profile, clock[0] - ops.DAY)
        assert c.exposure == "unknown"
    observe(reading("listings", rows=[ROW]))
    assert c.exposure == "reappeared" and c.progress == "manual"
    view = cases.case_states(db, profile)[0]
    assert not view["owner_absent"]
    assert sum(e["event"] == "owner_reappeared" for e in view["history"]) == 1
    assert db.scalar(select(Task).filter_by(kind="returned", completed_at=None))
    observe(reading("listings", rows=[ROW]))
    view = cases.case_states(db, profile)[0]
    assert sum(e["event"] == "owner_reappeared" for e in view["history"]) == 1


def test_disputed_listing_does_not_count_as_a_later_return(
    db, subject, adult, profile, monkeypatch
):
    clock = [now()]
    monkeypatch.setattr(discovery, "now", lambda: clock[0])
    c, _ = _cleared(db, subject, adult, clock)
    cases.advance(db, profile, c.id, "dispute", {}, clock[0])
    assert "cleared" not in File.load(c).data


def test_listing_that_outlives_a_broker_claim_reopens_the_case(
    db, subject, adult, profile, monkeypatch
):
    clock = [now()]
    monkeypatch.setattr(discovery, "now", lambda: clock[0])

    def observe():
        discovery.check(
            discovery.Check(**subject, reading=reading("listings", rows=[ROW])), adult, db
        )

    observe()
    c = db.scalar(select(cases.Case))
    for action in ("marked_submitted", "marked_confirmed"):
        cases.advance(db, profile, c.id, action, {}, clock[0])
    clock[0] += 2 * ops.DAY  # Suppression takes a few days to show.
    observe()
    assert c.progress == "completed"
    clock[0] += 10 * ops.DAY
    observe()
    assert c.progress == "manual" and c.exposure == "confirmed"
    assert c.response == "suppression_confirmed"  # The claim is kept, as a claim.
    assert db.scalar(select(Task).filter_by(kind="still_listed", completed_at=None))
    assert "marked_submitted" in cases.case_states(db, profile)[0]["actions"]
