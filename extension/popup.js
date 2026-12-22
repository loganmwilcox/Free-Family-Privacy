"use strict";
const el = (id) => document.getElementById(id);
const say = (text) => (el("status").textContent = text);
const session = chrome.storage.session;

async function currentTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab;
}

async function show() {
  const { kit } = await session.get("kit");
  el("setup").hidden = !!kit;
  el("work").hidden = !kit;
  if (!kit) return;
  const site = matchSite((await currentTab())?.url, kit.sites);
  el("site").textContent = site
    ? "This page: " + site.name
    : "This page is not on your opt-out list. Choose Next site.";
  el("fill").disabled = !site;
  const chosen = new Set();
  el("fields").replaceChildren(
    ...kit.fields.map((field, index) => {
      const label = document.createElement("label");
      const box = document.createElement("input");
      box.type = "checkbox";
      box.value = index;
      // One value per kind. The first saved one is suggested.
      box.checked = !OPTIONAL.includes(field.kind) && !chosen.has(field.kind);
      chosen.add(field.kind);
      label.append(box, ` ${KINDS[field.kind]}: ${field.value}`);
      return label;
    }),
  );
}

el("load").addEventListener("click", async () => {
  try {
    const kit = parsePackage(el("package").value);
    await session.set({ kit, at: -1 });
    el("package").value = "";
    say("Loaded until you close the browser. Copy something else to clear your clipboard.");
    await show();
  } catch {
    say("That is not a package from Family Privacy. Copy it again.");
  }
});

el("fill").addEventListener("click", async () => {
  const { kit } = await session.get("kit");
  const tab = await currentTab();
  if (!kit || !matchSite(tab?.url, kit.sites)) return say("This page is not on your list.");
  const details = [...el("fields").querySelectorAll("input:checked")].map(
    (box) => kit.fields[Number(box.value)],
  );
  try {
    const [run] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: fillPage,
      args: [details],
    });
    const done = [...new Set(run?.result || [])].map((kind) => KINDS[kind].toLowerCase());
    say(done.length ? "Filled: " + done.join(", ") + "." : "No matching empty fields here.");
  } catch {
    say("The browser did not allow this page to be filled.");
  }
});

el("next").addEventListener("click", async () => {
  const { kit, at = -1 } = await session.get(["kit", "at"]);
  if (!kit) return;
  if (at + 1 >= kit.sites.length) return say("That was the last site.");
  await session.set({ at: at + 1 });
  await chrome.tabs.create({ url: kit.sites[at + 1].url });
});

el("forget").addEventListener("click", async () => {
  await session.clear();
  say("Forgotten.");
  await show();
});

show();
