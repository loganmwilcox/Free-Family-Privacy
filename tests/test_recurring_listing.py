"""Real dispatcher, renderer, HTTP/TLS and IMAP. No signed-in session or external DNS."""

from urllib.parse import parse_qs

import pytest
from fastapi import HTTPException

from app import identity, operations, visit_mail, visits
from app.db import now
from app.workflows.web import Monitor, Recipe, Step
from tests import test_removal_replay as fixture

home, inbox, replay = fixture.home, fixture.inbox, fixture.replay
HOST, ORIGIN, URL = fixture.HOST, fixture.ORIGIN, fixture.LISTING
PERSON = dict(
    name="River Example", city="Fiction", state="TN", alias="Riley Example", email=fixture.EMAIL
)
START = (
    """<form method=get action=/find><input name=n><input name=c><button>Search</button></form>"""
)
HEADING = "<h1>Complete public index</h1>"
RECORD = f"""<article><h2>River Example</h2><b>Fiction</b><i>TN</i><a href="{URL}">Record</a></article>"""
FORM = """<form method=post action=/send><input name=page><input name=contact><button>Submit</button></form>"""
EMPTY = "No public records match this search"
GONE = "This public listing has been removed"


def recipe():
    base = fixture.continuation("fastpeoplesearch")
    return Recipe(
        **(
            base.model_dump()
            | dict(
                monitor=Monitor(
                    direct_absent=GONE,
                    complete="Complete public index",
                    heading="h1",
                    alias=True,
                    discover=True,
                ),
                absent=EMPTY,
                steps=(
                    Step(action="goto", host=HOST),
                    Step(
                        action="search",
                        host=HOST,
                        selector="button",
                        text="Search",
                        get=ORIGIN + "/find",
                        fields={"name": "[name=n]", "city": "[name=c]"},
                        form_fields={"n": "name", "c": "city"},
                    ),
                    Step(
                        action="select_record",
                        host=HOST,
                        selector="article",
                        value="a",
                        match={"name": "h2", "city": "b", "state": "i"},
                        corroborate=("profile_url", "name", "city", "state"),
                    ),
                    *fixture.recipe().steps[-3:],
                ),
            )
        )
    )


@pytest.fixture
def grant(db, profile, adult, replay, monkeypatch):
    rule = recipe()
    monkeypatch.setitem(visits.PROGRAMS, rule.site, rule)
    monkeypatch.setattr(Recipe, "qualified", lambda self: self == rule)
    identity.save_profile(
        db, adult, profile, {"identifiers": [dict(kind=k, value=v) for k, v in PERSON.items()]}
    )
    db.commit()
    row = visits.approve(db, profile, rule, PERSON, mode="standing", days=365, interval=7)
    db.commit()
    site, _, execute = replay
    site.pages.update(
        {
            "/start": START,
            "/find": HEADING + RECORD + FORM,
            ("POST", "/send"): f"<main>{fixture.RECEIPT}</main>",
            "/verify": f"""<output>{URL}</output><form method=post action=/finish>
                        <input name=record><button>Finish removal</button></form>""",
            ("POST", "/finish"): f"<main>{fixture.CONFIRM.success}</main>",
        }
    )

    def advance():
        when = max(now(), row.until)
        monkeypatch.setattr(visits, "now", lambda: when)
        monkeypatch.setattr(visit_mail, "now", lambda: when)
        visits.recover(db)
        db.commit()
        assert row.state == "queued"
        return execute(row)

    return row, site, advance


def test_unattended_discovery_confirmation_followup_return(db, grant, inbox):
    row, site, advance = grant
    assert advance() == "pending_mail"
    assert visits.read(row)["listing"] == URL
    assert parse_qs(site.posts()[0][3]) == {"page": [URL], "contact": [fixture.EMAIL]}
    # Poll a quiet mailbox, lose the poller, then deliver out of band.
    assert visit_mail.poll(row.profile_id) == 1
    db.refresh(row)
    assert row.state == "pending_mail"
    row.until = 0
    db.commit()
    inbox.receive(fixture.message())
    assert visit_mail.poll(row.profile_id) == 1
    db.refresh(row)
    assert advance() == "verification_pending"
    assert parse_qs(site.posts()[1][3]) == {"record": [URL]}
    assert visits.read(row)["episodes"] == 1 and not visits.read(row).get("verified")
    site.pages["/person/river-fixture"] = GONE
    site.pages["/find"] = HEADING + EMPTY
    for expected in ("verification_pending", "verified_absent"):
        assert advance() == "queued"
        assert advance() == "queued"
        assert advance() == expected
    d = visits.read(row)
    assert d["verified"] == 1 and d["rounds"][1] - d["rounds"][0] >= 2 * operations.DAY
    assert len([x for x in site.seen if "Riley" in x[2]]) == 2
    assert len(site.posts()) == 2
    # A failed recheck preserves the good evidence, with no repeated send.
    site.pages["/person/river-fixture"] = (429, GONE)
    assert advance() == "queued"
    assert visits.read(row)["verified"] == 1 and len(site.posts()) == 2
    site.pages["/person/river-fixture"] = RECORD
    site.pages["/find"] = HEADING + RECORD + FORM
    assert advance() == "queued"
    assert advance() == "queued"
    site.pages["/find"] = HEADING + EMPTY
    assert advance() == "returned"
    site.pages["/find"] = HEADING + RECORD + FORM
    assert advance() == "pending_mail"
    assert len(site.posts()) == 3 and site.posts()[0] == site.posts()[2]
    d = visits.read(row)
    assert d["episodes"] == 2 and not d.get("task") and not d.get("interventions")
    assert row.site in operations.delivery_holds(db, row.profile_id)
    print([e["signal"] for e in d["events"]])


@pytest.mark.parametrize(
    "body",
    [
        RECORD + RECORD,
        RECORD.replace("TN", "KY"),
        RECORD.replace(URL, "https://other.test/person/a"),
        EMPTY + " try again",
        EMPTY + RECORD,
        "<p></p>",
    ],
)
def test_no_admission_for_uncertain_search(grant, body):
    row, site, advance = grant
    site.pages["/find"] = HEADING + body + FORM
    assert advance() in ("changed", "queued")
    assert not site.posts() and not visits.read(row)["sent"]


def test_stale_discovery_lease_then_revocation(db, grant):
    row, site, advance = grant
    key = row.profile_id, row.site
    proof, _ = visits.claim(db, key)
    row.until = 0
    visits.recover(db)
    assert row.state == "queued" and not visits.read(row).get("task")
    with pytest.raises(HTTPException):
        visits.current(db, key, proof)
    visits.stop(db, pid=row.profile_id)
    assert row.state == "stopped"
    with pytest.raises(HTTPException):
        visits.claim(db, key)
    assert not site.posts()


def code_rule():
    from app.workflows.web import Confirmation

    return fixture.recipe(
        c=Confirmation(
            **(
                fixture.CONFIRM.model_dump()
                | dict(
                    instruction="Your removal code is",
                    prefix="/verify",
                    code_field="removalPin",
                    listing="output",
                    post=ORIGIN + "/complete",
                    button="button",
                    label="Finish removal",
                )
            )
        )
    )


def code_message(body="Your removal code is 123456"):
    from email import policy
    from email.parser import BytesParser

    msg = BytesParser(policy=policy.default).parsebytes(fixture.message())
    msg.clear_content()
    msg.set_content(body)
    return msg.as_bytes()


@pytest.mark.parametrize(
    "body",
    [
        "Your removal code is 123456. Sign in",
        "Your removal code is 123456 123457",
        "Your account code is 123456",
        "Your removal code is 123456 https://bad.test/",
    ],
)
def test_reject_mixed_code(body):
    at = now()
    assert not visit_mail.assess(
        code_message(body),
        code_rule().confirmation,
        PERSON["email"],
        "mail.test",
        at - 2,
        at + 30,
        at,
    )[0]


def test_code_is_one_use_and_only_on_bound_form(db, replay, inbox, adult):
    site, approve, execute = replay
    row = fixture.pending(db, code_rule(), approve)
    site.pages["/verify"] = f"""<output>{URL}</output><form method=post action=/complete>
    <input name=removalPin><button>Finish removal</button></form>"""
    site.pages["POST", "/complete"] = f"<main>{fixture.CONFIRM.success}</main>"
    inbox.receive(code_message())
    assert visit_mail.poll(row.profile_id) == 1
    db.refresh(row)
    assert row.state == "queued"
    assert "123456" not in str(visits.status(row.profile_id, adult, db))
    assert "123456" not in str(visits.read(row))
    assert execute(row) == "confirmed"
    assert [s[2:] for s in site.seen] == [("/verify", ""), ("/complete", "removalPin=123456")]
    assert row.transient is None and not visit_mail.poll(row.profile_id)
    with pytest.raises(HTTPException):
        visits.claim(db, (row.profile_id, row.site))


def test_replacement_requires_fresh_direct_and_repeat_match(
    db, profile, adult, replay, inbox, monkeypatch
):
    site, _, execute = replay
    original = recipe()
    rule = original.model_copy(
        update={"monitor": original.monitor.model_copy(update={"relist": True, "historical": True})}
    )
    assert original.digest != rule.digest
    monkeypatch.setitem(visits.PROGRAMS, rule.site, rule)
    monkeypatch.setattr(Recipe, "qualified", lambda self: self == rule)
    identifiers = [dict(kind=k, value=v, discover=True) for k, v in PERSON.items()]
    identifiers.extend(
        [
            dict(kind="previous_name", value="River Former", discover=True),
            dict(kind="previous_name", value="Private Former"),
        ]
    )
    identity.save_profile(db, adult, profile, {"identifiers": identifiers})
    db.commit()
    details = visits.values(profile, rule)
    assert details == PERSON | {"alias_2": "River Former"}
    row = visits.approve(db, profile, rule, details, mode="standing", days=365, interval=7)
    db.commit()
    site.pages.update(
        {
            "/start": START,
            "/find": HEADING + RECORD + FORM,
            ("POST", "/send"): f"<main>{fixture.RECEIPT}</main>",
            "/verify": f"<output>{URL}</output><form method=post action=/finish><input name=record><button>Finish removal</button></form>",
            ("POST", "/finish"): f"<main>{fixture.CONFIRM.success}</main>",
        }
    )

    def advance():
        when = max(now(), row.until)
        monkeypatch.setattr(visits, "now", lambda: when)
        monkeypatch.setattr(visit_mail, "now", lambda: when)
        visits.recover(db)
        db.commit()
        return execute(row)

    assert advance() == "pending_mail"
    inbox.receive(fixture.message())
    assert visit_mail.poll(profile.id) == 1
    db.refresh(row)
    assert advance() == "verification_pending"
    site.pages["/person/river-fixture"] = GONE
    site.pages["/find"] = HEADING + EMPTY
    for expected in ("verification_pending", "verified_absent"):
        assert [advance() for _ in range(4)] == ["queued"] * 3 + [expected]
    assert len([v for v in site.seen if "River+Former" in v[2]]) == 2
    assert all("Private" not in v[2] for v in site.seen)
    changed = URL.replace("river-fixture", "replacement")
    record = RECORD.replace(URL, changed)
    site.pages["/find"] = HEADING + record + FORM
    assert advance() == "queued"
    assert advance() == "queued"
    site.pages["/find"] = HEADING + EMPTY
    assert advance() == "queued"
    assert advance() == "queued"
    assert visits.read(row)["listing"] == URL
    site.pages["/person/replacement"] = record
    assert advance() == "returned"
    assert len(site.posts()) == 2
    site.pages["/find"] = HEADING + record + FORM
    assert advance() == "pending_mail"
    assert parse_qs(site.posts()[-1][3])["page"] == [changed]
    details = visits.read(row)
    assert details["history"][0]["listing"] == URL and details["episodes"] == 2
    assert details["verified"] == 1 and not details["clear"]


def test_positive_invalidates_negative_even_if_next_read_fails(db, grant):
    row, _, _ = grant
    d = visits.read(row)
    d.update(rounds=[now() - 3 * operations.DAY], phase="direct", step=1, loaded=True)
    visits.observe(db, row, d, recipe().observation("direct", URL), "still_listed")
    visits.observe(db, row, d, recipe(), "blocked")
    assert not d["rounds"] and not d["clear"]
