"""Private stdio pairing against a disposable Compose demo. No external destinations."""

import io
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.browser_client import Client, review  # noqa: E402


def run(origin):
    if not re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{2,4}", origin) or not os.environ.get(
        "COMPOSE_PROJECT_NAME", ""
    ).startswith("fp-test-"):
        raise ValueError("Use a disposable fp-test-* demo")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.getenv("CHROMIUM_PATH") or shutil.which("chromium")
        )
        page = browser.new_page(
            service_workers="block", reduced_motion="reduce", viewport={"width": 390, "height": 844}
        )
        page.set_default_timeout(8000)
        assert page.request.get(origin + "/api/session", max_redirects=0).json()["demo"]
        issues = []

        def local(r):
            if r.request.url.startswith(origin + "/"):
                return r.continue_()
            issues.append("Unexpected network request")
            r.abort()

        page.route("**/*", local)
        page.on("pageerror", lambda _: issues.append("Page error"))
        page.goto(origin + "/#action-center", wait_until="networkidle")
        page.get_by_text("Set up browser tasks", exact=True).click()
        page.get_by_label("Who does the work").select_option("agent")
        audience = "test-reviewer"
        page.get_by_label("Name for this agent").fill(audience)
        page.get_by_label("What to do").select_option("research")
        for label in ("Atlas Search", "Elm Pages"):
            page.get_by_label(label, exact=True).check()

        def click(label):
            page.get_by_role("button", name=label, exact=True).click()

        click("Review session")
        page.get_by_label("I approve").check()
        click("Start session")
        shown, code = page.locator("pre.source").inner_text().split(":")
        assert shown == audience and len(code) == 43
        command = [
            "docker",
            "compose",
            "exec",
            "-T",
            "-e",
            "FP_AGENT_TOKEN",
            "-e",
            "FP_AGENT_AUDIENCE",
            "api",
            "python",
            "-m",
            "app.agent",
        ]
        with subprocess.Popen(
            command,
            env=dict(os.environ, FP_AGENT_TOKEN=code, FP_AGENT_AUDIENCE=audience),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as proc:
            client = Client(proc.stdout, proc.stdin)
            assert client.tools == {"browser_claim", "browser_result"}
            output = io.StringIO()
            review(client, io.StringIO("c\nr\n"), output)
            assert output.getvalue().count(".test/search") == 2 and "@" not in output.getvalue()
            proc.stdin.close()
            assert proc.wait(timeout=15) == 0
        expect(page.locator("pre.source")).to_have_count(0, timeout=12000)
        expect(page.get_by_text("Form changed", exact=True).first).to_be_visible()
        click("Revoke session")
        expect(page.get_by_text("Set up browser tasks", exact=True)).to_be_visible()
        assert not issues
        browser.close()
    print(
        "Passed mobile pairing, two tasks over Compose stdio, exception isolation and revocation."
    )


if __name__ == "__main__":
    run(sys.argv[1])
