"""Test-only process entry point. Pin every browser connection to the TLS stand-in."""

import shutil
import sys

from tools.privacy_browser import Gate
from tools.reviewed_browser import ReviewedBrowser, serve


def local(channel):
    return ReviewedBrowser(
        channel,
        Gate(lambda _: [("127.0.0.1", int(sys.argv[1]))]),
        launch=dict(executable_path=shutil.which("chromium"), chromium_sandbox=False),
        context=dict(ignore_https_errors=True),
    )


if __name__ == "__main__":
    serve(local)
