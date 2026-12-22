"""A script-free Chromium interpreter. No database, mail access or model interaction."""

import re
from urllib.parse import parse_qsl, urlsplit

from playwright.sync_api import Error

from tools.privacy_browser import OWNER_ONLY, Worker

OUTAGE = (429, 500, 502, 503, 504)
# One sentence at a time. A mention of terms, AI or automation is not an agreement.
_BY = "submitting|clicking|continuing|using|sending|proceeding|checking|pressing|entering|completing|accessing|tapping"
_TERMS = r"(?:terms|conditions|agreements?|polic(?:y|ies)|rules)\b"
_OUR = r"(?:(?:of|to|by|with|and|all|any|our|the|these|those|this|its|site|website|service|user|full|following|new|updated|privacy) )*"
TOPIC = re.compile(
    r"\bterms\b|\bconditions\b|\bagreements?\b|\bautomat\w*|\b(?:ro)?bots?\b|\bai\b|"
    r"\bartificial intelligence\b|\bagents?\b|\bscripts?\b|\bscrap(?:e|ers?|ing)\b|\bcrawl\w*|"
    r"\bmanual(?:ly)?\b|\bby hand\b|\bmachines?\b",
    re.I,
)
# Words that bind the adult or assert something for them.
BINDING = re.compile(
    r"\bagree(?:s|d|ing)?\b|\b(?:attest|certif(?:y|ies|ying)|swear|declar(?:e|es|ing)|affirm)\b|"
    r"\bperjury\b|\bconsent(?:s|ing)? to\b|\b(?:indemnif|waive)\w*|\bliab(?:le|ility)\b|"
    r"\b(?:you|i)(?: (?!we\b)\w+){0,3} (?:accept(?:ed|ing)?|consent|acknowledge|represent|warrant|"
    r"authori[sz]e|promise|undertake)\b|\byou(?: hereby| also)? (?:understand|confirm (?:that|you))\b|"
    r"\bi(?:['’]m| am| have| will| understand| confirm)\b|"
    r"\baccept(?:s|ed|ing|ance)? " + _OUR + _TERMS + "|"
    r"\b(?:bound by|governed by|subject to|assent to) " + _OUR + _TERMS + "|"
    r"\b(?:constitutes?|signif(?:y|ies)) |"
    r"\bby (?:" + _BY + r")\b.*\byou(?:['’]re| are) (?!requesting\b|asking\b)|"
    r"\bby (?:"
    + _BY
    + r")\b.*\byou (?:confirm|have|verify|state|guarantee|grant|give|allow|permit|"
    r"release|indicate)\b",
    re.I,
)
CHANGED = re.compile(
    r"\b(?:new|updated|changed|revised|amended) (?:terms|conditions|agreement)\b|"
    r"\b(?:terms|conditions|agreement)\b.{0,30}\b(?:changed|updated|revised|amended)\b",
    re.I,
)
SHARING = re.compile(
    r"\b(?:shar|sell|sold|disclos|transfer|rent|provid|giv|send|sent|pass)\w*\b.*"
    r"\b(?:third[- ]part\w+|partners?|affiliates?|advertis\w+|data brokers?|other compan\w+)\b",
    re.I,
)
NEGATED = re.compile(r"\b(?:not|never|cannot|no)\b|n['’]t\b", re.I)
EXCEPTION = re.compile(r"\b(?:but|except|however|unless|only|may)\b", re.I)
REFUSAL = re.compile(
    r"\b(?:not|never|no|cannot|avoid|without|prohibit\w*|forbid\w*|ban(?:s|ned)?|disallow\w*|"
    r"refus\w*|reject\w*|block\w*)\b|n['’]t\b",
    re.I,
)
AGENCY = re.compile(
    r"\bon [\w'’]+(?: [\w'’]+)? behalf\b|\bbehalf of\b|\bauthori[sz]ed agents?\b", re.I
)
# After a side effect, a sentence that may describe its result is never discarded.
RESULT = re.compile(
    r"\b(?:reject|refus|den(?:y|ied)|block|detect|fail|error|unable|ignor|void|cancel|discard|"
    r"suspend|accept|process|receiv|complet)\w*|\b(?:your|this|was|were|been)\b",
    re.I,
)


def sentences(text):
    for line in re.sub(r"\bA\.I\.?(?=\W|$)", "AI", text, flags=re.I).splitlines():
        for part in re.split(r"(?<=[.!?;])\s+", line):
            if part := " ".join(part.split()):
                yield part


def binding(sentence):
    """True when a person must read this sentence before anything is typed."""
    if BINDING.search(sentence) or CHANGED.search(sentence):
        return True
    if SHARING.search(sentence) and (not NEGATED.search(sentence) or EXCEPTION.search(sentence)):
        return True
    rest = sentence
    if REFUSAL.search(rest) and not re.search(r"\bonly\b", rest, re.I):
        # A site that dislikes agents says nothing about an adult's own request.
        rest = AGENCY.sub(" ", rest)
    rest = re.sub(r"\b(?:terms|conditions|agreements?)\b", " ", rest, flags=re.I)
    return bool(OWNER_ONLY.search(rest))


def settled(text):
    """Page text without passive notices. Anything about an outcome stays."""
    return " ".join(
        s for s in sentences(text) if not TOPIC.search(s) or binding(s) or RESULT.search(s)
    )


class ReviewedBrowser(Worker):
    """Gate pins the host. CDP pauses each actual request, including redirect hops."""

    def _page(self, url, timeout):
        self._start()
        self.gate.forget()
        self.context = self.browser.new_context(
            java_script_enabled=False,
            service_workers="block",
            accept_downloads=False,
            **self.context_options,
        )
        self.context.set_default_timeout(timeout)
        self.page = self.context.new_page()
        self.context.on("page", lambda page: page.close())
        self.expected = ("GET", url)
        self.sent = self.strayed = False
        self.cdp = self.context.new_cdp_session(self.page)
        self.cdp.on("Fetch.requestPaused", self._filter)
        self.cdp.send("Fetch.enable", {"patterns": [{"urlPattern": "*"}]})
        self.gate.open([urlsplit(url).hostname])
        response = self.page.goto(url, wait_until="domcontentloaded")
        self.gate.close()
        return response.status if response and self.page.url == url else 0

    def _filter(self, event):
        req = event["request"]
        args = dict(requestId=event["requestId"])
        if (
            event["resourceType"] != "Document"
            or event.get("redirectedRequestId")
            or self.expected != (req["method"], req["url"])
        ):
            self.strayed |= event["resourceType"] == "Document"
            return self.cdp.send("Fetch.failRequest", args | {"errorReason": "BlockedByClient"})
        self.expected = None
        headers = {k.lower(): v for k, v in req["headers"].items()}
        if req["method"] == "POST":
            if headers.get("content-type") != "application/x-www-form-urlencoded" or sorted(
                parse_qsl(req.get("postData", ""), keep_blank_values=True)
            ) != sorted(self.values.items()):
                return self.cdp.send("Fetch.failRequest", args | {"errorReason": "BlockedByClient"})
            self.sent = True
        args["headers"] = [
            dict(name=k, value=v)
            for k, v in headers.items()
            if k not in {"referer", "cookie", "authorization"}
        ]
        self.cdp.send("Fetch.continueRequest", args)

    def _guarded(self):
        return self.page.locator(
            "input[type=password],input[type=file],iframe,[class*=captcha i],[id*=captcha i],.cf-turnstile"
        ).count()

    def _clean(self):
        return not self.page.locator(
            "script,iframe,object,embed,base,meta[http-equiv],link,style,[style]"
        ).count()

    def _form(self, rule):
        page = self.page
        if any(binding(s) for s in sentences(page.locator("body").inner_text())):
            return None
        form = page.locator("form")
        inputs = page.locator("input,textarea,select,button")
        if not self._clean() or form.count() != 1 or inputs.count() != 1 + len(rule["controls"]):
            return None
        if form.get_attribute("data-check") != self.task.get("check_reference"):
            return None
        if not form.evaluate(
            """(f, url) => f.method === 'post' && f.action === url &&
              !f.target && f.enctype === 'application/x-www-form-urlencoded'""",
            rule["origin"] + rule["submit"],
        ):
            return None
        button = form.locator("button")
        if (
            button.count() != 1
            or not button.is_visible()
            or not button.is_enabled()
            or button.inner_text() != rule["button"]
        ):
            return None
        if not button.evaluate("""e => e.type==='submit' && !e.name &&
            ![...e.attributes].some(a => a.name.startsWith('form'))"""):
            return None
        for control in rule["controls"]:
            node = form.locator('input[name="' + control["name"] + '"]')
            if node.count() != 1 or not node.is_visible() or not node.is_editable():
                return None
            if not node.evaluate(
                """(e,label) => e.form===document.forms[0] && e.required &&
               ['text','email','url'].includes(e.type) && e.labels.length===1 &&
               e.labels[0].innerText.trim()===label""",
                control["label"],
            ):
                return None
        return button

    def _receipt(self, marker):
        if not self._clean() or self._guarded() or self.page.locator("form,input,button").count():
            return None
        node = self.page.locator("main[data-reference]")
        if (
            node.count() != 1
            or not node.is_visible()
            or node.inner_text().strip() != marker
            or settled(self.page.locator("body").inner_text()) != marker
        ):
            return None
        ref = node.get_attribute("data-reference") or ""
        return ref if re.fullmatch(r"[A-Za-z0-9_-]{16,64}", ref) else None

    def _challenge(self, check):
        # A verification-only contract. No site-supplied URL, question or answer.
        if not check or not self._clean():
            return None
        marker = self.page.locator("main.captcha[data-reference]")
        if (
            marker.count() != 1
            or not marker.is_visible()
            or self.page.locator("input,form,button,a,textarea,select").count()
            or settled(self.page.locator("body").inner_text()) != check["prompt"]
            or marker.inner_text().strip() != check["prompt"]
        ):
            return None
        ref = marker.get_attribute("data-reference") or ""
        return ref if re.fullmatch(r"[A-Za-z0-9_-]{16,64}", ref) else None

    def _check_status(self, claim):
        rule = claim["workflow"]
        check = rule["human_check"]
        ref = claim["reference"]
        result = "check_unknown"
        try:
            url = rule["origin"] + check["status"] + "/" + ref
            status = self._page(url, rule["timeout_ms"]) if claim["check_url"] == url else 0
            if status in OUTAGE:
                result = "check_pending"  # Counts toward the same small limit.
            elif status == 200:
                if self._receipt(check["passed"]) == ref:
                    result = "check_passed"
                elif self._receipt(check["pending"]) == ref:
                    result = "check_pending"
        except Error:
            if not self.strayed:
                result = "check_pending"
        return self._result(result)

    def advance(self):
        """One task per call. While supervised, hold the filled offline page."""
        admitted = opened = False
        try:
            if not self.task:
                claim = self.gateway.call("claim")
                if claim.get("waiting") or claim.get("finished"):
                    return "waiting" if claim.get("waiting") else "finished"
                self.task = self.packet = claim
                if "check_url" in claim:
                    return self._check_status(claim)
                r = claim["workflow"]
                status = self._page(claim["destination"], r["timeout_ms"])
                opened = True
                if status in OUTAGE:
                    return self._result("retry_later")
                if self._guarded() or status in (401, 403):
                    ref = self._challenge(r.get("human_check")) if status == 200 else None
                    return self._result("human_required", ref)
                if status != 200 or self._form(r) is None:
                    return self._result("form_changed")
                for control in r["controls"]:
                    self.packet = self._ask("field", field=control["field"])
                    value = self.packet.pop("value")
                    self.values[control["name"]] = value
                    self.page.locator('input[name="' + control["name"] + '"]').fill(value)
            r = self.task["workflow"]
            button = self._form(r)
            if button is None or not button.evaluate("e => e.form.checkValidity()"):
                return self._result("form_changed")
            self.packet = self._ask("admit")
            if self.packet.get("waiting_for_owner"):
                return "waiting_for_owner"
            if self.packet.get("admitted") is not True:
                return self._result("blocked")
            admitted = True
            url = r["origin"] + r["submit"]
            self.expected = ("POST", url)
            self.gate.open([urlsplit(url).hostname])
            with self.page.expect_response(
                lambda res: res.url == url and res.request.method == "POST"
            ) as reply:
                button.click()
            self.page.wait_for_load_state("domcontentloaded")
            self.gate.close()
            if self.sent and reply.value.status == 200 and self.page.url == url:
                receipt = self._receipt(r["receipt"])
                if receipt:
                    return self._result("submitted", receipt)
            return self._result("delivery_uncertain")
        except Error:
            if admitted:
                return self._result("delivery_uncertain")
            if not opened and self.packet and not self.values:
                # A refused redirect is a changed destination. Anything else is an outage.
                return self._result("form_changed" if self.strayed else "retry_later")
            return self._result("blocked")
        except Exception:
            self._drop()
            raise

    def _result(self, outcome, receipt=None):
        packet = self.packet
        self._drop()
        return self.gateway.call("result", packet, outcome=outcome, receipt=receipt)["recorded"]

    def visit(self, job):
        """Exactly one destination. Unknown templates, errors and redirects prove nothing."""
        try:
            rule = job["workflow"]
            status = self._page(job["url"], rule["timeout_ms"])
            if status != 200 or not self._clean() or self._guarded():
                return "unknown"
            if job["action"] == "confirm":
                return (
                    "confirmed"
                    if self._receipt(rule["confirmation"]["receipt"]) == job["reference"]
                    else "unknown"
                )
            node = self.page.locator("main[data-listing]")
            if (
                node.count() != 1
                or not node.is_visible()
                or node.get_attribute("data-listing") != job["url"].rsplit("/", 1)[1]
            ):
                return "unknown"
            body = settled(self.page.locator("body").inner_text())
            if body == node.inner_text().strip():
                for key in ("absent", "visible"):
                    if body == rule[key]:
                        return key
            return "unknown"
        except Error:
            return "unknown"
        finally:
            self._drop()


def serve(factory=ReviewedBrowser):
    """Private inherited descriptors only. Never attach these pipes to an MCP client."""
    import json
    import sys

    def read():
        raw = sys.stdin.buffer.readline(65537)
        if not raw or len(raw) > 65536:
            raise EOFError
        return json.loads(raw)

    class Channel:
        def call(self, action, packet=None, **options):
            binding = (
                {key: packet[key] for key in ("grant_id", "task_id", "destination", "proof")}
                if packet
                else None
            )
            print(json.dumps(dict(action=action, packet=binding, options=options)), flush=True)
            return read()

        def close(self):
            pass

    worker = factory(Channel())
    try:
        while True:
            command = read()
            result = worker.advance() if command == "advance" else worker.visit(command)
            print(json.dumps(dict(result=result)), flush=True)
    except (EOFError, BrokenPipeError):
        pass
    finally:
        worker.close()


if __name__ == "__main__":
    serve()
