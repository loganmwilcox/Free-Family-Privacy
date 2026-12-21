"""Browser surface under test: approved disclosure → offline site → intercepted receipt."""

import shutil
from io import BytesIO

import pytest
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright
from pydantic import ValidationError

from app.workflows import browser, directory
from app.workflows.recipes import SITES, Recipe


@pytest.mark.parametrize(
    "url",
    [
        "http://atlas.test/suppress",
        "https://other.test/suppress",
        "https://atlas.test@127.0.0.1/suppress",
        "http://169.254.169.254/latest/meta-data",
        "https://atlas.test/suppress?redirect=evil",
        "https://atlas.test:444/suppress",
    ],
)
def test_browser_task_rejects_unapproved_destination_before_launch(url):
    with pytest.raises(directory.ChangedSite):
        browser.exercise(
            None,
            "demo-atlas",
            url,
            {"email": "avery@example.test", "listing_url": "https://atlas.test/listing/a-1"},
        )


@pytest.mark.parametrize(
    "change",
    [
        {"controller": "elsewhere"},
        {"arguments": ["extra"]},
        {"required_fields": ("email", "birth_date")},
        {"channel": "shell"},
    ],
)
def test_untrusted_spec_cannot_expand_privileges(change):
    with pytest.raises(ValidationError):
        Recipe.model_validate({**SITES["demo-atlas"].model_dump(), **change})


def test_playwright_offline_form_and_redacted_screenshot():
    rule = SITES["demo-atlas"]
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(
            executable_path=shutil.which("chromium"), args=["--disable-background-networking"]
        )
        try:

            def execute(email):
                return browser.exercise(
                    chromium,
                    rule.brand,
                    rule.destination,
                    {"email": email, "listing_url": "https://atlas.test/listing/a-1"},
                )

            a = execute("avery@example.test")
            b = execute("jordan@example.test")
            assert a.submitted_fields == ("email", "listing_url")
            assert a.redacted_png.startswith(b"\x89PNG")
            # The two forms differ only in their input values, which are fully masked.
            # Compare pixels, not PNG bytes. Anti-aliasing may move by a shade between
            # runs. A character showing through the mask changes far more than that.
            first, second = (Image.open(BytesIO(r.redacted_png)).convert("RGB") for r in (a, b))
            assert first.size == second.size
            change = ImageChops.difference(first, second)
            worst = max(high for _, high in change.getextrema())
            assert worst <= 8, f"Masked forms differ by {worst} at {change.getbbox()}"
        finally:
            chromium.close()
