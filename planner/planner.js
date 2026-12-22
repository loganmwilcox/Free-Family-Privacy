"use strict";
const el = (id) => document.getElementById(id);
const template = catalog.template;
const services = new Map(catalog.services.map((s) => [s.id, s]));
const service = () => services.get(el("service").value);
const value = (id) => el(id).value.trim();
let generation = 0;

function preview() {
  const row = service();
  const fields = {
    product: row?.product || "[Service]",
    person: value("person") || "[Your name]",
    email: value("email") || "[Email address]",
  };
  el("recipient").textContent = "To: Privacy team, " + fields.product;
  el("address").textContent =
    row?.email || "Select a service to see its contact";
  el("letter").textContent = template.replace(
    /\{\{(product|person|email)\}\}/g,
    (_, key) => fields[key],
  );
  el("status").textContent = "";
}
function filter() {
  const q = value("find").toLowerCase(),
    region = value("region");
  const matches = catalog.services.filter(
    (s) =>
      (!region || region === s.region) &&
      [s.product, ...s.domains].some((part) => part.toLowerCase().includes(q)),
  );
  const options = matches.map(
    (s) => new Option(s.product + " · " + s.email, s.id),
  );
  el("service").replaceChildren(
    new Option(
      matches.length ? "Select a service" : "No matching services",
      "",
    ),
    ...options,
  );
  preview();
}
function clear() {
  generation++;
  for (const node of document.querySelectorAll("input,select")) node.value = "";
  el("save").open = false;
  el("fileStatus").textContent = "";
  filter();
}
el("clear").onclick = () => {
  clear();
  el("find").focus();
};
el("find").oninput = el("region").onchange = filter;
el("service").onchange = el("person").oninput = el("email").oninput = preview;
function download(name, blob) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 2000);
}
function valid() {
  if (!service()) {
    el("service").focus();
    return false;
  }
  return (
    el("person").reportValidity() &&
    value("person").length > 0 &&
    el("email").reportValidity()
  );
}
el("copy").onclick = async () => {
  if (!valid()) {
    el("status").textContent =
      "Select a service and enter your name and email first.";
    return;
  }
  try {
    await navigator.clipboard.writeText(el("letter").textContent);
    el("status").textContent = "Copied. Clear your clipboard after pasting.";
  } catch {
    const range = document.createRange();
    range.selectNodeContents(el("letter"));
    getSelection().removeAllRanges();
    getSelection().addRange(range);
    el("status").textContent =
      "Use your device’s Copy command for the selected text.";
  }
};
el("reminder").onclick = () => {
  const now = new Date();
  const date = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 7);
  const stamp = now.toISOString().replace(/[-:]/g, "").split(".")[0] + "Z";
  const day =
    date.getFullYear() +
    String(date.getMonth() + 1).padStart(2, "0") +
    String(date.getDate()).padStart(2, "0");
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Family Privacy//Planner//EN",
    "BEGIN:VEVENT",
    "UID:" + crypto.randomUUID() + "@planner.invalid",
    "DTSTAMP:" + stamp,
    "DTSTART;VALUE=DATE:" + day,
    "SUMMARY:Review a privacy request",
    "END:VEVENT",
    "END:VCALENDAR",
    "",
  ];
  download(
    "reminder.ics",
    new Blob([lines.join("\r\n")], { type: "text/calendar" }),
  );
  el("status").textContent =
    "Reminder for " +
    date.toLocaleDateString() +
    ". This is a personal check-in, not a legal deadline.";
};

// Only an authenticated, bounded local draft crosses the file boundary.
const utf8 = new TextEncoder();
const tag = utf8.encode("family-privacy-plan-v1");
async function keyFor(password, salt) {
  const key = await crypto.subtle.importKey(
    "raw",
    utf8.encode(password),
    "PBKDF2",
    false,
    ["deriveKey"],
  );
  return crypto.subtle.deriveKey(
    { name: "PBKDF2", salt, iterations: 600000, hash: "SHA-256" },
    key,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"],
  );
}
async function planFile(open) {
  const session = ++generation;
  const password = el("password").value;
  const result = el("fileStatus");
  if (password.length < 14) {
    result.textContent = "Use at least 14 characters.";
    return;
  }
  if (!open && !valid()) {
    result.textContent = "Complete the request first.";
    return;
  }
  el("password").value = "";
  try {
    if (open) {
      const file = el("file").files[0];
      if (!file || file.size > 4096) throw Error();
      const bytes = new Uint8Array(await file.arrayBuffer());
      const key = await keyFor(password, bytes.slice(0, 16));
      const raw = await crypto.subtle.decrypt(
        { name: "AES-GCM", iv: bytes.slice(16, 28), additionalData: tag },
        key,
        bytes.slice(28),
      );
      const draft = JSON.parse(new TextDecoder().decode(raw));
      if (
        !services.has(draft.id) ||
        !["person", "email"].every(
          (k) =>
            typeof draft[k] === "string" &&
            draft[k].length <= el(k).maxLength &&
            !/[\r\n]/.test(draft[k]),
        )
      )
        throw Error();
      if (session !== generation) return;
      clear();
      for (const k of ["person", "email"]) el(k).value = draft[k];
      el("service").value = draft.id;
      preview();
      el("status").textContent =
        "Draft opened. Recheck the current recipient and your details.";
    } else {
      const content = utf8.encode(
        JSON.stringify({
          id: service().id,
          person: value("person"),
          email: value("email"),
        }),
      );
      const salt = crypto.getRandomValues(new Uint8Array(16)),
        iv = crypto.getRandomValues(new Uint8Array(12));
      const payload = await crypto.subtle.encrypt(
        { name: "AES-GCM", iv, additionalData: tag },
        await keyFor(password, salt),
        content,
      );
      if (session !== generation) return;
      download(
        "removal.fpplan",
        new Blob([salt, iv, payload], { type: "application/octet-stream" }),
      );
      result.textContent =
        "Keep the passphrase separately. It cannot be recovered.";
    }
  } catch {
    if (session === generation)
      result.textContent =
        "Could not process the plan. Check the file, passphrase and browser support.";
  }
}
el("download").onclick = () => planFile(false);
el("open").onclick = () => planFile(true);
el("fresh").textContent =
  "Catalog date · " +
  catalog.snapshot +
  " · " +
  (Date.now() - Date.parse(catalog.snapshot) > 180 * 86400000
    ? "Outdated snapshot. "
    : "") +
  "Contacts are unverified.";
clear();
addEventListener("pagehide", clear);
if (location.protocol !== "file:" && "serviceWorker" in navigator) {
  navigator.serviceWorker.register("./sw.js").catch(() => {
    el("fresh").textContent += " Offline caching unavailable.";
  });
}
