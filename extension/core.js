"use strict";
/* Shared by the popup and its tests. No network, no storage, no page access here. */

const KINDS = {
  name: "Full name",
  first_name: "First name",
  middle_name: "Middle name",
  last_name: "Last name",
  email: "Email",
  phone: "Phone",
  address: "Street address",
  city: "City",
  state: "State",
  birth_date: "Birth date",
};
// The more a detail reveals, the less it should be sent by default.
const OPTIONAL = ["phone", "address", "birth_date"];

/** Accept only the exact shape the app copies. */
function parsePackage(text) {
  if (typeof text !== "string" || text.length > 60000) throw new Error("size");
  const data = JSON.parse(text);
  if (data?.family_privacy_helper !== 1) throw new Error("format");
  if (!Array.isArray(data.fields) || !Array.isArray(data.sites)) throw new Error("format");
  const fields = data.fields
    .filter((f) => Object.hasOwn(KINDS, f?.kind) && typeof f.value === "string")
    .map((f) => ({ kind: f.kind, value: f.value.slice(0, 200) }))
    .filter((f) => f.value)
    .slice(0, 40);
  const sites = data.sites
    .filter((s) => typeof s?.name === "string" && siteHost(s.url))
    .map((s) => ({ name: s.name.slice(0, 100), url: s.url }))
    .slice(0, 400);
  if (!fields.length || !sites.length) throw new Error("empty");
  return { fields, sites };
}

function siteHost(url) {
  try {
    const parsed = new URL(url);
    if (parsed.protocol !== "https:" || parsed.username || parsed.port) return "";
    return parsed.hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}

/** The listed site this page belongs to, or undefined. */
function matchSite(url, sites) {
  const host = siteHost(url);
  return host
    ? sites.find((s) => {
        const listed = siteHost(s.url);
        return host === listed || host.endsWith("." + listed);
      })
    : undefined;
}

/** Runs inside the page after a click. Must stay self-contained. Returns what it filled. */
function fillPage(details) {
  const STATES =
    "AL Alabama,AK Alaska,AZ Arizona,AR Arkansas,CA California,CO Colorado,CT Connecticut,DE Delaware,DC District of Columbia,FL Florida,GA Georgia,HI Hawaii,ID Idaho,IL Illinois,IN Indiana,IA Iowa,KS Kansas,KY Kentucky,LA Louisiana,ME Maine,MD Maryland,MA Massachusetts,MI Michigan,MN Minnesota,MS Mississippi,MO Missouri,MT Montana,NE Nebraska,NV Nevada,NH New Hampshire,NJ New Jersey,NM New Mexico,NY New York,NC North Carolina,ND North Dakota,OH Ohio,OK Oklahoma,OR Oregon,PA Pennsylvania,RI Rhode Island,SC South Carolina,SD South Dakota,TN Tennessee,TX Texas,UT Utah,VT Vermont,VA Virginia,WA Washington,WV West Virginia,WI Wisconsin,WY Wyoming"
      .split(",")
      .map((s) => [s.slice(0, 2), s.slice(3)]);
  const NEVER =
    /password|passcode|card|cvv|cvc|routing|account.?(no|num)|\bssn\b|social.?sec|licen[cs]e|passport|captcha|verification|one.?time|\botp\b|user.?name|relative|company|employer/;
  const RULES = [
    ["email", /e-?mail/],
    ["first_name", /given-name|\bf(irst)?[ _-]?name\b|first ?name/],
    ["middle_name", /additional-name|middle/],
    ["last_name", /family-name|\bl(ast)?[ _-]?name\b|last ?name|surname/],
    ["phone", /\btel\b|phone|mobile/],
    ["birth_date", /\bbday\b|birth|\bdob\b/],
    ["address", /street|address(?!.*(2|city|state|zip))/],
    ["city", /address-level2|\bcity\b|\btown\b/],
    ["state", /address-level1|\bstate\b|province/],
    ["name", /full ?name|\byour ?name\b|\bname\b/],
  ];
  const values = Object.fromEntries(details.map((d) => [d.kind, d.value]));
  if (!values.name && values.first_name && values.last_name)
    values.name = values.first_name + " " + values.last_name;
  const visible = (el) => {
    const box = el.getBoundingClientRect();
    return (
      box.width > 4 &&
      box.height > 4 &&
      box.right + scrollX > 0 &&
      box.bottom + scrollY > 0 &&
      (el.checkVisibility?.({ opacityProperty: true, visibilityProperty: true }) ?? true)
    );
  };
  const filled = [];
  for (const el of document.querySelectorAll("input, select")) {
    const type = (el.getAttribute("type") || "text").toLowerCase();
    if (el.tagName === "INPUT" && !["text", "email", "tel", "search", "date"].includes(type))
      continue;
    if (el.disabled || el.readOnly || (el.value && el.tagName === "INPUT") || !visible(el)) continue;
    const own = [el.autocomplete, el.name, el.id, el.placeholder, el.getAttribute("aria-label")];
    const label = [...(el.labels || [])].map((l) => l.textContent);
    const hint = [...own, ...label]
      .join(" ")
      .replace(/([a-z])([A-Z])/g, "$1 $2")
      .toLowerCase()
      .replaceAll("_", " ");
    if (NEVER.test(hint)) continue;
    const kind = type === "email" ? "email" : RULES.find(([, rule]) => rule.test(hint))?.[0];
    const value = kind && values[kind];
    if (!value) continue;
    if (el.tagName === "SELECT") {
      if (kind !== "state") continue;
      const pair = STATES.find((s) => s.some((n) => n.toLowerCase() === value.trim().toLowerCase()));
      const wanted = (pair || [value]).map((v) => v.toLowerCase());
      const option = [...el.options].find((o) =>
        [o.value, o.text].some((v) => wanted.includes(v.trim().toLowerCase())),
      );
      if (!option || option.selected) continue;
      el.value = option.value;
    } else {
      if (type === "date" && !/^\d{4}-\d\d-\d\d$/.test(value)) continue;
      // Frameworks replace the setter, so use the original one.
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(el, value);
    }
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    filled.push(kind);
  }
  return filled;
}
