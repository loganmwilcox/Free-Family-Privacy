"""Test-only bridge from a local TLS fixture dispatcher to its Compose renderer."""

import os
import socket
import subprocess
import sys


def packaged():
    if os.getenv("FP_TEST_PACKAGED_RENDERER") != "1":
        return False
    if not os.getenv("COMPOSE_PROJECT_NAME", "").startswith("fp-test-"):
        raise RuntimeError("Use an isolated fp-test- Compose project.")
    return True


def open_renderer(processes):
    parent, child = socket.socketpair()
    with child:
        if packaged():
            command = ["docker", "compose", "exec", "-T", "executor", "python", "-u", "-c", BRIDGE]
            process = subprocess.Popen(command, stdin=child, stdout=child)
        else:
            process = subprocess.Popen(
                [sys.executable, "-m", "tests.reviewed_pipe", str(child.fileno())],
                pass_fds=(child.fileno(),),
            )
        processes.append(process)
    return parent


# The executor image has the production socket client, no test dependencies.
# Only the renderer socket is opened. The relay never sees a fixture address.
BRIDGE = """
import sys
from tools.worker_socket import FRAME, RENDER, connect
with connect(RENDER, 11001) as sock, sock.makefile("rb") as replies:
    sock.settimeout(100)
    while packet := sys.stdin.buffer.readline(FRAME + 1):
        assert packet.endswith(b"\\n")
        sock.sendall(packet)
        answer = replies.readline(FRAME + 1)
        if not answer:
            break
        assert answer.endswith(b"\\n")
        sys.stdout.buffer.write(answer)
"""
