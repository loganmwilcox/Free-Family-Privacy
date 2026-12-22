"""Run via stdin inside a disposable dispatcher. Never contact a public URL."""

import base64

from app import executor
from app.workflows.reviewed import Inspection
from tools.worker_socket import RELAY, connect

# Scope checks are exercised against the real database in test_reviewed_stack.py.
rule = Inspection().model_dump(mode="json")
url = rule["origin"] + rule["open"]
seen = []
html = b"""<body><script src='https://invalid.test/a.js'></script>
<style>form{display:none}</style>
<v-opt-out><template v-slot:form-content><form method=post action=/opt-out>
<input name=url data-val-required=yes><input name=email data-val-required=yes>
<button>Send Request</button><input type=hidden name=__RequestVerificationToken>
</form></template></v-opt-out>"""


class Fixture:
    def call(self, action, packet=None, **options):
        if action == "claim":
            return dict(destination=url, workflow=rule)
        assert action == "result" and options == dict(
            outcome="owner_submission_required", receipt=None
        )
        return dict(recorded=options["outcome"])

    def recheck(self, packet, method):
        assert packet["destination"] == url and method == "GET"


def offline(destination, fields):
    assert destination == url and fields is None and not seen
    seen.append("GET")
    return dict(status=200, body=base64.b64encode(html).decode("ascii"))


with connect(RELAY, 11002):
    pass
executor.document = offline
browser = executor.PrivateBrowser(Fixture())
try:
    result = browser.advance()
    if result != "owner_submission_required" or seen != ["GET"]:
        raise RuntimeError("Unexpected renderer result")
finally:
    browser.close()
print("PASS · packaged Chromium, restricted sockets and offline handoff")
