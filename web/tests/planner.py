"""Static archive and local-only mobile browser regression, including offline reopen."""

import functools
import shutil
import sys
import threading
import zipfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from accessibility import AXE, inspect
from playwright.sync_api import Error, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.build_planner import build  # noqa: E402


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def run(directory):
    public = directory / "site"
    with zipfile.ZipFile(build(public)) as archive:
        assert archive.testzip() is None
        assert all("Avery" not in name for name in archive.namelist())
        assert "notices.txt" in archive.namelist()
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(public)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            context = browser.new_context(permissions=["clipboard-read", "clipboard-write"])
            page = context.new_page()
            page.set_default_timeout(10000)
            page.set_viewport_size({"width": 1200, "height": 920})
            try:
                page.goto((public / "index.html").as_uri())
                assert page.locator("#service option").count() > 1000
                print("PASS · direct file")
            except Error as exc:
                if "ERR_BLOCKED_BY_ADMINISTRATOR" not in str(exc):
                    raise
                print("SKIP · direct file blocked by managed Chromium policy")
            page.close()
            page = context.new_page()
            page.set_default_timeout(10000)
            page.set_viewport_size({"width": 1200, "height": 920})
            page.goto(origin + "/index.html")
            page.evaluate("navigator.serviceWorker.ready.then(()=>true)")
            page.evaluate(AXE.read_text())
            assert not inspect(page, "Desktop planner")
            if "--capture" in sys.argv:
                page.screenshot(path=str(directory.parent / "planner.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            page.get_by_label("Find a service").fill("fastpeoplesearch")
            page.locator("#service").select_option(index=1)
            page.get_by_label("Full name").fill("Avery Example")
            page.get_by_label("Email address").fill("avery@example.test")
            page.get_by_role("button", name="Copy request").press("Enter")
            page.get_by_text("Copied.", exact=False).wait_for()
            assert "Avery Example" in page.evaluate("navigator.clipboard.readText()")
            with page.expect_download() as download:
                page.get_by_text("Calendar reminder").click()
            assert b"Avery" not in download.value.path().read_bytes()
            page.locator("summary").click()
            phrase = "Fictional Passphrase for this test"
            page.locator("#password").fill(phrase)
            with page.expect_download() as download:
                page.locator("#download").click()
            plan = download.value.path()
            assert b"Avery" not in plan.read_bytes()
            page.locator("#clear").click()
            assert "Avery" not in page.locator("body").inner_text()
            page.locator("summary").press("Enter")
            page.locator("#file").set_input_files(plan)
            page.locator("#password").fill(phrase)
            page.locator("#open").click()
            page.get_by_text("Draft opened.", exact=False).wait_for()
            assert "Avery Example" in page.locator("#letter").inner_text()
            assert not inspect(page, "Mobile planner")
            assert page.evaluate("localStorage.length+sessionStorage.length") == 0
            assert page.evaluate("""async()=>{const c=await caches.open((await caches.keys())[0])
            const reqs=await c.keys()
            return reqs.length===7 && reqs.every(r=>!r.url.includes('?')) &&
             (await Promise.all(reqs.map(async r=>!(await (await c.match(r)).text()).includes('Avery Example')))).every(Boolean)}""")
            context.set_offline(True)
            page.reload()
            assert page.locator("#service option").count() > 1000
            assert not page.locator("#person").input_value()
            page.add_init_script("Date.now=()=>Date.parse('2030-01-01')")
            page.reload()
            assert "Outdated snapshot" in page.locator("#fresh").inner_text()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print(
        "PASS · offline reopen, keyboard, mobile, axe, copy, clear, encrypted round trip, generic calendar, cache contents"
    )


if __name__ == "__main__":
    with TemporaryDirectory(dir=Path.cwd().parent) as directory:
        run(Path(directory))
