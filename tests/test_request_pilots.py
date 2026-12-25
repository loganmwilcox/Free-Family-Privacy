"""No external network. Exercise the released first-party contracts in Chromium."""

import base64
import hashlib
import json
import shutil
from urllib.parse import parse_qs

import pytest
from fastapi import HTTPException

from app import identity, operations, visits
from app.workflows.public_forms import inspection
from tests import test_web_visits
from tools import live_browser

home = test_web_visits.home
PERSON = dict(
    first_name="River", last_name="Example", city="Fiction", state="TN", email="river@example.test"
)
PF = "https://www.peoplefinders.com/products/name?firstName=River&lastName=Example&city=Fiction&state=TN&id=G-1234567890123456789"
SP = "https://www.spokeo.com/River-Example/Fiction/TN/p12345678"
TOKEN = "synthetic-token-12345678"
PF_FORM = f"""<form method=post action="/opt-out">
we'll send a verification link
<input type=text name=url><input type=text name=email>
<button>Send Request</button><input type=hidden name=__RequestVerificationToken value="{TOKEN}"></form>"""
SP_FORM = f"""<meta name=csrf-token content="{TOKEN}">
<form name=optout-form>To complete this process, we will send you a confirmation email.
<input type=url name=url><input type=email name=email>
<input type=hidden name=recaptcha value="{TOKEN}challenge">
<button class=responsive-button type=submit>OPT OUT</button></form>
"""
SP_SCRIPT = f"""document.querySelector('form').onsubmit=e=>{{
e.preventDefault();fetch('/opt_out',{{method:'POST',headers:{{'Content-Type':'application/json'}},
body:JSON.stringify({{...Object.fromEntries(new FormData(e.target)),authenticity_token:'{TOKEN}'}})}})
}}"""


def page(rule, body):
    return body + "".join(f'<script src="{s}"></script>' for s in rule.scripts)


@pytest.mark.parametrize("site,url", [("peoplefinders", PF), ("spokeo", SP)])
def test_exact_product_and_identity(site, url):
    rule = visits.PROGRAMS[site]
    assert rule.pilot_listing(url, PERSON) and not rule.qualified()
    for bad in [
        url.replace("Fiction", "Elsewhere"),
        url.replace("River", "Other"),
        url.replace("TN", "KY"),
        url.replace("www.", "www.evil."),
        url + "#extra",
        url + "&id=G-1",
        url + "?next=evil",
        SP if url == PF else PF,
    ]:
        assert not rule.pilot_listing(bad, PERSON)


@pytest.mark.parametrize(
    "site,url,form,expected",
    [
        ("peoplefinders", PF, PF_FORM, "dispatched"),
        ("spokeo", SP, SP_FORM, "dispatched"),
        ("peoplefinders", PF, PF_FORM + "<!-- changed bytes -->", "changed"),
        ("peoplefinders", PF, PF_FORM + "<script>document.body.remove()</script>", "changed"),
        ("spokeo", SP, SP_FORM + '<script src="/unknown.js"></script>', "changed"),
        ("peoplefinders", PF, PF_FORM.replace("method=post", "method=get"), "changed"),
        ("peoplefinders", PF, PF_FORM.replace("</form>", "<input name=phone></form>"), "changed"),
        (
            "spokeo",
            SP,
            SP_FORM.replace("name=optout-form", "name=optout-form action=/other"),
            "changed",
        ),
    ],
)
def test_owner_only_one_request(db, home, profile, adult, site, url, form, expected, monkeypatch):
    identity.save_profile(
        db, adult, profile, {"identifiers": [dict(kind=k, value=v) for k, v in PERSON.items()]}
    )
    rule = visits.PROGRAMS[site]

    def asset(src):
        return SP_SCRIPT if site == "spokeo" and src == rule.scripts[-1] else "// fixture"

    hashes = tuple(hashlib.sha256(asset(src).encode()).hexdigest() for src in rule.scripts)
    rule = rule.model_copy(update={"script_hashes": hashes})
    monkeypatch.setitem(visits.PROGRAMS, site, rule)
    details = PERSON | dict(profile_url=url)
    assert rule.channels() == ("local",)
    assert visits.values(profile, rule) == PERSON
    with pytest.raises(HTTPException):
        visits.approve(db, profile, rule, details, mode="standing")
    row = visits.approve(db, profile, rule, details)
    row.state = "queued"
    key = profile.id, site
    proof, command = visits.claim(db, key)
    sent = []

    def request(**msg):
        reply = visits.handle(db, key, proof, msg)
        db.commit()
        if msg["op"] != "network":
            return reply
        req = msg["request"]
        if req["method"] == "POST":
            assert req["url"] == rule.steps[-2].post
            sent.append(base64.b64decode(req["body"]).decode())
            html = "<p>Thank you</p>"
        elif req["url"] in rule.scripts:
            script = asset(req["url"]) + (" " if "changed bytes" in form else "")
            return dict(
                status=200,
                headers={"content-type": "application/javascript"},
                body=base64.b64encode(script.encode()).decode(),
            )
        else:
            assert req["url"] == rule.start
            html = page(rule, form)
        return dict(
            status=200,
            headers={"content-type": "text/html"},
            body=base64.b64encode(html.encode()).decode(),
        )

    live_browser.run(
        command, request, {"executable_path": shutil.which("chromium"), "headless": True}
    )
    assert row.state == expected
    if expected == "dispatched":
        assert len(sent) == 1 and site in operations.delivery_holds(db, profile.id)
        if site == "peoplefinders":
            assert parse_qs(sent[0]) == dict(
                email=[PERSON["email"]], url=[url], __RequestVerificationToken=[TOKEN]
            )
        else:
            assert json.loads(sent[0]) == dict(
                email=PERSON["email"],
                url=url,
                authenticity_token=TOKEN,
                recaptcha=TOKEN + "challenge",
            )
        with pytest.raises(HTTPException):
            visits.approve(db, profile, rule, details)
    else:
        assert not sent
    assert not any(
        x in json.dumps(visits.report(row, visits.read(row))) for x in (TOKEN, url, PERSON["email"])
    )


def test_public_inspection_inert():
    rule = inspection("peoplefinders")
    for body, signal in [
        (PF_FORM, "form_observed"),
        (PF_FORM.replace("name=email", "name=new_email"), "fields_changed"),
        (PF_FORM.replace("/opt-out", "/other"), "destination_changed"),
    ]:
        html = page(
            visits.PROGRAMS["peoplefinders"],
            "<template>" + body + "</template>",
        )
        observed = []
        live_browser.run(
            dict(program=rule, html=html),
            lambda found=observed, **msg: found.append(msg),
            {"executable_path": shutil.which("chromium"), "headless": True},
        )
        assert observed == [dict(op="result", signal=signal)]
