"""Networkless headed Chromium. Only the dispatcher can reach an approved host."""

import base64
import contextlib
import hashlib
import html
import os
import re
import subprocess
from datetime import date
from urllib.parse import urljoin, urlsplit

from playwright.sync_api import Error, sync_playwright

# Request interception does not see speculative preconnects. The renderer has no
# network, and this keeps any other launch from opening even an empty connection.
OFFLINE = ["--host-resolver-rules=MAP * ~NOTFOUND", "--no-proxy-server"]


class Drift(Exception):
    pass


def scripts_match(page, rule):
    """Require the reviewed executable entries in order, including type and origin."""
    return page.evaluate(
        """({scripts,start}) => {
            const tags=Array.from(document.scripts).filter(s=>
              !['application/ld+json','application/json','text/x-template'].includes(s.type));
            return !document.querySelector('base,script[nomodule]') &&
              tags.length===scripts.length && tags.every((s,i)=>
                ['', 'text/javascript','application/javascript','module'].includes(s.type) &&
                s.hasAttribute('src') && new URL(s.getAttribute('src'),start).href===scripts[i]);
        }""",
        rule,
    )


def inspect_form(page, rule):
    """Compare inert public HTML, including the PeopleFinders Vue template."""
    if rule["scripts"] and not scripts_match(page, rule):
        return "scripts_changed"
    return page.evaluate(
        """({inspection:f})=>{
      const roots=[document,...Array.from(document.querySelectorAll('template'),t=>t.content)];
      const key=f.by_id?'id':'name';
      const forms=roots.flatMap(r=>Array.from(r.querySelectorAll(f.form)))
        .filter(el=>el.querySelector('['+key+'="'+f.controls[0]+'"]'));
      if(forms.length!==1) return 'form_changed';
      const form=forms[0];
      if(f.by_id && (!form.textContent.includes(f.heading) || !form.textContent.includes(f.progress) ||
         form.querySelector('form, input:not([type=text]), [formaction]'))) return 'form_changed';
      if(f.client_only && (form.hasAttribute("action") || form.hasAttribute("method")))
        return 'destination_changed';
      if(f.post && (form.getAttribute('action')!==f.post || form.method!=='post'))
        return 'destination_changed';
      if(f.endpoint && !(form.getAttribute('x-data')||'').includes("endpoint: '"+f.endpoint+"'"))
        return 'destination_changed';
      const inputs=Array.from(form.querySelectorAll('input,select,textarea'),el=>el[key]);
      if(JSON.stringify(inputs.sort())!==JSON.stringify(f.controls.sort())) return 'fields_changed';
      const buttons=form.querySelectorAll('button');
      if(buttons.length!==1 || (f.button && buttons[0].textContent.trim()!==f.button))
        return 'button_changed';
      if(form.querySelector('[formaction],[formmethod]')) return 'destination_changed';
      if(f.verification && !form.querySelector(f.verification)) return 'verification_changed';
      return 'form_observed';
    }""",
        rule,
    )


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
        self.code = command.get("code")
        self.phase = command.get("phase", "remove")
        self.monitor = self.rule.get("monitor") if not self.confirming else None
        self.ask = request
        self.page = context.new_page()
        self.page.set_default_timeout(12000)
        self.rejected = False
        self.changed = False
        self.posts = set()
        self.responses = set()
        self.scripts = set()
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
            pilot = self.rule["goal"] == "request"
            if pilot and q.is_navigation_request() and q.frame != self.page.main_frame:
                # No same-origin subframe can run unreviewed script against the form.
                if urlsplit(q.url).hostname not in ("www.google.com", "recaptcha.google.com"):
                    self.changed = True
                    return route.abort()
            if pilot and q.resource_type == "script" and q.url not in self.rule["scripts"]:
                self.changed = True
                return route.abort()
            if self.monitor and (not q.is_navigation_request() or q.frame != self.page.main_frame):
                self.changed = True
                return route.abort()
            if (
                self.rule["goal"] == "request"
                and q.method != "POST"
                and any(s["fields"] for s in self.rule["steps"][: self.i + 1])
            ):
                self.changed = self.changed or self.strayed(q)
                return route.abort()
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
            if self.monitor and (
                reply["status"] != 200
                or reply["headers"].get("content-type", "").split(";")[0] != "text/html"
            ):
                self.rejected = reply["status"] in (401, 403, 429, 503)
                self.changed = not self.rejected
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
            if pilot and q.resource_type == "script":
                headers = reply["headers"]
                expected = self.rule["script_hashes"][self.rule["scripts"].index(q.url)]
                if (
                    reply["status"] != 200
                    or headers.get("content-encoding", "identity") != "identity"
                    or headers.get("content-type", "").split(";")[0].strip().lower()
                    not in ("application/javascript", "text/javascript")
                    or hashlib.sha256(base64.b64decode(reply["body"], validate=True)).hexdigest()
                    != expected
                ):
                    raise Drift
                self.scripts.add(q.url)
            if pilot and q.is_navigation_request() and q.frame == self.page.main_frame:
                headers = reply["headers"]
                # Intersect the provider policy with our script list before parsing,
                # so inline code cannot remove its tag to evade a later DOM check.
                existing = headers.get("content-security-policy")
                headers["content-security-policy"] = (existing + ", " if existing else "") + (
                    "base-uri 'none'; object-src 'none'; worker-src 'none'; "
                    "frame-src https://www.google.com https://recaptcha.google.com; script-src "
                    + " ".join(self.rule["scripts"])
                )
            route.fulfill(
                status=reply["status"],
                headers=reply["headers"],
                body=base64.b64decode(reply["body"]),
            )
            if q.method == "POST" and 200 <= reply["status"] < 300:
                self.responses.add(self.i)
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
          const names=Object.values(c.fields||{});
          if(c.code_field) names.push(c.code_field);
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

    def pilot_form(self, action):
        """Recheck the live form before typing and just before admission."""
        write = self.rule["steps"][-2]
        if self.scripts != set(self.rule["scripts"]) or not scripts_match(self.page, self.rule):
            raise Drift
        button = self.one(write["selector"])
        if self.page.url != self.rule["start"] or norm(button.inner_text()) != norm(write["text"]):
            raise Drift
        if not button.evaluate(
            """(b,r)=>{
          const f=b.form, w=r.steps.at(-2);
          if(!f || b.type!=='submit' || b.name || b.hasAttribute('formaction') ||
             b.hasAttribute('formmethod') || (b.disabled && r.action==='click')) return false;
          if(w.form_fields && (f.action!==w.post || f.method!=='post' ||
             f.enctype!=='application/x-www-form-urlencoded')) return false;
          if(w.json_fields.url && (f.hasAttribute('action') || f.hasAttribute('method'))) return false;
          const names=Array.from(f.elements).filter(e=>e!==b && e.tagName!=='FIELDSET')
            .map(e=>e.name).filter(n=>n!=='g-recaptcha-response');
          const expected=w.form_fields?['url','email','__RequestVerificationToken']:['url','email','recaptcha'];
          if(JSON.stringify(names.sort())!==JSON.stringify(expected.sort())) return false;
          return ['email','url'].every(n=>{const e=f.elements.namedItem(n);
            return e && !e.disabled && !e.readOnly && (r.action!=='fill'||!e.value)});
        }""",
            {**self.rule, "action": action},
        ):
            raise Drift
        hashes = {}
        for name, selector in write["tokens"].items():
            token = self.page.locator(selector).evaluate(
                "el=>el.tagName==='META'?el.content:el.value"
            )
            if not token or len(token) > 8192:
                raise Drift
            hashes[name] = hashlib.sha256(token.encode()).hexdigest()
        return hashes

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

    def observe_record(self, step, fields):
        """Only a healthy, complete surface with an explicit negative can clear."""
        self.bound()
        self.check_disclosure()
        direct = self.phase in ("direct", "replacement")
        record = self.page.locator(step["selector"])
        body = norm(self.page.locator("body").inner_text())
        if (
            not body
            or len(body) > 32000
            or any(norm(s) in body for s in self.rule["failure"])
            or self.page.locator(
                "iframe, input[type=password], [aria-busy=true], [rel=next], meta[http-equiv=refresh i]"
            ).count()
            or re.search(
                r"\b(?:captcha|unavailable|access denied|error|rate limit|try again|sign in|log in|loading|next page)\b",
                body,
            )
        ):
            raise Drift
        if not direct and norm(self.one(self.monitor["heading"]).inner_text()) != norm(
            self.monitor["complete"]
        ):
            raise Drift
        empty = self.monitor["direct_absent"] if direct else self.rule["absent"]
        if not record.count():
            expected = empty if direct else self.monitor["complete"] + " " + empty
            if body != norm(expected) or self.page.locator("form,button,a,input").count():
                raise Drift
            return "absent"
        if norm(empty) in body or record.count() > 20:
            raise Drift
        candidates = []
        for row in record.all():
            if not row.is_visible() or any(
                row.locator(sel).count() != 1 or not row.locator(sel).is_visible()
                for sel in step["match"].values()
            ):
                raise Drift
            candidates.append(
                {k: row.locator(sel).inner_text() for k, sel in step["match"].items()}
            )
        identity = dict(fields)
        if self.phase == "alias":
            identity["name"] = identity.pop("alias")
        idx = select_record(candidates, identity)
        if idx is None or any(
            norm(candidates[idx][k]) != norm(identity[k]) for k in ("name", "city", "state")
        ):
            raise Drift
        if self.phase in ("direct", "fresh", "alias", "replacement"):
            # Veto a pending negative immediately even if the link cannot be trusted.
            self.ask(op="positive")
        listing = record.nth(idx).locator(step["value"])
        if listing.count() != 1 or not listing.is_visible():
            raise Drift
        href = listing.evaluate("el=>el.href")
        if not href or direct and href != self.page.url:
            raise Drift
        if href != fields.get("profile_url", href):
            if self.phase != "fresh" or not self.monitor.get("relist"):
                raise Drift
            self.ask(op="candidate", listing=href)
        if self.phase in ("direct", "fresh", "alias", "replacement"):
            return "still_listed"
        self.ask(op="matched", listing=href)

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
            if (
                self.rule["goal"] == "request" and passed.count() == 1 and passed.input_value()
            ) or (self.rule["goal"] != "request" and passed.is_visible()):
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
            options = {}
            if self.rule["goal"] == "request" and action in ("fill", "click"):
                hashes = self.pilot_form(action)
                options["token_hashes"] = hashes
            fields = self.ask(op="step", index=self.i, url=self.page.url, **options)["fields"]
            if (
                self.confirming
                and (self.rule["confirmation"].get("fields") or self.code)
                and action in ("fill", "click")
            ):
                if action == "fill":
                    listing = fields["profile_url"]
                self.continuation_form(listing)
                if action == "fill" and self.code:
                    name = self.rule["confirmation"]["code_field"]
                    target = self.one(f'input[name="{name}"]')
                    if target.input_value():
                        raise Drift
                    target.fill(self.code)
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
                if self.monitor:
                    if outcome := self.observe_record(s, fields):
                        return outcome
                elif self.observe:
                    self.page.locator(s["selector"]).first.wait_for(state="visible")
                    return "still_listed"
                else:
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

                if self.rule["goal"] == "request":
                    for _ in range(50):
                        if self.changed or self.rejected:
                            raise Drift
                        if i - 1 in self.responses:
                            return "dispatched"
                        self.page.wait_for_timeout(300)
                    raise Drift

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
            if (
                not self.monitor
                and self.rule["absent"]
                and norm(self.rule["absent"]) in norm(self.page.locator("body").inner_text())
            ):
                return "absent"
        raise Drift


def run(command, request, launch=None):
    with display(launch) as options, sync_playwright() as api:
        browser = api.chromium.launch(**{"args": OFFLINE, **options})
        try:
            if "inspection" in command["program"]:
                context = browser.new_context(java_script_enabled=False, service_workers="block")
                page = context.new_page()
                context.route("**/*", lambda route: route.abort())
                page.set_content(command["html"], wait_until="domcontentloaded")
                request(op="result", signal=inspect_form(page, command["program"]))
                return
            context = browser.new_context(
                viewport={"width": 1000, "height": 720},
                storage_state=command["storage"],
                java_script_enabled=not command.get("code")
                and (not command["program"].get("monitor") or command["confirming"]),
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
