import { useEffect, useState } from "react";
import { problem, request, timestamp, title, useHousehold } from "./api";
import { Note } from "./ui";

import { Qualification, type Checks } from "./Qualification";

export type Visit = {
  case: string;
  site: string;
  start: string;
  hosts: string[];
  needed: string[];
  terms: string;
  digest: string;
  goal: string;
  qualified: boolean;
  monitoring?: boolean;
  historical?: boolean;
  relist?: boolean;
  discovery?: string;
  listing?: string;
  task?: string;
  episodes?: number;
  interventions?: number;
  verified?: number;
  deadline?: number;
  disclosures: { host: string; fields: string[]; follow_up: boolean }[];
  mode?: string;
  confirmation?: { sender: string; sender_address?: string; code_field?: string };
  model?: { revision: string; provider: string };
  details: Record<string, string>;
  state: string;
  step: number;
  attempt: string;
  screen: { image?: string; reason?: string; choices?: Record<string, string>[] };
};

function LiveVisit({ visit: v, refresh }: { visit: Visit; refresh: () => void }) {
  const { data, brokerName, change, busy } = useHousehold();
  const [channel, setChannel] = useState("local");
  const cloud = channel === "cloud" || channel === "cloud_mcp";
  const [provider, setProvider] = useState("");
  const [share, setShare] = useState(false);
  const [handoff, setHandoff] = useState<{ packet: unknown; ticket?: string; state: string }>();
  const [interval, setInterval] = useState(90);
  const [text, setText] = useState("");
  const [assist, setAssist] = useState(false);
  const [agree, setAgree] = useState(false);
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const subject = { profile_id: data.profile.id, site: v.case };
  const waiting = v.state === "waiting";
  async function send(action: string, fields: object = {}) {
    const response = await change<{ packet: unknown; ticket?: string; state: string }>(
      "visits/" + action,
      { ...subject, ...fields },
      { refresh: false },
    );
    if (response) {
      if (action === "approve" || action === "stop") setAgree(false);
      if (action === "approve" || action === "client" || action === "stop")
        setHandoff(response.packet ? response : undefined);
      refresh();
    }
  }
  function input(fields: object) {
    void send("input", { attempt: v.attempt, ...fields });
  }
  const partial = v.goal === "verification_email";
  const pilot = v.goal === "request";
  const [listing, setListing] = useState("");
  const ready = [
    "idle",
    "expired",
    "stopped",
    "interrupted",
    "changed",
    "failed",
    "blocked",
    "broken",
  ].includes(v.state);
  return (
    <section className="stack" tabIndex={-1} id={v.task ? "visit-" + v.task : undefined}>
      <h3>
        {brokerName(v.site)} · {title(v.state)} {v.step > 0 && "· Step " + v.step}
      </h3>
      {v.listing && <p style={{ overflowWrap: "anywhere" }}>Affected listing · {v.listing}</p>}
      {!!v.episodes && (
        <p>
          {v.episodes} accepted · {v.verified} verified absent · {v.interventions} owner
          interventions
        </p>
      )}
      {v.state === "monitor_review" && (
        <Note warning>
          Independent checks could not establish the current listing. Check the original record and
          any outstanding request privately. Automatic sends are on hold.
        </Note>
      )}
      {["broken", "blocked", "changed", "failed"].includes(v.state) && (
        <Note warning>
          The site refused the visit or changed its form.{" "}
          <a href={v.start} target="_blank" rel="noreferrer">
            Continue on the approved site
          </a>
        </Note>
      )}
      {partial && (
        <Note>
          PeopleConnect covers Intelius and related brands. This visit requests a verification email
          only. Open the email privately to continue. Suppression still needs you.
        </Note>
      )}
      {v.state === "mail_review" && (
        <Note warning>
          Check the original message in your mailbox. The app could not verify a single, current
          removal link. Match the sender, listing and destination before taking action.
        </Note>
      )}
      {v.state === "pending_mail" && v.deadline && (
        <Note>Waiting for a verified removal email until {timestamp(v.deadline)}.</Note>
      )}
      {v.state === "dispatched" && (
        <Note warning>
          One request was dispatched. The confirmation template has not been verified. Check the
          original mailbox for this listing and complete only the broker’s removal verification.
          Other sends stay on hold. No removal has been established.
        </Note>
      )}
      {ready && !pilot && (
        <>
          <p>
            Scripts on the page can read what you enter. Approved hosts include {v.hosts.join(", ")}
            .
          </p>
          {v.needed.length !== Object.keys(v.details).length ? (
            <Note warning>
              Save one value for each of {v.needed.join(", ")} in Family and check processing is
              enabled.
            </Note>
          ) : (
            <>
              {v.monitoring && (
                <Note>
                  {v.discovery &&
                    "Find one exact full name, city and state match under " + v.discovery + ". "}
                  Recheck the URL and search after seven days and again at least 48 hours later.
                  {v.historical && "Search each listed former name as well. "}
                  {v.relist
                    ? "If the record returns at a new address, check the name and location on both the page and search results before requesting removal again."
                    : "Remove only the same verified returning record."}
                </Note>
              )}
              {pilot ? (
                <>
                  <Note warning>
                    One live request in the isolated browser. The broker receives your listing URL
                    and email. The name and location below must match the listing. The response and
                    verification email still require private review.
                  </Note>
                  <label>
                    Exact public listing URL
                    <input
                      type="url"
                      autoComplete="off"
                      value={listing}
                      maxLength={512}
                      onChange={(e) => {
                        setListing(e.target.value);
                        setAgree(false);
                      }}
                    />
                  </label>
                </>
              ) : (
                <label>
                  Browser
                  <select
                    value={channel}
                    onChange={(e) => {
                      setChannel(e.target.value);
                      setAgree(false);
                      setShare(false);
                      setAssist(false);
                    }}
                  >
                    <option value="local">Isolated local browser</option>
                    <option value="mcp">Local browser with my MCP agent</option>
                    {!v.monitoring && !v.confirmation?.code_field && (
                      <>
                        <option value="chrome">My Chrome extension</option>
                        <option value="cloud">Cloud browser with a copied packet</option>
                        <option value="cloud_mcp">Cloud browser with a local MCP client</option>
                      </>
                    )}
                  </select>
                </label>
              )}
              {cloud && (
                <>
                  <label>
                    Provider name
                    <input
                      value={provider}
                      maxLength={64}
                      onChange={(e) => setProvider(e.target.value)}
                    />
                  </label>
                  <label>
                    <input
                      type="checkbox"
                      checked={share}
                      onChange={(e) => setShare(e.target.checked)}
                    />{" "}
                    The provider sees every detail below. A copied packet cannot be recalled. It
                    authorizes one visit for 15 minutes.
                  </label>
                </>
              )}
              {channel === "mcp" && (
                <>
                  <p>My agent may see isolated verification images and answer up to three times.</p>
                  <label>
                    <input
                      type="checkbox"
                      checked={share}
                      onChange={(e) => setShare(e.target.checked)}
                    />{" "}
                    Also show my agent the actual field values
                  </label>
                </>
              )}
              {channel === "chrome" && (
                <Note>
                  Chrome and its extensions can see these details. Use your own private browser
                  profile and keep the dashboard open.
                </Note>
              )}
              {channel === "local" && v.model && (
                <label>
                  <input
                    type="checkbox"
                    checked={assist}
                    onChange={(e) => setAssist(e.target.checked)}
                  />{" "}
                  Send only the challenge image to {v.model.provider} for up to three attempts.
                </label>
              )}
              {channel === "local" && v.qualified && (
                <>
                  <label>
                    Days between checks
                    <input
                      type="number"
                      min="7"
                      max="365"
                      value={interval}
                      onChange={(e) => setInterval(Number(e.target.value))}
                    />
                  </label>
                  <p>
                    Run for one year while signed out. Remove a matching record again only after it
                    disappears and returns.
                  </p>
                </>
              )}
              {v.confirmation && (channel === "local" || channel === "mcp") && (
                <p>
                  The app will check for removal mail from{" "}
                  {v.confirmation.sender_address || v.confirmation.sender} and{" "}
                  {v.confirmation.code_field
                    ? "use one verified removal code"
                    : "open one verified link"}
                  .
                </p>
              )}
              <ul>
                {v.disclosures?.map((step, index) => (
                  <li key={index}>
                    {step.follow_up ? "Follow-up" : "Form"} · {step.host} ·{" "}
                    {step.fields.length ? step.fields.map(title).join(", ") : "Open one link"}
                  </li>
                ))}
              </ul>
              <ul>
                {Object.entries(v.details).map(([field, value]) => (
                  <li key={field}>
                    {title(field)} · {value}
                  </li>
                ))}
              </ul>
              <label>
                <input
                  type="checkbox"
                  checked={agree}
                  onChange={(e) => setAgree(e.target.checked)}
                />{" "}
                {pilot
                  ? "I verified this exact listing belongs to me and approve one removal request."
                  : v.terms || "I approve these exact disclosures."}
              </label>
              <label>
                Password
                <input
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </label>
              <label>
                Browser visit authenticator code
                <input
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  value={otp}
                  onChange={(e) => setOtp(e.target.value)}
                />
              </label>
              <button
                disabled={
                  !agree ||
                  !password ||
                  !otp ||
                  busy ||
                  (pilot && !listing) ||
                  (cloud && (!provider.trim() || !share))
                }
                onClick={() => {
                  void send("approve", {
                    digest: v.digest,
                    standing: channel === "local" && v.qualified,
                    channel,
                    provider: cloud ? provider.trim() : "",
                    share_values: share,
                    interval,
                    model: assist ? v.model?.revision : null,
                    details: pilot ? { ...v.details, profile_url: listing } : v.details,
                    agree,
                    verification: { password, otp },
                  });
                  setPassword("");
                  setOtp("");
                }}
              >
                {channel !== "local"
                  ? "Approve one 15-minute handoff"
                  : v.qualified
                    ? "Approve and start"
                    : "Approve one owner test for 24 hours"}
              </button>
            </>
          )}
        </>
      )}
      {handoff && v.state === handoff.state && (
        <>
          {(channel === "mcp" || channel === "cloud_mcp") && (
            <p>
              Run <code>bash tools/agent.sh connect</code>, paste this code, then use{" "}
              <code>bash tools/agent.sh {cloud ? "cloud" : "recipe"}</code> as your MCP server.
            </p>
          )}
          {channel === "chrome" && (
            <p>
              Copy this pairing code. Open the extension on this dashboard and select Run an
              approved visit.
            </p>
          )}
          {channel === "cloud" && (
            <p>
              Paste this single request into your provider’s browser agent. Report the response
              below before the packet expires.
            </p>
          )}
          <label>
            {channel === "cloud" ? "Private packet" : "Pairing code"}
            <textarea
              readOnly
              rows={4}
              autoComplete="off"
              spellCheck={false}
              onFocus={(e) => e.target.select()}
              value={
                typeof handoff.packet === "string" ? handoff.packet : JSON.stringify(handoff.packet)
              }
            />
          </label>
          {channel === "cloud" && (
            <div className="buttons">
              {["accepted", "failed", "unsure"].map((result) => (
                <button
                  key={result}
                  disabled={busy}
                  onClick={() =>
                    void send("client", { action: "report", result, ticket: handoff.ticket })
                  }
                >
                  {title(result)}
                </button>
              ))}
            </div>
          )}
        </>
      )}
      {v.state === "reported" && (
        <Note>
          The external browser reported acceptance. Check the result privately before treating it as
          complete.
        </Note>
      )}
      {v.state === "armed" && (
        <p>
          On this installation run <code>./tools/qualify.sh {v.site}</code>. Leave this panel open
          to watch.
        </p>
      )}
      {v.state === "uncertain" && (
        <Note warning>
          Delivery could not be established. Check the site and your inbox for the exact request.
          Leave it on hold if unsure.
        </Note>
      )}
      {v.task && ["uncertain", "mail_review", "dispatched"].includes(v.state) && (
        <details>
          <summary>Report a matching receipt</summary>
          <p>
            After completing any required verification, check the product and listing on your
            receipt. Reporting it closes this reminder and stops this visit. Duplicate sends stay
            blocked. This does not establish removal.
          </p>
          <button
            disabled={busy}
            onClick={() => void send("receipt", { attempt: v.attempt, received: true })}
          >
            I checked the receipt for this request
          </button>
        </details>
      )}
      {v.state === "owner_reported" && (
        <Note>
          Receipt reported privately. Duplicate sends stay blocked. Removal is unverified.
        </Note>
      )}
      {v.screen.image && (
        <>
          {waiting && (
            <p role="status">
              Needs you · {title(v.screen.reason || "Verification")}.{" "}
              {v.screen.choices
                ? "The search did not identify one clear record. Pick only a listing you recognize."
                : "Automatic verification did not finish. Complete only the displayed check."}
              {v.deadline && " Before " + timestamp(v.deadline) + "."} The browser rechecks your
              approval and continues automatically.
            </p>
          )}
          <button
            type="button"
            disabled={!waiting || !!v.screen.choices}
            className="visit-frame"
            aria-label="Interact with the live page"
            onClick={(e) => {
              const r = e.currentTarget.getBoundingClientRect();
              input({
                x: Math.floor(((e.clientX - r.left) * 1000) / r.width),
                y: Math.floor(((e.clientY - r.top) * 720) / r.height),
              });
            }}
          >
            <img alt="Your isolated browser" src={"data:image/jpeg;base64," + v.screen.image} />
          </button>
          {waiting &&
            (v.screen.choices ? (
              v.screen.choices.map((c, i) => (
                <button key={i} onClick={() => input({ choice: i })}>
                  {Object.values(c).join(" · ")}
                </button>
              ))
            ) : (
              <>
                <label>
                  Type in the selected control
                  <input
                    autoComplete="off"
                    type="password"
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                  />
                </label>
                <div className="actions">
                  <button
                    onClick={() => {
                      input({ text });
                      setText("");
                    }}
                  >
                    Type
                  </button>
                  {["Tab", "Backspace", "Enter"].map((k) => (
                    <button key={k} onClick={() => input({ key: k })}>
                      {k}
                    </button>
                  ))}
                </div>
              </>
            ))}
        </>
      )}
      {pilot && ready && v.task && (
        <button onClick={() => void send("stop")}>Dismiss this unsent attempt</button>
      )}
      {!ready && !["uncertain", "owner_reported"].includes(v.state) && (
        <button onClick={() => void send("stop")}>Stop and revoke</button>
      )}
    </section>
  );
}
export function WebVisits() {
  const { data } = useHousehold();
  const [rows, setRows] = useState<Visit[]>([]);
  const [checks, setChecks] = useState<Checks>();
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  const pid = data.profile.id;
  const target = location.hash.split("#action-center/visit/")[1];
  const activeTask = rows.find((v) => v.task && v.task === target)?.task;
  useEffect(() => {
    if (activeTask) document.getElementById("visit-" + activeTask)?.focus();
  }, [activeTask]);
  useEffect(() => {
    let active = true;
    let timer: number;
    async function load() {
      try {
        const query = "?profile_id=" + encodeURIComponent(pid);
        const [result, inspection] = await Promise.all([
          request<Visit[]>("visits" + query),
          request<Checks>("qualification" + query),
        ]);
        if (!active) return;
        setRows(result);
        setChecks(inspection);
        setError("");
        timer = window.setTimeout(
          load,
          result.some((v) =>
            [
              "armed",
              "paired",
              "pairing",
              "chrome",
              "queued",
              "running",
              "waiting",
              "admitted",
            ].includes(v.state),
          )
            ? 900
            : inspection.pending.length
              ? 3500
              : 10000,
        );
      } catch (e) {
        if (active) {
          setRows([]);
          setChecks(undefined);
          setError(problem(e));
        }
      }
    }
    void load();
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [pid, tick]);
  return (
    <>
      {error && <Note warning>{error}</Note>}
      {checks && (
        <Qualification
          key={pid + checks.manifest + checks.session + JSON.stringify(rows.map((v) => v.details))}
          checks={checks}
          visits={rows}
          refresh={() => setTick((t) => t + 1)}
        />
      )}
      {rows
        .filter((v) => v.goal !== "request" || v.state !== "idle")
        .sort((a, b) => Number(!!b.task) - Number(!!a.task))
        .map((v) => (
          <LiveVisit
            key={pid + v.case + v.digest + JSON.stringify(v.details)}
            visit={v}
            refresh={() => setTick((t) => t + 1)}
          />
        ))}
    </>
  );
}
