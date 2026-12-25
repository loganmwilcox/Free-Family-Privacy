"""Reviewed, public, anonymous form checks. No household inputs or write authority."""

import hashlib
import json
from urllib.parse import urlsplit

from app.workflows.web import PROGRAMS

# Controls include optional and agent fields so a new disclosure triggers review.
# A match does not authorize those controls. Only the request recipes can send.
FORMS = {
    "whitepages": {
        "url": "https://www.whitepages.com/suppression-requests",
        "form": "div.container",
        "by_id": True,
        "heading": "Opt-out of Whitepages",
        "progress": "Step 1 of 5",
        "controls": ["suppression-requests-person-url"],
        "button": "Next",
    },
    "peoplefinders": {
        "url": "https://www.peoplefinders.com/opt-out",
        "form": "form",
        "controls": ["url", "email", "__RequestVerificationToken"],
        "button": "Send Request",
        "post": "/opt-out",
    },
    "spokeo": {
        "url": "https://www.spokeo.com/optout",
        "form": 'form[name="optout-form"]',
        "controls": ["url", "email"],
        "button": "OPT OUT",
        "verification": ".g-recaptcha",
        "client_only": True,
    },
    "fastpeoplesearch": {
        "url": "https://www.fastpeoplesearch.com/removal",
        "form": "form#optout-start",
        "controls": [
            "am",
            "agentFirstname",
            "agentLastname",
            "agentEmail",
            "firstname",
            "middlename",
            "lastname",
            "email",
            "legal",
        ],
        "button": "Submit",
        "post": "/optout-start-submitted",
    },
    "usphonebook": {
        "url": "https://www.usphonebook.com/removal",
        "form": "form#verifyEmailForm",
        "controls": [
            "_token",
            "user-type",
            "subject-firstname",
            "subject-middlename",
            "subject-lastname",
            "subject-email",
            "agent-firstname",
            "agent-lastname",
            "agent-email",
            "agreement",
        ],
        "button": "Begin Removal Process",
        "post": "/removal",
    },
    "thatsthem": {
        "url": "https://thatsthem.com/optout",
        "form": "form[x-data]",
        "controls": ["name", "street", "city", "state", "zip", "email", "phone"],
        "endpoint": "/optout",
    },
}


def contract(site):
    if site in FORMS:
        return hashlib.sha256(json.dumps(FORMS[site], sort_keys=True).encode()).hexdigest()


def inspection(site):
    from app.routes import guided

    form = FORMS[site]
    start = next(r["url"] for r in guided() if r["id"] == site)
    rule = PROGRAMS.get(site)
    if form["url"] != start or (rule and (not rule.active() or rule.start != start)):
        raise ValueError
    return dict(
        start=start,
        hosts=[urlsplit(start).hostname],
        inspection=form,
        scripts=list(rule.scripts) if rule else [],
    )
