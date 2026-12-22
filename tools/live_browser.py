"""Networkless headed Chromium. Only the dispatcher can reach an approved host."""

import base64
import contextlib
import html
import os
import subprocess
from datetime import date
from urllib.parse import urljoin, urlsplit

from playwright.sync_api import Error, sync_playwright

# Request interception does not see speculative preconnects. The renderer has no
# network, and this keeps any other launch from opening even an empty connection.
OFFLINE = ["--host-resolver-rules=MAP * ~NOTFOUND", "--no-proxy-server"]


class Drift(Exception):
    pass


def norm(text):
    return " ".join(text.split()).casefold()


def select_record(candidates, fields):
    def same(row, k):
        return bool(row.get(k) and fields.get(k) and norm(row[k]) == norm(fields[k]))

    matches = []
    for i, row in enumerate(candidates):
        if not same(row, "name") or len(fields["name"].split()) < 2:
            continue
        age = row.get("age", "")
        year = fields.get("birth_year")
        corroborated = bool(
            year and age.isdecimal() and date.today().year - int(year) - int(age) in (0, 1)
        )
        if year and age and not corroborated:
            continue
        if any(
            row.get(k) and fields.get(k) and not same(row, k) for k in ("city", "state", "address")
        ):
            continue
        if (same(row, "city") and same(row, "state")) or same(row, "address") or corroborated:
            matches.append(i)
    return matches[0] if len(matches) == 1 else None


@contextlib.contextmanager
def display(launch):
    if launch is not None:
        yield launch
        return
    read, write = os.pipe()
    process = subprocess.Popen(
        ["Xvfb", "-displayfd", str(write), "-screen", "0", "1200x900x24", "-nolisten", "tcp"],
        pass_fds=(write,),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    os.close(write)
    try:
        with os.fdopen(read, "rb") as result:
            number = int(result.readline(12))
        yield dict(
            headless=False, chromium_sandbox=True, env={**os.environ, "DISPLAY": f":{number}"}
        )
    finally:
        process.terminate()
        process.wait(timeout=5)


class Visit:
    def __init__(self, context, command, request):
        self.context = context
        self.rule = command["program"]
        self.watch = command["watch"]
        self.observe = command.get("observe", False)
        self.confirming = command.get("confirming", False)
        self.ask = request
        self.page = context.new_page()
        self.page.set_default_timeout(12000)
        self.rejected = False
        self.changed = False
        self.posts = set()
        self.attempts = 0
        self.redirects = 0
        self.context.route("**/*", self.network)
        self.context.on("page", lambda popup: popup.close())

    def strayed(self, q):
        """A blocked request that means the page left its reviewed contract.

        Dropping a third-party beacon or frame discloses nothing. The receipt
        still requires every approved write, so a moved form cannot pass.
        """
        if q.is_navigation_request() and q.frame == self.page.main_frame:
            return True
        return q.method == "POST" and urlsplit(q.url).hostname in self.rule["hosts"]

    def network(self, route):
        q = route.request
        try:
            if (
                urlsplit(q.url).hostname not in self.rule["hosts"]
                or q.method not in ("GET", "HEAD", "OPTIONS", "POST")
                or (q.method == "POST" and (q.url != self.step["post"] or self.i in self.posts))
            ):
                self.changed = self.changed or self.strayed(q)
                return route.abort()
            if (
                self.confirming
                and q.method != "POST"
                and (q.url != self.rule["start"] or self.i != 0 or not q.is_navigation_request())
            ):
                self.changed = self.changed or self.strayed(q)
                return route.abort()
            if q.method == "POST":
                self.posts.add(self.i)
            reply = self.ask(
                op="network",
                request=dict(
                    url=q.url,
                    method=q.method,
                    headers=q.all_headers(),
                    body=base64.b64encode(q.post_data_buffer or b"").decode(),
                ),
            )
            if reply.get("deny"):
                # A failed picture or font cannot carry a form, receipt or script.
                if q.resource_type not in ("image", "font", "media"):
                    self.changed = True
                return route.abort()
            if (
                self.confirming
                or self.step.get("get")
                or (q.method == "POST" and self.step["submit"])
            ) and not (200 <= reply["status"] < 300):
                if self.step.get("get") and reply["status"] in (401, 403, 429) and self.strayed(q):
                    # The search itself was refused, before any removal request.
                    self.rejected = True
                elif q.resource_type not in ("image", "font", "media"):
                    self.changed = True
                return route.abort()
            if reply["status"] in (401, 403, 429) and (
                q.is_navigation_request() or q.method == "POST"
            ):
                self.rejected = True
            if reply["status"] in (301, 302, 303, 307, 308):
                # Playwright applies route interception only to the first URL of an
                # HTTP redirect chain. Start a fresh document request for every hop
                # so the networkless browser sends it through the dispatcher too.
                self.redirects += 1
                url = urljoin(q.url, reply["headers"]["location"])
                dest = urlsplit(url)
                if (
                    not q.is_navigation_request()
                    or self.redirects > 10
                    or dest.scheme != "https"
                    or dest.netloc not in self.rule["hosts"]
                    or "\\" in url
                    or q.method == "POST"
                    and reply["status"] in (307, 308)
                ):
                    raise Drift
                headers = {
                    "content-type": "text/html; charset=utf-8",
                    "referrer-policy": "no-referrer",
                }
                if "set-cookie" in reply["headers"]:
                    headers["set-cookie"] = reply["headers"]["set-cookie"]
                return route.fulfill(
                    status=200,
                    headers=headers,
                    body='<meta http-equiv="refresh" content="0;url='
                    + html.escape(url, quote=True)
                    + '">',
                )
            route.fulfill(
                status=reply["status"],
                headers=reply["headers"],
                body=base64.b64decode(reply["body"]),
            )
        except Exception:
            self.changed = True
            with contextlib.suppress(Error):
                route.abort()

    def image(self):
        return base64.b64encode(
            self.page.screenshot(type="jpeg", quality=60, timeout=4000)
        ).decode()

    def screen(self, reason, choices=None):
        return self.ask(op="screen", image=self.image(), reason=reason, choices=choices or [])

    def bound(self):
        u = urlsplit(self.page.url)
        if u.scheme != "https" or u.netloc != self.step["host"] or self.rejected or self.changed:
            raise Drift

    def check_disclosure(self):
        from tools.reviewed_browser import binding, sentences

        # Check again after a handoff, including text in closed disclosures.
        # Markup without whitespace would join the last word of one block to the
        # first of the next and hide it. Read the source with block boundaries
        # and the rendered layout, which also covers restyled inline elements.
        body = self.page.locator("body")
        source = body.evaluate("""el=>{
          const copy=el.cloneNode(true);
          copy.querySelectorAll("script,style,noscript").forEach(e=>e.remove());
          const inline=new Set(["A","ABBR","B","BDI","BDO","CITE","CODE","EM","FONT","I",
            "MARK","Q","S","SMALL","SPAN","STRONG","SUB","SUP","U","WBR"]);
          copy.querySelectorAll("*").forEach(e=>{
            if (!inline.has(e.tagName)) { e.before(" "); e.after(" "); }
          });
          return copy.textContent;
        }""")
        for text in (source, body.inner_text()):
            if len(text) > 100000:
                raise Drift
            text = norm(text)
            if self.rule["terms"]:
                text = text.replace(norm(self.rule["terms"]), "", 1)
            if any(s["action"] == "captcha" for s in self.rule["steps"]):
                text = text.replace("i'm not a robot", "")
            if any(binding(sentence) for sentence in sentences(text)):
                raise Drift
        approved = [s["selector"] for s in self.rule["steps"] if s["action"] == "choose"]
        if self.page.locator("input[type=checkbox],input[type=radio]").evaluate_all(
            "(els,sels)=>els.some(e=>(e.required||e.checked)&&!sels.some(s=>e.matches(s)))",
            approved,
        ):
            raise Drift

    def continuation_form(self, listing):
        c = self.rule["confirmation"]
        if (
            self.page.url != self.rule["start"]
            or self.one(c["listing"]).inner_text().strip() != listing
        ):
            raise Drift
        button = self.one(c["button"])
        # Inspect the browser's effective action and complete successful field set.
        if not button.evaluate(
            """(b,c)=>{
          const f=b.form;
          if (!f || f.method!=='post' || f.action!==c.post || b.hasAttribute("formaction") ||
              b.hasAttribute("formmethod") || f.enctype!=='application/x-www-form-urlencoded' ||
              b.type!=='submit' || b.name || b.disabled) return false;
          const controls=Array.from(f.elements).filter(e=>e!==b);
          const names=Object.values(c.fields);
          return controls.length===names.length && names.every(name=>controls.filter(
            e=>e.tagName==='INPUT' && e.name===name && !e.disabled && !e.readOnly &&
            ['email','text','tel','url'].includes(e.type)).length===1);
        }""",
            c,
        ):
            raise Drift

    def one(self, selector):
        self.bound()
        node = self.page.locator(selector)
        node.wait_for(state="visible")
        self.bound()
        if node.count() != 1:
            raise Drift
        return node

    def field(self, key, selector):
        label = self.step.get("labels", {}).get(key)
        if not label or self.page.locator(selector).count():
            return self.one(selector)
        # Only a unique, visible control with a reviewed label can be suggested.
        self.bound()
        node = self.page.get_by_label(label, exact=True)
        if node.count() != 1 or not node.is_visible():
            raise Drift
        if not self.ask(op="adapt", field=key).get("use_label"):
            raise Drift
        self.bound()
        if self.page.locator(selector).count() or node.count() != 1 or not node.is_visible():
            raise Drift
        if self.rule["terms"] and norm(self.rule["terms"]) not in norm(
            self.page.locator("body").inner_text()
        ):
            raise Drift
        if not node.evaluate(
            "e=>e.tagName==='INPUT' && (!e.value) && ['text','email','tel','number','search','url'].includes(e.type)"
        ):
            raise Drift
        return node

    def records(self, step, fields):
        rows = self.page.locator(step["selector"])
        rows.first.wait_for(state="visible")

        def snapshot():
            self.bound()
            if not 0 < rows.count() <= 20:
                raise Drift
            return [
                {k: row.locator(sel).inner_text()[:140] for k, sel in step["match"].items()}
                for row in rows.all()
            ]

        candidates = snapshot()
        idx = select_record(candidates, fields)
        if idx is None:
            for _ in range(900):
                reply = self.screen("record", candidates)
                if "choice" in reply:
                    idx = reply["choice"]
                    self.ask(op="resume")
                    break
                self.page.wait_for_timeout(900)
        if idx is None or candidates != snapshot():
            raise Drift
        rows.nth(idx).locator(step["value"]).click()

    def challenge(self, s):
        reason = s["challenge"]
        passed = self.page.locator(s["passed"])
        by = "natural"
        waiting = False
        for tick in range(900):
            self.bound()
            if passed.is_visible():
                if waiting:
                    self.ask(op="resume")
                self.ask(op="captcha", by=by)
                return
            if reason == "visual" and tick < 6:
                self.page.wait_for_timeout(750)
                continue
            if reason == "visual" and s["frame"] and not waiting and self.attempts < 3:
                self.attempts += 1
                if self.assist(s):
                    by = "agent"
                    self.page.wait_for_timeout(2000)
                    continue
            waiting = True
            by = "owner"
            self.one(s["selector"]).scroll_into_view_if_needed()
            cmd = self.screen(reason)
            if cmd.get("x") is not None and cmd.get("y") is not None:
                self.page.mouse.click(cmd["x"], cmd["y"])
            elif cmd.get("key"):
                self.page.keyboard.press(cmd["key"])
            elif cmd.get("text"):
                self.page.keyboard.insert_text(cmd["text"])
            self.page.wait_for_timeout(800)
        raise Drift

    def assist(self, s):
        # Only an explicitly named provider iframe. Do not capture the surrounding page.
        frame = self.one(s["selector"]).element_handle().content_frame()
        if (
            not frame
            or urlsplit(frame.url).netloc != s["frame"]
            or not frame.url.startswith("https://")
        ):
            return False
        body = frame.locator("body")
        box = body.bounding_box()
        if not box or not (10 <= box["width"] <= 800 and 10 <= box["height"] <= 700):
            return False
        if frame.locator(
            "input[type=password],input[type=email],input[type=tel],input[autocomplete=one-time-code]"
        ).count():
            return False
        # A compositor capture includes anything placed on top of the iframe.
        # Decline if the page has values or an overlay anywhere over the challenge.
        if self.page.locator("input:not([type=hidden]),textarea").evaluate_all(
            "els=>els.some(e=>e.value && !['checkbox','radio'].includes(e.type))"
        ):
            return False
        if not self.one(s["selector"]).evaluate("""el=>{
          const b=el.getBoundingClientRect();
          return [...document.querySelectorAll('body *')].every(other=>{
            if (other.contains(el)||el.contains(other)) return true;
            const r=other.getBoundingClientRect();
            return !r.width||!r.height||r.right<=b.left||r.left>=b.right||r.bottom<=b.top||r.top>=b.bottom;
          });
        }"""):
            return False
        image = base64.b64encode(body.screenshot(type="png")).decode()
        if len(image) > 350000:
            return False
        reply = self.ask(op="challenge", image=image)
        if urlsplit(frame.url).netloc != s["frame"]:
            return False
        if point := reply.get("point"):
            body.click(position={"x": point[0] * box["width"], "y": point[1] * box["height"]})
            return True
        if text := reply.get("answer"):
            frame.locator("input[type=text]").fill(text)
            frame.locator("button[type=submit]").click()
            return True
        return False

    def execute(self):
        listing = None
        for i, s in enumerate(self.rule["steps"]):
            self.i, self.step = i, s
            action = s["action"]
            if action != "goto":
                self.bound()
                if self.watch:
                    self.screen("watch")
            if action in ("click", "search"):
                button = self.one(s["selector"])
                if s["text"] and norm(button.inner_text()) != norm(s["text"]):
                    raise Drift
            if action in ("fill", "search", "choose", "click"):
                self.check_disclosure()
                if self.rule["terms"] and norm(self.rule["terms"]) not in norm(
                    self.page.locator("body").inner_text()
                ):
                    raise Drift
                for consent in self.rule["steps"]:
                    if consent["action"] == "choose" and not consent["value"]:
                        node = self.page.locator(consent["selector"])
                        if node.count() and norm(node.evaluate("e=>e.labels[0].innerText")) != norm(
                            consent["text"]
                        ):
                            raise Drift
                if self.page.locator(
                    'input[type=file],input[type=password],input[autocomplete^="cc-"]'
                ).count():
                    raise Drift
            fields = self.ask(op="step", index=self.i, url=self.page.url)["fields"]
            if (
                self.confirming
                and self.rule["confirmation"].get("fields")
                and action in ("fill", "click")
            ):
                if action == "fill":
                    listing = fields["profile_url"]
                self.continuation_form(listing)
            if action == "goto":
                self.page.goto(
                    s["url"] or self.rule["start"], wait_until="domcontentloaded", timeout=45000
                )
            elif action == "wait":
                node = self.one(s["selector"])
                if s["text"] and norm(s["text"]) not in norm(node.inner_text()):
                    raise Drift
            elif action in ("fill", "search"):
                for k, sel in s["fields"].items():
                    node = self.field(k, sel)
                    if self.confirming and node.input_value():
                        raise Drift
                    if node.evaluate("e=>e.tagName==='SELECT'"):
                        node.select_option(fields[k])
                    else:
                        if node.get_attribute("type") not in (
                            None,
                            "email",
                            "text",
                            "tel",
                            "number",
                            "search",
                            "url",
                        ):
                            raise Drift
                        node.fill(fields[k])
                if action == "search":
                    button.click()
            elif action == "select_record":
                if self.observe:
                    self.page.locator(s["selector"]).first.wait_for(state="visible")
                    return "still_listed"
                self.records(s, fields)
            elif action == "choose":
                if s["value"]:
                    self.one(s["selector"]).select_option(s["value"])
                else:
                    checkbox = self.page.locator(s["selector"])
                    if norm(checkbox.evaluate("e=>e.labels[0].innerText")) != norm(s["text"]):
                        raise Drift
                    if not checkbox.is_checked():
                        label = self.page.locator("label").filter(has_text="I agree")
                        if label.count() == 1 and label.is_visible():
                            label.click()
                        else:
                            checkbox.check()
                    if not checkbox.is_checked():
                        raise Drift
            elif action == "click":
                button.click()
            elif action == "captcha":
                self.challenge(s)
            elif action == "expect":
                from tools.reviewed_browser import settled

                for _ in range(50):
                    self.bound()
                    if self.changed or self.rejected:
                        raise Drift
                    node = self.one(s["selector"])
                    text = norm(node.inner_text())
                    body = norm(self.page.locator("body").inner_text())
                    if any(norm(error) in body for error in self.rule["failure"]):
                        return "failed"
                    if self.rule["goal"] == "removal":
                        accepted = norm(self.rule["success"]) == norm(settled(text)) and all(
                            j in self.posts
                            for j, step in enumerate(self.rule["steps"])
                            if step["post"]
                        )
                    else:
                        accepted = norm(self.rule["success"]) in text
                    if accepted:
                        if self.watch:
                            self.screen("watch")
                            self.page.wait_for_timeout(3000)
                        if self.changed or self.rejected:
                            raise Drift
                        return "submitted" if self.rule["goal"] == "removal" else self.rule["goal"]
                    self.page.wait_for_timeout(300)
                raise Drift
            else:
                raise Drift
            self.page.wait_for_timeout(850)
            if self.rejected:
                return "blocked"
            if self.changed:
                raise Drift
            if self.rule["absent"] and norm(self.rule["absent"]) in norm(
                self.page.locator("body").inner_text()
            ):
                return "absent"
        raise Drift


def run(command, request, launch=None):
    with display(launch) as options, sync_playwright() as api:
        browser = api.chromium.launch(**{"args": OFFLINE, **options})
        try:
            context = browser.new_context(
                viewport={"width": 1000, "height": 720},
                storage_state=command["storage"],
                java_script_enabled=True,
                service_workers="block",
                accept_downloads=False,
            )
            visit = Visit(context, command, request)
            try:
                signal = visit.execute()
            except (Error, Drift):
                signal = "blocked" if visit.rejected else "changed"
            request(op="result", signal=signal, storage=context.storage_state())
        finally:
            browser.close()
