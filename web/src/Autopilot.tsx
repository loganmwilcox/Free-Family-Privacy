import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  Check as Tick,
  ExternalLink,
  Landmark,
  MailCheck,
  MailQuestion,
  Pause,
  Play,
  Rocket,
  Send,
  Settings2,
  Hourglass,
} from "lucide-react";
import { problem, quantity, request, timestamp, title, useHousehold } from "./api";
import type { AutopilotState, GuidedSite, Outreach } from "./contracts";
import {
  Check,
  Choice,
  Confirmation,
  Empty,
  ErrorNotice,
  Modal,
  Note,
  PageList,
  PageTitle,
  Panel,
  Pill,
  Row,
  SearchBox,
  Tabs,
  Tile,
} from "./ui";
import { AICard, EscalationModal, NotificationsCard, OfficialHubs, QuickCopyBar } from "./Extras";

const stateNames: Record<string, string> = {
  queued: "Queued",
  sending: "Sending",
  sent: "Sent",
  acknowledged: "Received",
  done: "Broker reported done",
  no_record: "No record found",
  needs_you: "Needs you",
  denied: "Declined",
  bounced: "Undeliverable",
  uncertain: "Delivery unknown",
  skipped: "Skipped",
  resolved: "Handled",
};
const mailboxErrors: Record<string, string> = {
  sign_in: "Your provider refused the app password. Create a new one and connect again.",
  unavailable: "The mail server could not be reached. We will keep trying.",
  limited: "Your provider's daily limit was reached. Sending resumes tomorrow.",
  restored: "This installation was restored from a backup. Connect the mailbox again.",
};

export function Progress({ value, total, label }: { value: number; total: number; label: string }) {
  return <progress className="progress" max={total || 1} value={value} aria-label={label} />;
}

/** Overview entry point. Hidden for read-only viewers. */
export function AutopilotCard() {
  const { data, go } = useHousehold();
  const pilot = data.autopilot;
  if (!pilot?.available) return null;
  const { counts } = pilot;
  const contacted = counts.total - counts.queued - counts.skipped - counts.undelivered;
  const status = !pilot.approved
    ? "Approve once. Requests, reminders and repeats then run on their own."
    : pilot.review
      ? pilot.review
      : !pilot.enabled
        ? "Paused. No requests are being sent."
        : `${contacted.toLocaleString()} of ${counts.total.toLocaleString()} in progress or settled · ${counts.settled.toLocaleString()} settled · ${counts.review ? counts.review.toLocaleString() + " need you" : "nothing needs you"}`;
  return (
    <section className="pilot-card" aria-label="Autopilot">
      <span className="pilot-icon">
        <Rocket aria-hidden="true" />
      </span>
      <div>
        <h2>
          Autopilot{" "}
          <Pill status={pilot.enabled && !pilot.review ? "active" : "gray"}>
            {pilot.simulated ? "Simulated" : pilot.enabled && !pilot.review ? "On" : "Off"}
          </Pill>
        </h2>
        <p>{status}</p>
        {pilot.approved && (
          <Progress value={contacted} total={counts.total} label="In progress or settled" />
        )}
      </div>
      <button className={pilot.approved ? "" : "primary"} onClick={() => go("Autopilot")}>
        {pilot.approved ? "Open" : "Set up"} <ArrowRight size={17} />
      </button>
    </section>
  );
}

function Step({
  n,
  name,
  done,
  children,
}: {
  n: number;
  name: string;
  done: boolean;
  children: React.ReactNode;
}) {
  return (
    <li className={done ? "step complete" : "step"}>
      <span className="step-mark" aria-hidden="true">
        {done ? <Tick size={18} /> : n}
      </span>
      <div className="stack">
        <h3>
          {name}
          {done && <span className="sr"> (complete)</span>}
        </h3>
        {children}
      </div>
    </li>
  );
}

function Details({ reload }: { reload: () => Promise<void> }) {
  const { data, change, busy } = useHousehold();
  return (
    <form
      className="stack"
      onSubmit={async (e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        const fields = ["first_name", "last_name", "city", "state", "phone", "address"]
          .map((kind) => ({ kind, value: String(form.get(kind) || "").trim() }))
          .filter((f) => f.value)
          .map((f) => ({ ...f, discover: true, brokers: [] }));
        const saved = await change("profile", {
          profile_id: data.profile.id,
          policy_version: data.profile.policy_version,
          name: `${form.get("first_name")} ${form.get("last_name")}`,
          identifiers: fields,
          authorized: true,
        });
        if (saved) await reload();
      }}
    >
      <div className="fields">
        <label>
          First name
          <input name="first_name" required maxLength={60} autoComplete="given-name" />
        </label>
        <label>
          Last name
          <input name="last_name" required maxLength={60} autoComplete="family-name" />
        </label>
        <label>
          City
          <input name="city" required maxLength={80} autoComplete="address-level2" />
        </label>
        <label>
          State
          <input name="state" required maxLength={40} autoComplete="address-level1" />
        </label>
        <label>
          Phone (optional)
          <input name="phone" maxLength={30} autoComplete="tel" />
        </label>
        <label>
          Street address (optional)
          <input name="address" maxLength={200} autoComplete="street-address" />
        </label>
      </div>
      <Check required>
        These are my own details. I agree to have them stored here, encrypted, and used for my
        privacy requests.
      </Check>
      <div className="buttons">
        <button className="primary" disabled={busy}>
          Save my details
        </button>
      </div>
    </form>
  );
}

function Connect({ pilot, reload }: { pilot: AutopilotState; reload: () => Promise<void> }) {
  const { data, change, busy } = useHousehold();
  const [provider, setProvider] = useState("auto");
  if (pilot.mailbox === "pending")
    return <p role="status">Checking {pilot.address}. This usually takes less than a minute.</p>;
  return (
    <form
      className="stack"
      onSubmit={async (e) => {
        e.preventDefault();
        const form = e.currentTarget;
        const f = new FormData(form);
        const body: Record<string, unknown> = {
          profile_id: data.profile.id,
          address: String(f.get("address")).trim(),
          password: String(f.get("password")),
          provider,
        };
        if (provider === "custom") {
          body.imap_host = String(f.get("imap_host")).trim().toLowerCase();
          body.smtp_host = String(f.get("smtp_host")).trim().toLowerCase();
          body.smtp_port = Number(f.get("smtp_port"));
        }
        if (await change("autopilot/mailbox", body)) {
          form.reset();
          await reload();
        }
      }}
    >
      <p>
        Requests go out from your own address, so brokers answer you. A free address used only for
        this keeps your main inbox quiet.
      </p>
      {pilot.mailbox === "failed" && (
        <Note warning>{mailboxErrors[pilot.mailbox_error || "unavailable"]}</Note>
      )}
      <div className="fields">
        <label>
          Email address
          <input name="address" type="email" required maxLength={254} autoComplete="off" />
        </label>
        <label>
          App password
          <input
            name="password"
            type="password"
            required
            maxLength={256}
            autoComplete="off"
            aria-describedby="app-password-help"
          />
        </label>
        <label>
          Provider
          <Choice value={provider} onChange={(e) => setProvider(e.target.value)}>
            <option value="auto">Detect from address</option>
            <option value="gmail">Gmail or Google Workspace</option>
            <option value="icloud">iCloud Mail</option>
            <option value="yahoo">Yahoo Mail</option>
            <option value="aol">AOL Mail</option>
            <option value="fastmail">Fastmail</option>
            <option value="zoho">Zoho Mail</option>
            <option value="custom">Other</option>
          </Choice>
        </label>
        {provider === "custom" && (
          <>
            <label>
              Incoming server (IMAP)
              <input name="imap_host" required placeholder="imap.example.com" />
            </label>
            <label>
              Outgoing server (SMTP)
              <input name="smtp_host" required placeholder="smtp.example.com" />
            </label>
            <label>
              Outgoing port
              <Choice name="smtp_port" defaultValue="465">
                <option value="465">465 (TLS)</option>
                <option value="587">587 (STARTTLS)</option>
              </Choice>
            </label>
          </>
        )}
      </div>
      <p id="app-password-help">
        An app password is a separate code from your provider, not your normal password. For Gmail,
        turn on 2-Step Verification, then{" "}
        <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">
          create one here
        </a>
        . Outlook and Proton do not support them.
      </p>
      <div className="buttons">
        <button className="primary" disabled={busy}>
          Connect mailbox
        </button>
      </div>
    </form>
  );
}

type Preview = {
  token: string;
  recipients: number;
  days: number;
  reminder_days?: number;
  subject: string;
  letter: string;
};
function Approval({ pilot, reload }: { pilot: AutopilotState; reload: () => Promise<void> }) {
  const { data, change, busy } = useHousehold();
  const [preview, setPreview] = useState<{
    plan: { include_new: boolean; repeat_days: number };
    result: Preview;
  }>();
  const plan = pilot.plan;
  const required = ["name", "first_name", "last_name"];
  const suggested = [...required, "middle_name", "city", "state"];
  return (
    <>
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          const body = {
            profile_id: data.profile.id,
            fields: f.getAll("fields").map(String),
            groups: f.getAll("groups").map(String),
            include_new: f.has("include_new"),
            summary: f.has("summary"),
            daily: Number(f.get("daily")),
            repeat_days: Number(f.get("repeat_days")),
            jurisdiction: String(f.get("jurisdiction") || "voluntary"),
            warmup: f.has("warmup"),
          };
          const result = await change<Preview>("autopilot/preview", body, { refresh: false });
          if (result) setPreview({ plan: body, result });
        }}
      >
        <fieldset>
          <legend>Share these details to find my record</legend>
          {pilot.fields.map((f) => (
            <Check
              key={f.id}
              name="fields"
              value={f.id}
              defaultChecked={plan ? plan.fields.includes(f.id) : suggested.includes(f.kind)}
            >
              {title(f.kind)} <span className="muted">{f.value}</span>
            </Check>
          ))}
        </fieldset>
        <fieldset>
          <legend>Contact these brokers</legend>
          {pilot.groups.map((g) => (
            <Check
              key={g.id}
              name="groups"
              value={g.id}
              defaultChecked={plan ? plan.groups.includes(g.id) : g.default}
            >
              {g.label} <b>{g.count.toLocaleString()}</b>
              <span className="muted block">{g.detail}</span>
            </Check>
          ))}
        </fieldset>
        {pilot.jurisdictions?.length > 0 && (
          <label>
            Privacy law to cite (only where you live)
            <Choice name="jurisdiction" defaultValue={plan?.jurisdiction || "voluntary"}>
              {pilot.jurisdictions.map((j) => (
                <option key={j.code} value={j.code}>
                  {j.name}
                  {j.code !== "voluntary" ? ` — ${j.law}` : ""}
                  {pilot.suggested_jurisdiction === j.code ? " (matches your state)" : ""}
                </option>
              ))}
            </Choice>
          </label>
        )}
        <Check name="include_new">
          Include new brokers added to these groups by future updates
        </Check>
        <details>
          <summary>Pace and repeats</summary>
          <div className="stack">
            <div className="fields">
              <label>
                Requests per day
                <Choice name="daily" defaultValue={String(plan?.daily || 40)}>
                  {[10, 20, 40, 60, 100].map((n) => (
                    <option key={n}>{n}</option>
                  ))}
                </Choice>
              </label>
              <label>
                Repeat every
                <Choice name="repeat_days" defaultValue={String(plan?.repeat_days || 180)}>
                  <option value="90">3 months</option>
                  <option value="180">6 months</option>
                  <option value="365">12 months</option>
                </Choice>
              </label>
            </div>
            <Check name="warmup" defaultChecked={plan?.warmup ?? true}>
              Warm up my mailbox gradually (10/day at first, then ramp up — protects new email
              accounts)
            </Check>
            <Check name="summary" defaultChecked={plan?.summary ?? true}>
              Email me a short monthly summary
            </Check>
          </div>
        </details>
        <div className="buttons">
          <button className="primary" disabled={busy}>
            Review the letter
          </button>
        </div>
      </form>
      {preview && (
        <Modal title="Approve your request" onClose={() => setPreview(undefined)}>
          <p>
            This letter goes to <b>{preview.result.recipients.toLocaleString()} broker contacts</b>{" "}
            from {pilot.address}, over about {quantity(preview.result.days, "day")}. One reminder
            follows after {preview.result.reminder_days || 45} days without an answer. You can pause
            at any time. Eligible requests repeat after {preview.plan.repeat_days} days.{" "}
            {preview.plan.include_new
              ? "New brokers in these groups can receive your details after updates."
              : "New broker destinations require another approval."}
          </p>
          <pre className="letter">
            {preview.result.subject}
            {"\n\n"}
            {preview.result.letter}
          </pre>
          <Note>
            Some brokers may not have these details yet. Share only what you are comfortable
            sending. Email that has gone out cannot be recalled.
          </Note>
          <div className="buttons end">
            <button onClick={() => setPreview(undefined)} disabled={busy}>
              Go back
            </button>
            <button
              className="primary"
              disabled={busy}
              onClick={async () => {
                const ok = await change(
                  "autopilot/enable",
                  { ...preview.plan, token: preview.result.token },
                  { success: "Autopilot is on. You can close this page." },
                );
                if (ok) {
                  setPreview(undefined);
                  await reload();
                }
              }}
            >
              <Rocket size={18} /> Approve and start
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}

function Setup({ pilot, reload }: { pilot: AutopilotState; reload: () => Promise<void> }) {
  const { data, go } = useHousehold();
  const kinds = new Set(pilot.fields.map((f) => f.kind));
  const named = kinds.has("name") || (kinds.has("first_name") && kinds.has("last_name"));
  const blank = !data.profile.completeness && !pilot.fields.length;
  const ready = named && data.profile.authorized;
  return (
    <Panel title="Three steps, then you are done">
      <ol className="steps">
        <Step n={1} name="Add your details" done={ready}>
          {ready ? (
            <p>
              {quantity(pilot.fields.length, "detail")} saved.{" "}
              <button className="link" onClick={() => go("Family")}>
                Edit
              </button>
            </p>
          ) : blank ? (
            <Details reload={reload} />
          ) : (
            <p>
              Add your full name and turn on consent.{" "}
              <button className="link" onClick={() => go("Family")}>
                Open Family
              </button>
            </p>
          )}
        </Step>
        <Step n={2} name="Connect an email address" done={pilot.mailbox === "ok"}>
          {pilot.mailbox === "ok" ? (
            <p>{pilot.address} is connected.</p>
          ) : ready ? (
            <Connect pilot={pilot} reload={reload} />
          ) : (
            <p>Finish step 1 first.</p>
          )}
        </Step>
        <Step n={3} name="Approve once" done={false}>
          {ready && pilot.mailbox === "ok" ? (
            <Approval pilot={pilot} reload={reload} />
          ) : (
            <p>You will see the exact letter and who receives it before anything is sent.</p>
          )}
        </Step>
      </ol>
    </Panel>
  );
}

function Drop({ california }: { california: boolean }) {
  return (
    <section className={california ? "drop highlight" : "drop"}>
      <Tile icon={Landmark} color="violet" />
      <div>
        <h2>{california ? "Do this first: California DROP" : "Live in California?"}</h2>
        <p>
          The state runs a free service that sends one deletion request to every registered data
          broker. Brokers must check it at least every 45 days.
        </p>
      </div>
      <a
        className={"button" + (california ? " primary" : "")}
        href="https://privacy.ca.gov/drop/"
        target="_blank"
        rel="noreferrer"
      >
        Open DROP <ExternalLink size={16} />
      </a>
    </section>
  );
}

function Guided({ pilot, reload }: { pilot: AutopilotState; reload: () => Promise<void> }) {
  const { data, change, busy } = useHousehold();
  const [all, setAll] = useState(false);
  const [find, setFind] = useState("");
  const now = Date.now() / 1000;
  const finished = (s: GuidedSite) => !!s.done_at && (s.due_at || 0) > now;
  const pool = pilot.guided.filter(
    (s) =>
      (all || s.priority) &&
      (s.name + " " + s.covers_names.join(" ")).toLowerCase().includes(find.toLowerCase()),
  );
  const items = [...pool.filter((s) => !finished(s)), ...pool.filter(finished)];
  const left = pilot.guided.filter((s) => s.priority && !finished(s));
  const minutes = left.reduce((sum, s) => sum + s.minutes, 0);
  return (
    <Panel
      title="Quick opt-outs"
      action={
        <Pill status={left.length ? "pending" : "completed"}>
          {left.length ? `${left.length} left · about ${minutes} min` : "All done"}
        </Pill>
      }
    >
      <p>
        These people-search sites need their own web form, usually with a CAPTCHA. Open one, opt
        out, then tick it off. It comes back in six months for a recheck.
      </p>
      <Progress
        value={pilot.guided_done}
        total={pilot.guided_total}
        label="Quick opt-outs finished"
      />
      <QuickCopyBar
        sites={pilot.guided.filter((s) => !s.done_at || (s.due_at || 0) < Date.now() / 1000)}
      />
      <div className="toolbar">
        <SearchBox value={find} onChange={setFind} placeholder="Search opt-out sites" />
        <Tabs
          values={["Most important", "All sites"] as const}
          current={all ? "All sites" : "Most important"}
          onSelect={(v) => setAll(v === "All sites")}
        />
      </div>
      <PageList
        key={String(all) + find}
        items={items}
        limit={8}
        render={(s) => (
          <Row
            key={s.id}
            icon={
              <input
                type="checkbox"
                aria-label={"Done with " + s.name}
                checked={finished(s)}
                disabled={busy}
                onChange={async (e) => {
                  await change("autopilot/guided", {
                    profile_id: data.profile.id,
                    broker_id: s.id,
                    done: e.target.checked,
                  });
                  await reload();
                }}
              />
            }
            title={s.name}
            detail={
              <>
                {s.covers_names.length > 0 && <>Also: {s.covers_names.join(", ")}. </>}
                {finished(s) ? "Recheck " + timestamp(s.due_at) : s.note}
              </>
            }
            end={
              <a className="button mini" href={s.url} target="_blank" rel="noreferrer">
                Opt out<span className="sr"> of {s.name}</span> <ExternalLink size={15} />
              </a>
            }
          />
        )}
      />
    </Panel>
  );
}

const filters = ["Needs you", "Settled", "Waiting", "Queued", "Problems", "All"] as const;
type Filter = (typeof filters)[number];
const groups: Record<Filter, string[]> = {
  "Needs you": ["needs_you", "denied", "uncertain", "bounced"],
  Settled: ["done", "no_record", "resolved"],
  Waiting: ["sent", "acknowledged"],
  Queued: ["queued", "sending"],
  Problems: ["bounced", "uncertain", "skipped"],
  All: Object.keys(stateNames),
};
function describe(r: Outreach) {
  if (r.state === "uncertain")
    return "Check your sent mail before marking this handled. Related requests are on hold.";
  if (r.state === "bounced") return "Delivery failed. Check the address before retrying.";
  if (r.reply && r.state !== "sent") return `${r.reply.from || "Reply"} · ${timestamp(r.reply.at)}`;
  if (r.reminded_at) return `Reminder attempted ${timestamp(r.reminded_at)}`;
  if (r.sent_at) return `Delivery attempted ${timestamp(r.sent_at)}`;
  return r.mailbox || "Contact no longer listed";
}
function Requests({ pilot, reload }: { pilot: AutopilotState; reload: () => Promise<void> }) {
  const { data, change, busy } = useHousehold();
  const [filter, setFilter] = useState<Filter>(pilot.counts.review ? "Needs you" : "All");
  const [find, setFind] = useState("");
  const [draft, setDraft] = useState<{
    recipient: string | null;
    subject: string;
    body: string;
    regulator: string;
    regulator_url: string;
    law: string;
    citation: string;
    disclaimer: string;
  }>();
  const act = async (r: Outreach, action: string) => {
    await change(`autopilot/requests/${r.id}`, { profile_id: data.profile.id, action });
    await reload();
  };
  const openEscalate = async (r: Outreach) => {
    const result = await change<typeof draft>(
      `autopilot/requests/${r.id}/escalate`,
      { profile_id: data.profile.id },
      { refresh: false },
    );
    if (result) setDraft(result);
  };
  const nowSec = Date.now() / 1000;
  const items = pilot.requests.filter(
    (r) =>
      groups[filter].includes(r.state) &&
      r.names.join(" ").toLowerCase().includes(find.toLowerCase()),
  );
  return (
    <>
      <Panel title="Requests">
        {filter === "Needs you" && pilot.counts.review > 0 && (
          <Note>
            Search your mailbox for the reference to open the original before using a link here.
            Never send a full ID number or a payment. Replies are sorted automatically, so check
            before you rely on one.
          </Note>
        )}
        <div className="toolbar">
          <SearchBox value={find} onChange={setFind} placeholder="Search requests" />
          <Tabs values={filters} current={filter} onSelect={setFilter} />
        </div>
        <PageList
          key={filter + find}
          items={items}
          limit={10}
          empty={filter === "Needs you" ? "Nothing needs you." : "No matching requests."}
          render={(r) => (
            <Row
              key={r.id}
              title={r.names.slice(0, 3).join(", ") + (r.names.length > 3 ? " and more" : "")}
              detail={
                <>
                  {describe(r)}
                  {groups["Needs you"].includes(r.state) && (
                    <span className="reference"> FP-{r.id.slice(0, 8)}</span>
                  )}
                  {r.reply?.summary && (
                    <span className="block">
                      {r.reply.summary}
                      {r.reply.ai_used ? " · AI summary" : ""}
                    </span>
                  )}
                  {r.state === "needs_you" && (r.reply?.expires_at || 0) > nowSec && (
                    <span className="block">
                      <strong>Confirm before {timestamp(r.reply?.expires_at)}</strong>
                    </span>
                  )}
                </>
              }
              end={
                <span className="buttons">
                  <Pill status={r.state}>{stateNames[r.state]}</Pill>
                  {r.reply?.portal_url && ["needs_you", "denied"].includes(r.state) && (
                    <a
                      className="button mini"
                      href={r.reply.portal_url}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Open {new URL(r.reply.portal_url).hostname} <ExternalLink size={14} />
                    </a>
                  )}
                  {["needs_you", "denied", "uncertain"].includes(r.state) && (
                    <button className="mini" disabled={busy} onClick={() => act(r, "resolve")}>
                      Mark handled
                    </button>
                  )}
                  {r.can_escalate && !pilot.simulated && (
                    <button className="mini" disabled={busy} onClick={() => void openEscalate(r)}>
                      Draft follow-up
                    </button>
                  )}
                  {["done", "no_record"].includes(r.state) && !pilot.simulated && (
                    <button className="mini" disabled={busy} onClick={() => act(r, "reopen")}>
                      Not settled
                    </button>
                  )}
                  {["bounced", "skipped"].includes(r.state) && (
                    <button className="mini" disabled={busy} onClick={() => act(r, "retry")}>
                      Retry
                    </button>
                  )}
                  {r.state === "queued" && (
                    <button className="mini" disabled={busy} onClick={() => act(r, "skip")}>
                      Skip
                    </button>
                  )}
                </span>
              }
            />
          )}
        />
      </Panel>
      {draft && <EscalationModal draft={draft} onClose={() => setDraft(undefined)} />}
    </>
  );
}

function Totals({ pilot }: { pilot: AutopilotState }) {
  const items = [
    ["Requests attempted", pilot.counts.sent_ever, Send, "blue"],
    ["Settled", pilot.counts.settled, MailCheck, "green"],
    ["Waiting", pilot.counts.waiting, Hourglass, "violet"],
    ["Need you", pilot.counts.review, MailQuestion, "gold"],
  ] as const;
  return (
    <section className="metrics" aria-label="Autopilot totals">
      {items.map(([name, count, icon, color]) => (
        <div className="metric" key={name}>
          <span>
            <Tile icon={icon} color={color} />
            {name}
          </span>
          <strong>{count.toLocaleString()}</strong>
        </div>
      ))}
    </section>
  );
}

export function Autopilot() {
  const { data, change, busy, go } = useHousehold();
  const [pilot, setPilot] = useState<AutopilotState>();
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [removing, setRemoving] = useState(false);
  const alive = useRef(true);
  const pid = data.profile.id;
  const reload = async () => {
    try {
      const next = await request<AutopilotState>("autopilot?profile_id=" + encodeURIComponent(pid));
      if (alive.current) {
        setPilot(next);
        setError("");
      }
    } catch (e) {
      if (alive.current) setError(problem(e));
    }
  };
  useEffect(() => {
    alive.current = true;
    if (data.profile.owner) void reload();
    return () => {
      alive.current = false;
    };
  }, [pid]);
  const pending =
    pilot?.mailbox === "pending" ||
    pilot?.ai?.status === "pending" ||
    pilot?.notifications?.status === "pending";
  useEffect(() => {
    if (!pending && !pilot?.enabled) return;
    const timer = setInterval(
      () => {
        if (!document.hidden) void reload();
      },
      pending ? 4000 : 60000,
    );
    return () => clearInterval(timer);
  }, [pending, pilot?.enabled]);

  if (!data.profile.owner)
    return (
      <>
        <PageTitle title="Autopilot" />
        <Empty>Only {data.profile.name} can see their Autopilot.</Empty>
      </>
    );
  if (!pilot)
    return (
      <>
        <PageTitle title="Autopilot" />
        {error ? <ErrorNotice text={error} /> : <p role="status">Loading…</p>}
      </>
    );
  const running = pilot.enabled && !pilot.review;
  const silent =
    running &&
    !pilot.simulated &&
    !!pilot.checked_at &&
    Date.now() / 1000 - pilot.checked_at > 86400;
  const setup = !pilot.approved || (!pilot.simulated && pilot.mailbox !== "ok");
  const send = async (path: string, body: object, success: string) => {
    if (await change(path, { profile_id: pid, ...body }, { success })) await reload();
  };
  return (
    <>
      <PageTitle
        title="Autopilot"
        sub={
          setup
            ? "Approve once. Family Privacy handles the requests, replies and repeats."
            : running
              ? `Running since ${timestamp(pilot.granted_at)}`
              : "Paused"
        }
      >
        {pilot.approved && !pilot.simulated && !setup && (
          <>
            <button onClick={() => setEditing(true)}>
              <Settings2 /> Change
            </button>
            <button
              disabled={busy}
              onClick={() =>
                void send(
                  "autopilot/switch",
                  { enabled: !pilot.enabled },
                  pilot.enabled ? "Autopilot paused." : "Autopilot resumed.",
                )
              }
            >
              {pilot.enabled ? <Pause /> : <Play />}
              {pilot.enabled ? "Pause" : "Resume"}
            </button>
          </>
        )}
      </PageTitle>
      <ErrorNotice text={error} />
      {pilot.simulated && (
        <Note>This demo shows made-up progress for a made-up person. Nothing is sent.</Note>
      )}
      {!pilot.available && (
        <Note warning>
          Autopilot is turned off on this server. Set FP_EMAIL=true and restart to use it.
        </Note>
      )}
      {pilot.held_routes > 0 && (
        <Note warning>
          {pilot.held_routes} changed or retired routes are on hold. Review destinations before
          approving new requests.
        </Note>
      )}
      {pilot.review && (
        <Note warning>
          {pilot.review}{" "}
          <button className="link" onClick={() => setEditing(true)}>
            Review now
          </button>
        </Note>
      )}
      {silent && !pilot.mailbox_error && (
        <Note warning>
          Mail was last checked {timestamp(pilot.checked_at)}. If this computer has been on for a
          while, run ./setup.sh again to restart the mail process.
        </Note>
      )}
      {!setup && pilot.mailbox_error && <Note warning>{mailboxErrors[pilot.mailbox_error]}</Note>}
      {pilot.california && <Drop california />}
      {setup && pilot.available ? <Setup pilot={pilot} reload={reload} /> : null}
      {pilot.counts.total > 0 && <Totals pilot={pilot} />}
      <Guided pilot={pilot} reload={reload} />
      <OfficialHubs pilot={pilot} reload={reload} />
      {pilot.counts.total > 0 && <Requests pilot={pilot} reload={reload} />}
      {!pilot.california && <Drop california={false} />}
      {pilot.approved && <AICard pilot={pilot} reload={reload} />}
      {pilot.approved && <NotificationsCard pilot={pilot} reload={reload} />}
      {pilot.address && !pilot.simulated && (
        <Panel title="Mailbox">
          <Row
            title={pilot.address}
            detail={
              pilot.checked_at ? "Last checked " + timestamp(pilot.checked_at) : "Not checked yet"
            }
            end={
              <button className="negative" disabled={busy} onClick={() => setRemoving(true)}>
                Disconnect
              </button>
            }
          />
        </Panel>
      )}
      {editing && (
        <Modal title="Change Autopilot" onClose={() => setEditing(false)}>
          <p>
            To add or correct details, open{" "}
            <button className="link" onClick={() => go("Family")}>
              Family
            </button>
            .
          </p>
          <Approval
            pilot={pilot}
            reload={async () => {
              setEditing(false);
              await reload();
            }}
          />
        </Modal>
      )}
      {removing && (
        <Confirmation
          title="Disconnect this mailbox?"
          button="Disconnect"
          destructive
          onCancel={() => setRemoving(false)}
          onConfirm={async () => {
            await send("autopilot/mailbox/remove", {}, "Mailbox disconnected.");
            setRemoving(false);
          }}
        >
          <p>
            This deletes the saved app password and stops Autopilot. Also revoke the app password
            with your provider.
          </p>
        </Confirmation>
      )}
    </>
  );
}
