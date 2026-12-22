"""Public-page preflight, network confinement and dispatch boundaries. Local fixtures only."""

import socket
import time

import pytest

from app import executor
from app.workflows import reviewed
from tests import test_reviewed as base
from tests.test_reviewed import BROKERS, FORM, marker
from tools import reviewed_https, worker_socket
from tools.browser_client import Refused

home, site, controlled = base.home, base.site, base.controlled

# Reconstructed form shape only. No captured markup, session token or listing.
PUBLIC = """<body><noscript><iframe src="https://tracker.test/"></iframe></noscript>
<v-opt-out><template v-slot:form-content>
<form action="/opt-out" method="post">
<input name="url" type="text" data-val-required="Required">
<input name="email" type="text" data-val-required="Required">
<button>Send Request</button>
<input type="hidden" name="__RequestVerificationToken" value="synthetic">
</form></template></v-opt-out>"""
ASSETS = """<link rel="stylesheet" href="https://tracker.test/x.css">
<script src="https://tracker.test/x.js"></script>
<script>document.body.innerHTML="replaced";location="/other"</script>
<style>form {display:none} body { background:url(/leak) }</style>"""


@pytest.mark.parametrize(
    "change,expected",
    [
        (PUBLIC, "owner_submission_required"),
        (PUBLIC.replace('action="/opt-out"', 'action="/other"'), "form_changed"),
        (PUBLIC.replace("email", "password"), "form_changed"),
        (PUBLIC.replace("<button>", "<input name=more><button>"), "form_changed"),
        (PUBLIC + PUBLIC, "form_changed"),
    ],
)
def test_inspection_only(controlled, home, site, monkeypatch, change, expected):
    bid = "peoplefinders"
    monkeypatch.setitem(reviewed.REVIEWED, bid, reviewed.Inspection())
    site.pages["/opt-out"] = ASSETS + change
    plan = dict(method="builtin", ids=[bid])
    preview = home.preview(**plan).json()["targets"][0]
    assert preview["inspection"] and preview["disclosure"] == {} and not preview["submit"]
    grant = home.start(**plan).json()
    browser = executor.PrivateBrowser(executor.Dispatcher(builtin=grant["grant_id"]))
    try:
        assert browser.advance() == expected
        assert browser.advance() == "finished"
    finally:
        browser.close()
    assert site.seen == [("GET", "www.peoplefinders.com", "/opt-out", "")]
    (task,) = home.status()["tasks"]
    assert task["state"] == "attention" and not task["released"]
    assert not home.status()["followups"]


def test_inspection_denies_disclosure_even_from_worker(controlled, home, monkeypatch):
    bid = "peoplefinders"
    monkeypatch.setitem(reviewed.REVIEWED, bid, reviewed.Inspection())
    for flag in ["monitor", "follow_link"]:
        assert not home.preview(
            method="builtin", targets=[dict(broker_id=bid, purpose="removal", **{flag: True})]
        ).is_success
    grant = home.start(method="builtin", ids=[bid]).json()
    dispatcher = executor.Dispatcher(builtin=grant["grant_id"])
    packet = dispatcher.call("claim")
    for action, options in [
        ("field", dict(field="email")),
        ("admit", {}),
        ("result", dict(outcome="submitted", receipt="synthetic_receipt")),
    ]:
        with pytest.raises(Refused):
            dispatcher.call(action, packet, **options)


@pytest.mark.parametrize(
    "extra,result",
    [
        ("", "waiting_for_owner"),
        ("<p style='display:none'>You agree to our terms.</p>", "form_changed"),
        ("<input type=hidden name=other>", "form_changed"),
        ("<base href='https://other.test'>", "form_changed"),
        ("<script src='/captcha'></script>", "form_changed"),
    ],
)
def test_inert_assets_never_load_or_hide_controls(
    controlled, home, site, monkeypatch, extra, result
):
    bid = BROKERS[1]
    rule = reviewed.REVIEWED[bid].model_copy(update={"inert_assets": True})
    monkeypatch.setitem(reviewed.REVIEWED, bid, rule)
    site.pages[rule.open] = ASSETS + FORM + extra
    site.pages["POST", rule.submit] = ASSETS + marker(rule.receipt)
    grant = home.start(method="builtin", ids=[bid]).json()
    browser = executor.PrivateBrowser(executor.Dispatcher(builtin=grant["grant_id"]))
    try:
        assert browser.advance() == result
        assert len(site.seen) == 1 and not site.posts()
        (task,) = home.status()["tasks"]
        if result == "waiting_for_owner":
            assert home.decide(task["id"], "allow").is_success
            assert browser.advance() == "submitted"
            assert len(site.seen) == 2 and len(site.posts()) == 1
        else:
            assert not task["released"]
    finally:
        browser.close()


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.0.0.7",
        "169.254.169.254",
        "::1",
        "::ffff:127.0.0.1",
        "64:ff9b::7f00:1",
        "224.0.0.1",
    ],
)
def test_mixed_resolution_fails_closed(monkeypatch, ip):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **kw: [(0, 0, 0, 0, (value, 443)) for value in ("1.1.1.1", ip)],
    )
    with pytest.raises(OSError):
        reviewed_https.resolve("fixture.test")


@pytest.mark.parametrize(
    "url",
    [
        "http://example.test/a",
        "https://example.test:443/a",
        "https://user@example.test/a",
        "https://127.0.0.1/a",
        "https://example.test//a",
        "https://example.test/a#b",
    ],
)
def test_invalid_relay_target(url):
    with pytest.raises(ValueError):
        reviewed_https.fetch(url)


@pytest.mark.parametrize("data", [b"x" * 100, b"{}\n{}\n", b"{"])
def test_bounded_frame(data):
    a, b = socket.socketpair()
    with a, b:
        b.sendall(data)
        with pytest.raises((ValueError, TimeoutError)):
            worker_socket.exchange(a, "advance", time.monotonic() + 0.1, 64)


def test_final_gate_rechecks_stop_and_rejects_replay(controlled, home, site, client):
    from urllib.parse import urlencode

    from fastapi import HTTPException

    grant = home.start(method="builtin", ids=[BROKERS[1]]).json()
    worker = executor.PrivateBrowser(executor.Dispatcher(builtin=grant["grant_id"]))
    try:
        claim = worker._step("claim", {})
        assert not {"proof", "grant_id", "task_id"} & claim.keys()
        worker._document("GET", claim["destination"], "")
        for field in ("email", "listing_url"):
            worker._step("field", {"field": field})
        assert worker._step("admit", {})["waiting_for_owner"]
        assert home.decide(home.status()["tasks"][0]["id"], "allow").is_success
        assert worker._step("admit", {})["admitted"]
        _, url, values = worker.pending
        assert client.post("/api/browser/revoke", json={"profile_id": home.profile.id}).is_success
        for _ in range(2):
            with pytest.raises(HTTPException):
                worker._document("POST", url, urlencode(values))
        assert not site.posts()
    finally:
        worker.close()


@pytest.mark.parametrize(
    "url,body",
    [
        ("https://outside.test/send", "email=avery"),
        ("https://fixture.test/send", "email=avery&email=avery"),
        ("https://fixture.test/send", "email=avery&extra=x"),
    ],
)
def test_renderer_cannot_choose_destination_or_expand_post(controlled, site, url, body):
    from fastapi import HTTPException

    worker = executor.PrivateBrowser(None)
    try:
        worker.pending = ("POST", "https://fixture.test/send", {"email": "avery"})
        with pytest.raises(HTTPException):
            worker._document("POST", url, body)
        assert worker.pending is None and not site.seen
    finally:
        worker.close()


def test_missing_worker_never_falls_back_to_api(monkeypatch):
    def unavailable(*args):
        raise FileNotFoundError

    monkeypatch.setattr(executor, "connect", unavailable)
    with pytest.raises(Refused):
        executor.PrivateBrowser(None)


def test_peer_uid_must_match(tmp_path):
    import os

    path = str(tmp_path / "renderer")
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(path)
        listener.listen()
        with pytest.raises(OSError, match="identity"):
            worker_socket.connect(path, os.getuid() + 1)
