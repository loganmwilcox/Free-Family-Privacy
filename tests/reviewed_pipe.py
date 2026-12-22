"""Real renderer protocol, test-only Chromium launch options."""

import shutil
import socket
import sys

from tools.reviewed_browser import serve

if __name__ == "__main__":
    with socket.socket(fileno=int(sys.argv[1])) as sock:
        serve(sock, launch=dict(executable_path=shutil.which("chromium"), chromium_sandbox=False))
