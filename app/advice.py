"""Local, optional prioritization of an eligible evidence caveat. No model tool calls."""

import http.client
import json
import re

from pydantic import BaseModel, ConfigDict, Field

from app.config import settings

NOTES = {
    "blocked": "The last check was incomplete. Resolve the access or integration problem before drawing a conclusion.",
    "match": "Review possible conflicts against your own records. A shared address or name cannot authorize a request.",
    "evidence": "Check both the original listing and a fresh search on separate occasions. A response alone cannot verify disappearance.",
    "terms": "Before granting permission, inspect the destination, identifiers and scope. Stop if a form requests anything else.",
    "waiting": "Check the dedicated mailbox for the expected response. Do not resend a request while its outcome is uncertain.",
    "relisted": "Compare the new listing with previous evidence and check the controller's cooldown before considering another request.",
    "scope": "Evidence on one surface says nothing about commercial databases or sale restrictions. Review those separately.",
    "exposure": "Prioritize confirmed public exposures and disclosing the fewest identifiers possible.",
}


def eligible(case):
    result = []
    if case.health != "healthy" or case.progress == "suspended":
        result.append("blocked")
    if case.exposure in ("possible", "unknown", "disputed"):
        result.append("match")
    if case.exposure == "reappeared":
        result.append("relisted")
    if case.progress in ("submitted", "authorized"):
        result.append("waiting" if case.progress == "submitted" else "terms")
    if case.progress == "prepared":
        result.append("terms")
    if case.verification != "verified":
        result.append("evidence")
    if case.exposure == "confirmed":
        result.append("exposure")
    result.append("scope")
    return result


class Choice(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    topic: str = Field(pattern=r"^[a-z]{1,16}$")


def _ask(topics):
    if settings.ai_origin != "http://127.0.0.1:11434" or not re.fullmatch(
        r"[A-Za-z0-9.:-]{1,72}", settings.ai_model
    ):
        raise ValueError("Only a configured loopback model can be used")
    # Only constants are sent. The vault, identifiers, URLs, notes, raw correspondence,
    # broker identity, case ID, prompt fragments and household metadata stay in-process.
    request = {
        "model": settings.ai_model,
        "stream": False,
        "format": Choice.model_json_schema(),
        "options": {"temperature": 0, "num_predict": 32},
        "messages": [
            {
                "role": "system",
                "content": "Select the highest priority caution for a privacy case. Prefer blocked checks or mistaken identity over further processing. Return one eligible topic as JSON.",
            },
            {"role": "user", "content": json.dumps({k: NOTES[k] for k in topics})},
        ],
    }
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=2)
    try:
        conn.request("POST", "/api/chat", json.dumps(request), {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError
        data = response.read(16385)
        if len(data) > 16384:
            raise ValueError
        choice = Choice.model_validate_json(json.loads(data)["message"]["content"])
        if choice.topic not in topics:
            raise ValueError
        return choice.topic
    finally:
        conn.close()


def guidance(case):
    topics = eligible(case)
    if settings.ai and len(topics) > 1:
        try:
            return {"message": NOTES[_ask(topics)], "source": "local_model"}
        except (
            ValueError,
            KeyError,
            TypeError,
            RecursionError,
            OSError,
            http.client.HTTPException,
        ):
            pass
    return {"message": NOTES[topics[0]], "source": "rules"}
