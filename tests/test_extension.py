"""The browser helper: what it accepts, fills and refuses, on a synthetic page."""

import json
import shutil
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).parent.parent / "extension"
CORE = (ROOT / "core.js").read_text()
# Page fixtures are served in memory. Nothing may leave the browser, favicons included.
OFFLINE = ["--no-sandbox", "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
PACKAGE = {
    "family_privacy_helper": 1,
    "fields": [
        {"kind": "first_name", "value": "Avery"},
        {"kind": "last_name", "value": "Bennett"},
        {"kind": "email", "value": "avery@mail.test"},
        {"kind": "state", "value": "Oregon"},
        {"kind": "phone", "value": "555-0100"},
        {"kind": "ssn", "value": "never"},
    ],
    "sites": [
        {"name": "Atlas", "url": "https://www.atlas.test/optout"},
        {"name": "Plain", "url": "http://plain.test/"},
        {"name": "Script", "url": "javascript:alert(1)"},
    ],
}
FORM = """<form onsubmit="window.sent = true; return false">
  <label>First name <input name="fname"></label><label>Last <input id="lastName"></label>
  <input type="email" placeholder="Email"><input name="full_name" value="Already here">
  <label>State <select name="state"><option value="">Pick<option value="OR">Oregon</select></label>
  <input name="phone"><input type="password" name="email_password">
  <input name="ssn" aria-label="Social security number"><input name="card_name">
  <input name="captcha"><input type="checkbox" name="agree">
  <input name="email" style="display:none" class="trap">
  <input name="last_name" style="position:absolute;left:-9999px" class="trap">
  <input name="first_name" style="opacity:0" class="trap"><button>Send</button></form>"""


@pytest.fixture(scope="module")
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which("chromium"), args=OFFLINE)
        page = browser.new_context().new_page()
        page.route("**/*", lambda route: route.fulfill(body=FORM, content_type="text/html"))
        yield page
        browser.close()


def test_permissions_stay_minimal():
    manifest = json.loads((ROOT / "manifest.json").read_text())
    assert set(manifest["permissions"]) == {"activeTab", "scripting", "storage"}
    for key in ("host_permissions", "background", "content_scripts", "externally_connectable"):
        assert key not in manifest
    code = CORE + (ROOT / "popup.js").read_text()
    for word in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "innerHTML", ".submit("):
        assert word not in code
    assert "storage.local" not in code and "storage.sync" not in code


def test_package_and_site_checks(page):
    page.goto("https://atlas.test/")
    page.evaluate(CORE + ";Object.assign(window, {parsePackage, matchSite})")
    kit = page.evaluate("t => parsePackage(t)", json.dumps(PACKAGE))
    assert [s["name"] for s in kit["sites"]] == ["Atlas"]
    assert "never" not in json.dumps(kit)
    match = "([u, s]) => matchSite(u, s)?.name || null"
    for url, name in {
        "https://atlas.test/x": "Atlas",
        "https://remove.atlas.test/": "Atlas",
        "http://atlas.test/": None,
        "https://notatlas.test/": None,
        "https://atlas.test.evil.test/": None,
        "about:blank": None,
    }.items():
        assert page.evaluate(match, [url, kit["sites"]]) == name, url
    for bad in ("", "{}", "null", '{"family_privacy_helper":1,"fields":[],"sites":[]}'):
        assert page.evaluate("t => {try {parsePackage(t)} catch {return true}}", bad)


def test_fills_only_visible_empty_expected_fields(page):
    page.goto("https://atlas.test/")
    details = [f for f in PACKAGE["fields"] if f["kind"] not in ("phone", "ssn")]
    page.evaluate(CORE + ";window.fillPage = fillPage; 0")
    done = page.evaluate("d => fillPage(d)", details)
    assert sorted(done) == ["email", "first_name", "last_name", "state"]
    values = page.evaluate(
        "Object.fromEntries([...document.querySelectorAll('input:not(.trap),select')]"
        ".map(e => [e.name || e.id || e.type, e.type === 'checkbox' ? e.checked : e.value]))"
    )
    assert values == {
        "fname": "Avery",
        "lastName": "Bennett",
        "email": "avery@mail.test",
        "full_name": "Already here",
        "state": "OR",
        "phone": "",
        "email_password": "",
        "ssn": "",
        "card_name": "",
        "captcha": "",
        "agree": False,
    }
    assert page.evaluate("[...document.querySelectorAll('.trap')].every(e => !e.value)")
    assert page.evaluate("window.sent === undefined")


def test_popup_flow_starts_private_details_unticked(page):
    # The browser's own toolbar click cannot be automated, so its API is stubbed.
    stub = """
      const box = {}; window.calls = []; window.tab = {id: 7, url: 'https://atlas.test/optout'};
      window.chrome = {
        storage: {session: {
          get: async () => ({...box}), set: async (v) => void Object.assign(box, v),
          clear: async () => { for (const k in box) delete box[k]; }}},
        tabs: {query: async () => [window.tab], create: async (t) => void calls.push(t.url)},
        scripting: {executeScript: async (o) => { calls.push(o.args[0]); return [{result: ['email']}]; }},
      };"""
    popup = page.context.new_page()
    popup.route(
        "**/*",
        lambda route: route.fulfill(path=ROOT / (route.request.url.rsplit("/", 1)[1])),
    )
    popup.add_init_script(stub)
    popup.goto("https://helper.test/popup.html")
    popup.get_by_label("Copied package").fill("nonsense")
    popup.get_by_role("button", name="Load").click()
    popup.get_by_text("not a package").wait_for()
    popup.get_by_label("Copied package").fill(json.dumps(PACKAGE))
    popup.get_by_role("button", name="Load").click()
    popup.get_by_text("This page: Atlas").wait_for()
    assert popup.get_by_label("Email: avery@mail.test").is_checked()
    assert not popup.get_by_label("Phone: 555-0100").is_checked()
    popup.get_by_role("button", name="Open approved page").click()
    popup.wait_for_function("calls.length === 1")
    assert popup.evaluate("calls[0]") == "https://www.atlas.test/optout"
    popup.evaluate("window.tab = {id: 8, url: 'https://elsewhere.test/'}")
    popup.get_by_role("button", name="Fill this page").click()
    popup.get_by_text("not on your list").wait_for()
    assert popup.evaluate("calls.length") == 1
    popup.evaluate("window.tab = {id: 7, url: 'https://www.atlas.test/optout'}")
    popup.get_by_role("button", name="Fill this page").click()
    popup.get_by_text("Filled: email.").wait_for()
    assert "phone" not in [f["kind"] for f in popup.evaluate("calls[1]")]
    popup.get_by_label("Copied package").wait_for()
    popup.get_by_label("Copied package").fill(json.dumps(PACKAGE))
    popup.get_by_role("button", name="Load").click()
    popup.get_by_role("button", name="Forget my details").click()
    popup.get_by_label("Copied package").wait_for()


def test_scoped_handoff_expires_and_refuses_drift(page):
    import time

    page.goto("https://www.atlas.test/optout")
    page.evaluate(CORE + "; Object.assign(window, {parsePackage, matchSite, fillPage})")
    expires = int(time.time()) + 150
    body = dict(
        family_privacy_helper=2,
        expires=expires,
        sites=PACKAGE["sites"][:1],
        fields=PACKAGE["fields"][2:3],
    )
    parse = "t => {try{return parsePackage(t)}catch{return null}}"
    kit = page.evaluate(parse, json.dumps(body))
    assert kit and kit["expires"] == expires
    for invalid in (
        {"expires": 1},
        {"fields": PACKAGE["fields"]},
        {"sites": PACKAGE["sites"]},
        {"sites": [{"url": "https://atlas.test/x?bad=1", "name": "Test"}]},
    ):
        assert page.evaluate(parse, json.dumps(body | invalid)) is None
    for url in (
        "https://www.atlas.test/other",
        "https://atlas.test/optout",
        "https://www.atlas.test/optout?source=x",
    ):
        assert not page.evaluate("([url,k])=>!!matchSite(url,k.sites)", [url, kit])
    no_fill = page.evaluate("k => fillPage(k.fields,'https://www.atlas.test/x',k.expires)", kit)
    assert no_fill == [] and page.locator("input[type=email]").input_value() == ""
    assert page.evaluate("k=>fillPage(k.fields,location.href,1)", kit) == []
    page.evaluate("document.querySelector('form').action='https://other.test/'")
    assert page.evaluate("k=>fillPage(k.fields,location.href,k.expires)", kit) == []
    page.evaluate("document.querySelector('form').removeAttribute('action')")
    # A default GET form would put the approved address in the URL.
    fill = "k=>fillPage(k.fields,location.href,k.expires)"
    assert page.evaluate(fill, kit) == []
    page.evaluate("document.querySelector('form').method='post'")
    assert page.evaluate(fill, kit) == []  # Unexpected credential prompt.
    page.evaluate("document.querySelector('input[type=password]').remove()")
    page.evaluate("document.querySelector('button').setAttribute('formmethod','get')")
    assert page.evaluate(fill, kit) == []
    page.evaluate("document.querySelector('button').removeAttribute('formmethod')")
    result = page.evaluate(fill, kit)
    assert (
        result == ["email"] and page.locator("input[type=email]").input_value() == "avery@mail.test"
    )
    assert not page.evaluate("window.sent")
    assert page.locator("[data-family-review]").count() > 0
