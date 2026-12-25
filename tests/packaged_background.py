"""Run with Python 3.12 in the project's test venv on an isolated fp-test- stack."""

import os
import re
import shutil
import subprocess
import sysconfig
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread


def launch():
    project = os.environ["COMPOSE_PROJECT_NAME"]
    if not re.fullmatch("fp-test-[a-z0-9-]+", project):
        raise SystemExit("Use a disposable fp-test- project only")
    image = subprocess.check_output(
        ["docker", "compose", "images", "-q", "executor"], text=True
    ).strip()
    if not re.fullmatch("(?:sha256:)?[a-f0-9]{12,64}", image):
        raise SystemExit("Expected one local executor image")
    source = Path(sysconfig.get_path("purelib"))
    with TemporaryDirectory() as directory:
        root = Path(directory)
        # Test runner dependencies only. Use /srv/app from the installed image.
        for package in (
            "_pytest",
            "pytest",
            "pluggy",
            "iniconfig",
            "packaging",
            "pygments",
            "playwright",
            "greenlet",
        ):
            shutil.copytree(
                source / package,
                root / package,
                ignore=shutil.ignore_patterns("driver", "__pycache__"),
            )
        shutil.copy(source / "py.py", root)
        for metadata in source.glob("pytest-*.dist-info"):
            shutil.copytree(metadata, root / metadata.name)
        (root / "tests").mkdir()
        for name in (
            "packaged_background",
            "conftest",
            "test_recurring_listing",
            "test_removal_replay",
            "test_web_visits",
            "renderer_pipe",
            "formsite",
            "mailserver",
        ):
            shutil.copy(Path("tests") / (name + ".py"), root / "tests")
        (root / "tools").mkdir()
        for name in ("reviewed_https", "live_browser"):
            shutil.copy(Path("tools") / (name + ".py"), root / "tools")
        subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "--read-only",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--tmpfs",
                "/tmp:rw,nodev,nosuid,noexec,size=64m",
                "--user",
                f"{os.getuid()}:{os.getgid()}",
                "--group-add",
                "11001",
                "--mount",
                f"type=bind,src={root},dst=/checks,readonly",
                "--mount",
                f"type=volume,src={project}_render_socket,dst=/run/render,readonly",
                "-e",
                "PYTHONPATH=/srv:/checks",
                "-e",
                "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
                image,
                "python",
                "-m",
                "pytest",
                "-p",
                "no:cacheprovider",
                "--tb=short",
                "-qs",
                "/checks/tests/packaged_background.py",
            ],
            check=True,
        )


if __name__ == "__main__":
    launch()
else:
    from tests.test_recurring_listing import grant, home, inbox, replay  # noqa: F401


def test_background(db, grant, inbox, monkeypatch):
    from app import courier, visit_mail, visit_worker, visits
    from app import db as database
    from tests import renderer_pipe
    from tests import test_recurring_listing as site_data
    from tests import test_removal_replay as sample
    from tools.worker_socket import RENDER, connect

    assert Path(visits.__file__).is_relative_to("/srv/app")
    assert not Path("/run/secrets").exists() and not Path("/run/relay").exists()
    monkeypatch.setattr(renderer_pipe, "open_renderer", lambda _: connect(RENDER, 11001))
    row, site, _ = grant
    stop = Event()
    worker = Thread(target=visit_worker.loop, args=(stop,), daemon=True)
    # Only the fictional service clock changes. No web server or session is running.
    at = database.now()
    for module in (visits, visit_mail, database):
        monkeypatch.setattr(module, "now", lambda: at)
    worker.start()
    deadline = time.monotonic() + 160
    mail_sent = False
    try:
        while time.monotonic() < deadline:
            db.refresh(row)
            state = row.state
            due = row.until
            db.commit()
            if state == "queued":
                at = max(at, due)
            if state == "pending_mail" and not mail_sent:
                assert len(site.posts()) == 1
                inbox.receive(sample.message(sent=at))
                courier.cycle()
                mail_sent = True
            elif state == "verification_pending":
                assert len(site.posts()) == 2 and mail_sent
                site.pages["/person/river-fixture"] = site_data.GONE
                site.pages["/find"] = site_data.HEADING + site_data.EMPTY
                at = max(at, due)
            elif state == "verified_absent":
                d = visits.read(row)
                assert len(d["rounds"]) == 2 and d["verified"] == 1 and not d.get("interventions")
                assert len(site.posts()) == 2
                print(
                    "Packaged background trial passed. One request, one authenticated continuation, two absence rounds, no logged-in user."
                )
                return
            else:
                assert state in ("running", "queued", "admitted", "pending_mail")
            time.sleep(0.5)
        raise AssertionError("Background trial timed out")
    finally:
        stop.set()
        worker.join(timeout=30)
