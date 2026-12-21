import json
from types import SimpleNamespace

import pytest

from app import advice
from app.config import settings

CASE = SimpleNamespace(
    progress="prepared",
    health="healthy",
    exposure="confirmed",
    verification="unverified",
    email="private@example.test",
)


@pytest.mark.parametrize(
    "output",
    [
        "down",
        "{}",
        "oversize",
        '{"topic":"fabricated"}',
        '{"topic":"scope","send":true}',
        '{"topic":"scope"}',
    ],
)
def test_untrusted_model_can_only_rank_eligible_notes(monkeypatch, output):
    class Connection:
        def __init__(self, host, port, timeout):
            assert host == "127.0.0.1" and port == 11434 and timeout <= 2

        def request(self, method, path, body, headers):
            assert method == "POST" and path == "/api/chat"
            assert CASE.email not in body
            if output == "down":
                raise OSError

        def getresponse(self):
            payload = json.dumps({"message": {"content": output}}).encode()
            return SimpleNamespace(
                status=200, read=lambda n: b"x" * n if output == "oversize" else payload
            )

        def close(self):
            pass

    monkeypatch.setattr(advice.http.client, "HTTPConnection", Connection)
    monkeypatch.setattr(settings, "ai_model", "local:1")
    fallback = advice.guidance(CASE)
    assert fallback["source"] == "rules"
    monkeypatch.setattr(settings, "ai", True)
    result = advice.guidance(CASE)
    if output == '{"topic":"scope"}':
        assert result == {"source": "local_model", "message": advice.NOTES["scope"]}
    else:
        assert result == fallback


def test_refuse_non_loopback_models(monkeypatch):
    monkeypatch.setattr(settings, "ai", True)
    monkeypatch.setattr(settings, "ai_origin", "https://service.invalid")
    monkeypatch.setattr(settings, "ai_model", "local")
    monkeypatch.setattr(
        advice.http.client, "HTTPConnection", lambda *a, **k: pytest.fail("no request")
    )
    assert advice.guidance(CASE)["source"] == "rules"
