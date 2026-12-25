"""Dated research leads only. No runtime workflow imports this module."""

REVIEWED = "2026-12-22"
# Each entry describes what must be proved independently. The two browser
# samples had different access. Never infer a challenge from a policy refusal.
RENDERED = {
    "intelius": "login",
    "optery-22236": "listing_and_email",
    "optery-21374": "alternative_searches",
}
GAPS = {
    "fastpeoplesearch": "Inspect the attestation, self fields and Turnstile. Verify the listing step after the email gate.",
    "truepeoplesearch": "Establish whether the authenticated message starts selection or confirms a selected record.",
    "usphonebook": "Check the self agreement and sender. Inspect which phone or address inputs the emailed form needs.",
    "optery-21234": "Distinguish a mail-gated removal form from a later confirmation. Reject the first message as a receipt.",
    "optery-21212": "Pin consent and row selection. Reject a sibling row and require a final receipt after mail.",
    "peoplefinders": "Inspect Vue interception of the listing form, then bind the verification link and listing receipt.",
    "thatsthem": "Confirm address and phone necessity, the dynamic write and per-record receipt before disclosure.",
    "familytreenow": "Resolve email order and any representation clause before choosing a row.",
    "clustrmaps": "Bind the property URL and person-specific selection. Exclude other residents and prove the final send.",
    "spokeo": "Check the JSON transport and challenge. Bind a distinct link and receipt per URL, separately from AnyWho.",
    "optery-21232": "Prove the AnyWho controller and receipt independently of a Spokeo listing.",
    "beenverified": "Match the selected listing to the named brand in the email and receipt.",
    "whitepages": "Pin steps 2–5 after the profile URL. Verify the phone gate and premium visibility separately.",
    "intelius": "Keep sign-in separate. Verify each brand after identity and suppression controls.",
    "radaris": "Resolve control and revalidate the destination before disclosing anything.",
    "mylife": "Distinguish code and link variants. Establish whether birth year is necessary.",
    "optery-21237": "Resolve the additional catalog ID. Never extend the approved group to accommodate it.",
    "optery-21224": "Identify the required follow-up inputs and receipt after mail validation.",
    "optery-21436": "Match selection to the recipient and establish whether the email confirms or continues.",
    "optery-22236": "Verify the listing POST, challenge outcome, sender, link lifetime and final confirmation independently.",
    "optery-21374": "Prove selection after the smallest approved search. No observed removal or receipt.",
}
CONFLICTS = {
    "fastpeoplesearch",
    "truepeoplesearch",
    "peoplefinders",
    "familytreenow",
    "mylife",
    "usphonebook",
    "intelius",
}
HISTORICAL = {
    "truepeoplesearch": "archived access challenge",
    "familytreenow": "archived access challenge",
    "optery-22236": "earlier HTTP 202 and later visible checkbox",
    "optery-21374": "earlier HTTP 202",
}
REPLAYS = {
    "peoplefinders": "synthetic listing and email POST only",
    "spokeo": "synthetic listing and email JSON write only",
    "intelius": "sign-in email only",
    "optery-22236": "synthetic form, automatic pass, authenticated link and confirmation",
    "fastpeoplesearch": "synthetic continuation form with listing URL",
    "usphonebook": "synthetic continuation form with phone",
}


def sample(site):
    if site not in GAPS or site == "optery-21232":
        return None
    if site in RENDERED:
        return RENDERED[site]
    return "network_error" if site == "clustrmaps" else "browser_policy"
