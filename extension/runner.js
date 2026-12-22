"use strict";
// The controller stays in its own extension tab. The site never receives a
// dashboard capability, cookies from the dashboard or a reusable form packet.
const $ = (id) => document.getElementById(id);
const say = (text) => ($("status").textContent = text);
// Chrome may reorder object keys as results cross the extension boundary.
function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object")
    return Object.fromEntries(
      Object.keys(value)
        .sort()
        .map((k) => [k, canonical(value[k])]),
    );
  return value;
}
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const [dashboard, origin] = JSON.parse(
  decodeURIComponent(location.hash.slice(1)),
);
$("origin").textContent =
  "Check that this is your dashboard before pairing. " + origin;
let pairing,
  program,
  expires,
  tab,
  stopped = false,
  ids = [],
  missing = [],
  finishReview,
  started = false;
async function call(action, params = {}) {
  const payload = { ...pairing, action, ...params };
  const [reply] = await chrome.scripting.executeScript({
    target: { tabId: dashboard },
    func: async (expected, payload) => {
      if (location.origin !== expected) return null;
      const read = await fetch("/api/session", {
        mode: "same-origin",
        redirect: "error",
        cache: "no-store",
      });
      const csrf = (await read.json()).user?.csrf;
      if (!csrf) return null;
      const response = await fetch("/api/visits/client", {
        method: "POST",
        mode: "same-origin",
        redirect: "error",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify(payload),
      });
      return response.ok ? await response.json() : null;
    },
    args: [origin, payload],
  });
  if (!reply?.result) throw Error();
  pairing.ticket = reply.result.ticket;
  expires = reply.result.expires;
  return reply.result;
}
function live() {
  if (stopped || Date.now() / 1000 >= expires) throw Error();
}
// Web Locks serialize controllers across extension tabs, including permission
// prompts. A closed controller releases the lock even if its cleanup was lost.
async function releaseResources() {
  const session = chrome.storage.session;
  const { visit, visitRules = [], visitOrigins = [] } = await session.get([
    "visit",
    "visitRules",
    "visitOrigins",
  ]);
  if (visit !== undefined) await chrome.tabs.remove(visit).catch(() => {});
  if (visitRules.length)
    await chrome.declarativeNetRequest.updateSessionRules({
      removeRuleIds: visitRules,
    });
  if (visitOrigins.length)
    await chrome.permissions.remove({ origins: visitOrigins });
  await session.remove(["visit", "visitRules", "visitOrigins"]);
}

async function exclusiveVisit(run) {
  return navigator.locks.request(
    "family-privacy-visit",
    { ifAvailable: true },
    async (lock) => {
      if (!lock) return false;
      await releaseResources();
      try {
        await run();
      } finally {
        await releaseResources();
      }
      return true;
    },
  );
}

async function prepareOrigins(hosts) {
  const missing = [];
  for (const host of hosts) {
    const origin = "https://" + host + "/*";
    if (!(await chrome.permissions.contains({ origins: [origin] })))
      missing.push(origin);
  }
  // Journal only the access this controller might acquire. Never revoke
  // permissions that were already present when it took the lock.
  await chrome.storage.session.set({ visitOrigins: missing });
  return missing;
}

$("stop").onclick = async () => {
  stopped = true;
  $("stop").disabled = true;
  if (tab !== undefined) await chrome.tabs.remove(tab).catch(() => {});
  await call("stop").catch(() => {});
  if (!started) finishReview?.();
  say("Stopped. Review any uncertain submission in Browser tasks.");
};

$("connect").onclick = async () => {
  $("connect").disabled = true;
  try {
    const acquired = await exclusiveVisit(reviewVisit);
    if (!acquired) {
      say("Another controller is active. Finish that visit first.");
      $("connect").disabled = false;
      return;
    }
  } catch {
    say("Check the pairing and site permissions before retrying.");
    $("connect").disabled = false;
  }
  $("stop").disabled = true;
  $("start").hidden = true;
};

async function reviewVisit() {
  stopped = started = false;
  tab = undefined;
  ids = [];
  pairing = JSON.parse($("pair").value);
  $("pair").value = "";
  if (!Object.hasOwn(approved, pairing.site)) throw Error();
  const reply = await call("start");
  const bytes = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(JSON.stringify(canonical(reply.program))),
  );
  const hash = [...new Uint8Array(bytes)]
    .map((x) => x.toString(16).padStart(2, "0"))
    .join("");
  if (hash !== approved[pairing.site]) throw Error();
  program = reply.program;
  missing = await prepareOrigins(program.hosts);
  live();
  $("start").hidden = false;
  $("start").disabled = false;
  $("stop").disabled = false;
  say(program.site + " · " + program.hosts.join(", ") + " · " + program.terms);
  await new Promise((resolve) => {
    const timeout = setTimeout(() => {
      if (!started) {
        stopped = true;
        say("Visit expired. Pair again from Browser tasks.");
        resolve();
      }
    }, Math.max(0, expires * 1000 - Date.now()));
    finishReview = () => {
      clearTimeout(timeout);
      resolve();
    };
  });
}

async function page(step, fields, program, expires) {
  if (
    location.origin !== "https://" + step.host ||
    Date.now() / 1000 >= expires
  )
    return "changed";
  const norm = (s) => s.replace(/\s+/g, " ").trim();
  const text = norm(document.body.innerText);
  const all = (sel) => [...document.querySelectorAll(sel)];
  const one = (sel) => {
    const a = all(sel);
    if (a.length !== 1) throw Error();
    return a[0];
  };
  if (step.action === "expect") {
    if (program.failure.some((f) => text.includes(f))) return "failed";
    return text.includes(program.success) ? "accepted" : "wait";
  }
  if (step.action === "captcha")
    return document.querySelector(step.passed)?.getClientRects().length
      ? "done"
      : "wait";
  if (step.action === "wait")
    return all(step.selector).some((e) => norm(e.innerText).includes(step.text))
      ? "done"
      : "wait";
  if (program.terms && !text.includes(program.terms)) return "changed";
  if (
    document.querySelector(
      "input[type=password],input[type=file],input[autocomplete^='cc-']",
    )
  )
    return "changed";
  for (const s of program.steps.filter(
    (s) => s.action === "choose" && !s.value,
  )) {
    if (norm(one(s.selector).labels[0].innerText) !== s.text) return "changed";
  }
  for (const [name, selector] of Object.entries(step.fields)) {
    const e = one(selector);
    if (
      !e.getClientRects().length ||
      ![
        "text",
        "email",
        "tel",
        "search",
        "number",
        "select-one",
        "url",
      ].includes(e.type)
    )
      return "changed";
    const proto =
      e instanceof HTMLSelectElement
        ? HTMLSelectElement.prototype
        : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, "value").set.call(e, fields[name]);
    e.dispatchEvent(new Event("input", { bubbles: true }));
    e.dispatchEvent(new Event("change", { bubbles: true }));
  }
  if (step.action === "choose") {
    const e = one(step.selector);
    if (step.value) {
      e.value = step.value;
      e.dispatchEvent(new Event("change", { bubbles: true }));
    } else if (!e.checked) e.click();
  } else if (["search", "click"].includes(step.action)) {
    const e = one(step.selector);
    if (
      !e.getClientRects().length ||
      norm(e.innerText) !== step.text ||
      e.disabled
    )
      return "changed";
    e.click();
  } else if (step.action === "select_record") {
    const matches = all(step.selector).filter((row) => {
      const get = (k) =>
        step.match[k]
          ? norm(row.querySelector(step.match[k])?.innerText || "")
          : "";
      const same = (k) =>
        fields[k] && get(k).toLowerCase() === fields[k].toLowerCase();
      if (!same("name") || fields.name.trim().split(/\s+/).length < 2)
        return false;
      const age = get("age");
      const ageMatch =
        age &&
        fields.birth_year &&
        [0, 1].includes(
          new Date().getFullYear() - Number(fields.birth_year) - Number(age),
        );
      if (age && fields.birth_year && !ageMatch) return false;
      if (["city", "state", "address"].some((k) => get(k) && fields[k] && !same(k)))
        return false;
      return ageMatch || same("address") || (same("city") && same("state"));
    });
    if (matches.length !== 1) return "changed";
    matches[0].querySelector(step.value).click();
  }
  return "done";
}
$("start").onclick = async () => {
  if (stopped || started || !finishReview) return;
  started = true;
  $("start").disabled = true;
  let outcome = "failed";
  try {
    live();
    if (missing.length && !(await chrome.permissions.request({ origins: missing })))
      throw Error();
    live();
    tab = (await chrome.tabs.create({ url: "about:blank", active: true })).id;
    await chrome.storage.session.set({ visit: tab });
    const types = Object.values(chrome.declarativeNetRequest.ResourceType);
    const base = 10000 + (tab % 1000000) * 50;
    const rules = [
      {
        id: base,
        priority: 1,
        action: { type: "block" },
        condition: { tabIds: [tab], resourceTypes: types },
      },
      ...program.hosts.map((host, i) => ({
        id: base + i + 1,
        priority: 2,
        action: { type: "allow" },
        condition: {
          tabIds: [tab],
          resourceTypes: types,
          requestMethods: ["get", "head", "options"],
          isUrlFilterCaseSensitive: true,
          regexFilter: "^https://" + host.replaceAll(".", "\\.") + "/",
        },
      })),
    ];
    ids = rules.map((r) => r.id);
    await chrome.storage.session.set({ visitRules: [...ids, base + 49] });
    live();
    await chrome.declarativeNetRequest.updateSessionRules({ addRules: rules });
    for (const [index, step] of program.steps.entries()) {
      live();
      say("Step " + (index + 1) + " · " + step.action);
      const expected =
        step.action === "goto"
          ? ""
          : new URL((await chrome.tabs.get(tab)).url).origin;
      const { fields } = await call("next", { index, origin: expected });
      live();
      if (step.action === "goto") {
        await chrome.tabs.update(tab, { url: step.url || program.start });
        await wait(1000);
        while ((await chrome.tabs.get(tab)).status !== "complete") {
          live();
          await wait(500);
        }
        continue;
      }
      const write = base + 49;
      if (step.post) {
        await chrome.declarativeNetRequest.updateSessionRules({
          addRules: [
            {
              id: write,
              priority: 2,
              action: { type: "allow" },
              condition: {
                tabIds: [tab],
                resourceTypes: types,
                requestMethods: ["post"],
                isUrlFilterCaseSensitive: true,
                regexFilter:
                  "^" + step.post.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "$",
              },
            },
          ],
        });
      }
      let state;
      do {
        live();
        const [reply] = await chrome.scripting.executeScript({
          target: { tabId: tab },
          func: page,
          args: [step, fields, program, expires],
        });
        state = reply?.result;
        if (!["done", "wait", "accepted"].includes(state)) throw Error();
        await wait(800);
      } while (state === "wait");
      if (step.post)
        await chrome.declarativeNetRequest.updateSessionRules({
          removeRuleIds: [write],
        });
      if (state === "accepted") outcome = "accepted";
    }
  } catch {
    outcome = "unsure";
  }
  if (!stopped) {
    try {
      await call("report", { result: outcome });
      say(
        outcome === "accepted"
          ? "Page signal reported. Check your inbox."
          : "Visit incomplete. Review Browser tasks.",
      );
    } catch {
      say("Could not report. Check Browser tasks before retrying.");
    }
  }
  finishReview();
};
