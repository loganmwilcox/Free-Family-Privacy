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
  if (kit && kit.expires <= Date.now() / 1000) {
    await session.remove(["kit", "at"]);
    say("This handoff expired. Return to Action Center.");
    return show();
  }
  el("setup").hidden = !!kit;
  el("work").hidden = !kit;
  if (!kit) return;
  const site = matchSite((await currentTab())?.url, kit.sites);
  el("site").textContent = site
    ? "This page: " + site.name
    : "This is not the approved address. Choose Open approved page.";
  el("fill").disabled = !site;
  const chosen = new Set();
  el("fields").replaceChildren(
    ...kit.fields.map((field, index) => {
      const label = document.createElement("label");
      const box = document.createElement("input");
      box.type = "checkbox";
      box.value = index;
      // One value per kind. The first saved one is suggested.
      box.checked = !chosen.has(field.kind);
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
    say("Loaded for up to three minutes. Clear your clipboard.");
    await show();
  } catch {
    say("That is not a package from Family Privacy. Copy it again.");
  }
});

el("fill").addEventListener("click", async () => {
  const { kit } = await session.get("kit");
  const tab = await currentTab();
  if (
    !kit ||
    !matchSite(tab?.url, kit.sites) ||
    kit.expires <= Date.now() / 1000
  )
    return say("This page is not on your list.");
  const details = [...el("fields").querySelectorAll("input:checked")].map(
    (box) => kit.fields[Number(box.value)],
  );
  try {
    const [run] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: fillPage,
      args: [details, kit.sites[0].url, kit.expires],
    });
    const done = [...new Set(run?.result || [])].map((kind) =>
      KINDS[kind].toLowerCase(),
    );
    say(
      done.length
        ? "Filled: " +
            done.join(", ") +
            ". Review outlined fields and handle challenges yourself."
        : "No approved empty fields here. Check the exact address, form and required fields.",
    );
    if (done.length) {
      await session.remove(["kit", "at"]);
      await show();
    }
  } catch {
    say("The browser did not allow this page to be filled.");
  }
});

el("next").addEventListener("click", async () => {
  const { kit, at = -1 } = await session.get(["kit", "at"]);
  if (!kit || kit.expires <= Date.now() / 1000) return show();
  if (at + 1 >= kit.sites.length) return say("That was the last site.");
  await session.set({ at: at + 1 });
  await chrome.tabs.create({ url: kit.sites[at + 1].url });
});

el("forget").addEventListener("click", async () => {
  await session.remove(["kit", "at"]);
  say("Forgotten.");
  await show();
});

show();

el("recipe").addEventListener("click", async () => {
  const tab = await currentTab();
  const origin = new URL(tab.url).origin;
  if (
    !origin.startsWith("https://") &&
    !/^http:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/.test(origin)
  )
    return say("Open Family Privacy first.");
  await chrome.tabs.create({
    url:
      chrome.runtime.getURL("runner.html") +
      "#" +
      encodeURIComponent(JSON.stringify([tab.id, origin])),
  });
});
session.get("visit").then(({ visit }) => {
  if (!visit) return;
  el("stopVisit").hidden = false;
  el("stopVisit").onclick = async () => {
    await chrome.tabs.remove(visit).catch(() => {});
    // The controller owns the marker until its rules and permissions are removed.
    say("Closed the visit. Check Browser tasks before retrying.");
  };
});
