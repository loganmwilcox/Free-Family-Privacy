"""Headed replay through packaged Unix IPC. No request can reach the relay."""

import base64
import json
import time

from app.workflows.web import PROGRAMS
from tools.worker_socket import RENDER, connect, exchange

r = PROGRAMS["intelius"]
html = f"""<form><h3>Enter your email address</h3><input name=login-email type=email>
<input type=checkbox name=consent id=c><label for=c>{r.terms}</label>
<button type=submit>Continue</button></form>
<script>document.querySelector('form').onsubmit=async e=>{{
e.preventDefault(); await fetch('{r.steps[4].post}',{{method:'POST',
body:JSON.stringify({{email:document.querySelector('input').value}})}});
document.body.innerText='{r.success}';}}</script>"""
packet = {"program": r.model_dump(mode="json"), "storage": None, "watch": True}
posted = 0
with connect(RENDER, 11001) as sock:
    for _ in range(32):
        msg = exchange(sock, packet, time.monotonic() + 40, 1048576)
        packet = {}
        if msg["op"] == "step":
            packet = {"fields": {"email": "river@example.test"} if msg["index"] == 2 else {}}
        elif msg["op"] == "network":
            q = msg["request"]
            if q["method"] == "POST":
                assert q["url"] == r.steps[4].post and json.loads(base64.b64decode(q["body"])) == {
                    "email": "river@example.test"
                }
                posted += 1
            packet = dict(
                status=200,
                headers={"content-type": "text/html", "access-control-allow-origin": "*"},
                body=base64.b64encode((html if q["url"] == r.start else "{}").encode()).decode(),
            )
        elif msg["op"] == "result":
            assert msg["signal"] == "verification_email" and posted == 1
            sock.sendall(b"{}\n")
            print("Headed fixture passed")
            break
        else:
            assert msg["op"] == "screen" and msg["image"]
    else:
        raise AssertionError
