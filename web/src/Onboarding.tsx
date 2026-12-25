import { PermissionSlip } from "./Sending";
import { VerifyAccount } from "./Invitations";
import { useState } from "react";
import { Check as Tick, Rocket } from "lucide-react";
import { quantity, title, useHousehold } from "./api";
import type { AutopilotPlan, AutopilotState } from "./contracts";
import { Check, Choice, Modal, Note, PageList, Panel, Row, SearchBox } from "./ui";
import { OwnerVault, Preferences } from "./Family";

export const mailboxErrors: Record<string, string> = {
  oauth: "Microsoft sign-in expired or was declined. Start a new connection when ready.",
  sign_in:
    "The provider refused sign-in. Check the account and reconnect with a new app password or Microsoft sign-in.",
  smtp: "Could not reach the outgoing mail service securely. Check the sending server and port, then connect again.",
  imap: "Outgoing sign-in worked. Check that inbox access (IMAP) is enabled and the incoming server is correct.",
  cursor:
    "The inbox did not provide a safe starting point for new replies. Use a different mailbox.",
  unavailable:
    "Check the server names, encrypted connections and inbox access. Reconnect to run both checks again.",
  limited: "Your provider's daily limit was reached. Sending resumes tomorrow.",
  restored: "This installation was restored from a backup. Connect the mailbox again.",
};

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

type StepProps = { pilot: AutopilotState; reload: () => Promise<void> };

function Details({ pilot, reload }: StepProps) {
  const { data, change, busy } = useHousehold();
  const [historical, setHistorical] = useState(false);
  return (
    <form
      className="stack"
      onSubmit={async (e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        if (pilot.has_identifiers || data.profile.policy_version !== pilot.policy_version) {
          await reload();
          return;
        }
        const fields = [
          "first_name",
          "last_name",
          "city",
          "state",
          "phone",
          "address",
          "previous_name",
        ]
          .map((kind) => ({ kind, value: String(form.get(kind) || "").trim() }))
          .filter((f) => f.value)
          .map((f) => ({
            ...f,
            discover: form.has(
              ["first_name", "last_name", "city", "state"].includes(f.kind)
                ? "discovery"
                : "discover_" + f.kind,
            ),
            brokers: [],
            to_year: f.kind === "previous_name" ? Number(form.get("former_until")) || null : null,
          }));
        const saved = await change("profile", {
          profile_id: data.profile.id,
          policy_version: pilot.policy_version,
          frequency: form.get("frequency"),
          retention_days: Number(form.get("retention")),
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
          City (optional)
          <input name="city" maxLength={80} autoComplete="address-level2" />
        </label>
        <label>
          State (optional)
          <input name="state" maxLength={40} autoComplete="address-level1" />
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
      <Check checked={historical} onChange={(e) => setHistorical(e.target.checked)}>
        Add a former name (optional)
      </Check>
      {historical && (
        <div className="fields">
          <label>
            Former full name
            <input required name="previous_name" maxLength={120} autoComplete="off" />
          </label>
          <label>
            Last year used (optional)
            <input name="former_until" type="number" min={1800} max={new Date().getFullYear()} />
          </label>
        </div>
      )}
      <fieldset>
        <legend>Private matching (optional)</legend>
        <p>
          Choose which details can help find your own records locally. You choose email disclosures
          separately.
        </p>
        <Check name="discovery">Use my name and location for private searches</Check>
        <Check name="discover_phone">Use my phone for matching</Check>
        <Check name="discover_address">Use my street address for matching</Check>
        {historical && <Check name="discover_previous_name">Use my former name for matching</Check>}
      </fieldset>
      <div className="fields">
        <label>
          Review frequency
          <Choice name="frequency" defaultValue={data.profile.frequency}>
            {["weekly", "monthly", "quarterly"].map((v) => (
              <option key={v} value={v}>
                {title(v)}
              </option>
            ))}
          </Choice>
        </label>
        <label>
          Keep evidence for (days)
          <input
            name="retention"
            type="number"
            min={1}
            max={3650}
            required
            defaultValue={data.profile.retention_days}
          />
        </label>
      </div>
      <p>
        Keep only what you need. Shorter retention can erase older evidence. Never enter ID numbers,
        payment details or verification answers.
      </p>
      <Check required>
        These are my own details. I authorize encrypted storage, local processing and monitoring
        under the permissions I select.
      </Check>
      <div className="buttons">
        <button className="primary" disabled={busy}>
          Save my details
        </button>
      </div>
    </form>
  );
}

function Connect({ pilot, reload }: StepProps) {
  const { data, change, busy } = useHousehold();
  const [provider, setProvider] = useState("auto");
  if (pilot.mailbox === "pending" && pilot.outlook_pair)
    return (
      <div className="stack">
        <h4>Finish Microsoft sign-in</h4>
        <p>
          Only if you started this connection, open{" "}
          <a href="https://www.microsoft.com/devicelogin" target="_blank" rel="noreferrer">
            Microsoft device sign-in
          </a>{" "}
          and enter this code for {pilot.address}.
        </p>
        <strong>{pilot.outlook_pair.code}</strong>
        <p>
          Check your own application name and account. Never share the code. This page updates
          automatically.
        </p>
        <button
          onClick={async () => {
            if (await change("autopilot/mailbox/remove", { profile_id: data.profile.id }))
              await reload();
          }}
        >
          Cancel sign-in
        </button>
      </div>
    );
  if (pilot.mailbox === "pending")
    return (
      <p role="status">
        {pilot.mailbox_error &&
          "The first connection failed. Retrying automatically in two minutes. "}
        Checking {pilot.address}. Testing outgoing sign-in and read-only inbox access. No test email
        is sent. You can return later. If this takes more than a few minutes, ask the operator to
        check that the mail service is running.
      </p>
    );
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
          shared_inbox: f.has("shared_inbox"),
          ...(provider === "outlook" ? {} : { password: String(f.get("password")) }),
          provider,
        };
        if (provider === "custom") {
          body.imap_host = String(f.get("imap_host")).trim().toLowerCase();
          body.smtp_host = String(f.get("smtp_host")).trim().toLowerCase();
          body.smtp_port = Number(f.get("smtp_port"));
        }
        const input = form.elements.namedItem("password") as HTMLInputElement | null;
        if (input) input.value = "";
        if (await change("autopilot/mailbox", body)) {
          form.reset();
          await reload();
        }
      }}
    >
      <p>
        Use a separate address for privacy requests. An app password can open the entire mailbox. We
        test sign-in and read-only inbox access over encrypted connections without sending mail.
      </p>
      {provider !== "outlook" && (
        <details open={pilot.shared_inbox || undefined}>
          <summary>Use a shared household inbox</summary>
          <p>
            People with access to this inbox can read everyone's messages. Only use this if the
            provider supports sending and receiving plus addresses. Give each adult a different
            alias, such as household+alex@example.com.
          </p>
          <Check name="shared_inbox" defaultChecked={pilot.shared_inbox}>
            Sign in with the address before the plus suffix and send from my alias. Only replies
            with my exact alias and request reference will be matched. I will check other mail
            myself.
          </Check>
        </details>
      )}
      {pilot.mailbox === "failed" && (
        <Note warning>{mailboxErrors[pilot.mailbox_error || "unavailable"]}</Note>
      )}
      <div className="fields">
        <label>
          Email address
          <input
            name="address"
            type="email"
            required
            maxLength={254}
            autoComplete="off"
            defaultValue={pilot.address || ""}
          />
        </label>
        {provider !== "outlook" ? (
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
        ) : (
          <Note>
            Experimental · Use a personal Outlook.com account. Microsoft grants inbox access,
            sending and continued access while signed out. You still approve the exact requests
            separately.
          </Note>
        )}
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
            {pilot.outlook_available && <option value="outlook">Outlook.com · experimental</option>}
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
      {provider !== "outlook" && (
        <p id="app-password-help">
          An app password is a separate code from your provider, not your normal password. For
          Gmail, turn on 2-Step Verification, then{" "}
          <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">
            create one here
          </a>
          . Outlook requires Microsoft sign-in. Proton Bridge is unsupported.
        </p>
      )}
      <div className="buttons">
        <button className="primary" disabled={busy}>
          Connect mailbox
        </button>
      </div>
    </form>
  );
}

export type Preview = {
  web: Record<
    string,
    {
      details: Record<string, string>;
      hosts: string[];
      disclosures: { host: string; fields: string[]; follow_up: boolean }[];
      fallback?: { mailbox: string; names: string[] };
      terms: string;
      provider?: string;
      sender?: string;
      code?: boolean;
      monitor?: {
        prefix: string;
        discover: boolean;
        alias: boolean;
        relist: boolean;
        historical: boolean;
      };
    }
  >;
  token: string;
  recipients: number;
  days: number;
  reminder_days: number | null;
  sender: string;
  destinations: { mailbox: string; names: string[]; letter: string | null }[];
  subject: string;
  letter: string;
};

function Contacts({
  pilot,
  selected,
  setSelected,
}: {
  pilot: AutopilotState;
  selected: string[];
  setSelected: (next: string[]) => void;
}) {
  const [filter, setFilter] = useState("");
  const matches = pilot.pilot_contacts.filter((entry) =>
    [...entry.names, entry.mailbox].join(" ").toLowerCase().includes(filter.trim().toLowerCase()),
  );
  const chosen = pilot.pilot_contacts.filter((entry) => selected.includes(entry.id));
  return (
    <fieldset>
      <legend>Choose up to three contacts</legend>
      <p>
        Start with a people-search site you recognize. These contacts were filed with the California
        regulator. Verify the address and every brand before sharing anything.
      </p>
      <SearchBox placeholder="Find a registered contact" value={filter} onChange={setFilter} />
      <PageList
        key={filter}
        limit={4}
        items={matches}
        render={(entry) => (
          <Check
            key={entry.id}
            value={entry.id}
            checked={selected.includes(entry.id)}
            disabled={selected.length >= 3 && !selected.includes(entry.id)}
            onChange={(e) =>
              setSelected(
                e.target.checked
                  ? [...selected, entry.id]
                  : selected.filter((id) => id !== entry.id),
              )
            }
          >
            {entry.names.join(", ")} <span className="muted block">{entry.mailbox}</span>
          </Check>
        )}
      />
      <p role="status">{chosen.length} of 3 selected</p>
      {chosen.length > 0 && (
        <div className="tags">
          {chosen.map((entry) => (
            <button
              type="button"
              key={entry.id}
              onClick={() => setSelected(selected.filter((id) => id !== entry.id))}
            >
              Remove {entry.mailbox}
            </button>
          ))}
        </div>
      )}
    </fieldset>
  );
}

export function Approval({ pilot, reload }: StepProps) {
  const { data, change, busy, go, refresh } = useHousehold();
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [delegate, setDelegate] = useState(false);
  const [receipt, setReceipt] = useState<{ code: string; permission: string }>();
  const [preview, setPreview] = useState<{
    plan: AutopilotPlan & { profile_id: string; manager?: string; agent_name?: string };
    result: Preview;
  }>();
  const plan = pilot.draft || pilot.plan;
  const [limited, setLimited] = useState(!plan || !!plan.pilot);
  const [contacts, setContacts] = useState(
    plan?.pilot?.filter((id) => pilot.pilot_contacts.some((r) => r.id === id)) ?? [],
  );
  const [jurisdiction, setJurisdiction] = useState(plan?.jurisdiction || "voluntary");
  const suggested = pilot.fields.some((f) => f.kind === "name")
    ? ["name"]
    : ["first_name", "last_name"];
  const missing = limited && !contacts.length;
  const sites = delegate ? pilot.agent_web_sites : pilot.web_sites;
  return (
    <>
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          if (missing) return;
          const f = new FormData(e.currentTarget);
          const body = {
            profile_id: data.profile.id,
            ...(delegate
              ? {
                  manager: String(f.get("manager")).trim(),
                  agent_name: String(f.get("agent_name")).trim(),
                }
              : {}),
            fields: f.getAll("fields").map(String),
            web_sites: limited ? [] : f.getAll("web_sites").map(String),
            challenge_help: !limited && f.has("challenge_help"),
            groups: limited ? ["filed"] : f.getAll("groups").map(String),
            pilot: limited ? contacts : null,
            include_new: f.has("include_new"),
            summary: f.has("summary"),
            daily: Number(f.get("daily") || 10),
            repeat_days: Number(f.get("repeat_days") || 180),
            jurisdiction,
            skip_drop_filed: jurisdiction === "CA" && !limited && f.has("skip_drop_filed"),
            warmup: limited || f.has("warmup"),
          };
          if ((e.nativeEvent as SubmitEvent).submitter?.getAttribute("value") === "save") {
            if (
              await change("autopilot/setup", {
                profile_id: data.profile.id,
                action: "save",
                draft: body,
              })
            )
              go("Overview");
            return;
          }
          const result = await change<Preview>(
            delegate ? "mandates/mail/preview" : "autopilot/preview",
            body,
            { refresh: false },
          );
          if (result) setPreview({ plan: body, result });
        }}
      >
        {pilot.acting_as_agent && (
          <Note>
            Editing this as a personal plan replaces delegated sending. Review the sender before
            approving.
          </Note>
        )}
        {!data.demo && !pilot.enabled && (
          <>
            <Check checked={delegate} onChange={(e) => setDelegate(e.target.checked)}>
              Authorize another adult to send this plan
            </Check>
            {delegate && (
              <fieldset className="stack">
                <legend>Authorized agent</legend>
                <p>
                  The other adult can review the exact letter, shared details, mailbox address and
                  recipients. They must accept before delivery starts. This replaces any previous
                  sending permission.
                </p>
                <label>
                  Agent’s household username
                  <input name="manager" minLength={3} maxLength={48} required autoComplete="off" />
                </label>
                <label>
                  Agent’s name for the letter
                  <input
                    name="agent_name"
                    minLength={2}
                    maxLength={96}
                    required
                    autoComplete="off"
                  />
                </label>
                <p>
                  Use a dedicated address for this person. Replies remain in the connected mailbox.
                  Check that each provider accepts an agent.
                </p>
              </fieldset>
            )}
          </>
        )}
        {!limited && !!sites?.length && (
          <fieldset className="stack">
            <legend>Also remove web listings</legend>
            {sites.map((site) => (
              <label key={site}>
                <input type="checkbox" name="web_sites" value={site} />
                {site}
              </label>
            ))}
            <label>
              <input type="checkbox" name="challenge_help" />
              Use my configured model for challenge images only
            </label>
            <p>
              Web requests replace overlapping mail. Review details and terms on the next screen.
            </p>
          </fieldset>
        )}
        {pilot.draft && (
          <Note>Saved choices restored. Review the letter before anything is sent.</Note>
        )}
        <label>
          Coverage
          <Choice
            value={limited ? "pilot" : "recurring"}
            onChange={(e) => setLimited(e.target.value === "pilot")}
          >
            <option value="pilot">Supervised pilot · 1–3 contacts</option>
            <option value="recurring">Recurring requests · broker groups</option>
          </Choice>
        </label>
        {limited ? (
          <Contacts pilot={pilot} selected={contacts} setSelected={setContacts} />
        ) : (
          <fieldset>
            <legend>Contact these brokers</legend>
            {pilot.groups.map((g) => (
              <Check
                key={g.id}
                name="groups"
                value={g.id}
                defaultChecked={
                  plan
                    ? plan.groups.includes(g.id) && !(g.id === "filed" && plan.skip_drop_filed)
                    : g.id === "filed"
                }
              >
                {g.label} <b>{g.count.toLocaleString()}</b>
                <span className="muted block">{g.detail}</span>
              </Check>
            ))}
          </fieldset>
        )}
        <fieldset>
          <legend>Share these details to find my record</legend>
          <p>
            Your full name and sending address are required. Start there and leave other details
            private.
          </p>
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
        {pilot.jurisdictions?.length > 0 && (
          <label>
            Privacy law to cite (only where you live)
            <Choice
              name="jurisdiction"
              value={jurisdiction}
              onChange={(e) => setJurisdiction(e.target.value)}
            >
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
        {jurisdiction !== "voluntary" && (
          <Check key={jurisdiction} required>
            I live in this jurisdiction and have checked that I qualify. If unsure, use voluntary
            wording.
          </Check>
        )}
        {jurisdiction === "CA" &&
          !limited &&
          (pilot.drop ? (
            <Check name="skip_drop_filed" defaultChecked={plan?.skip_drop_filed === true}>
              Skip registered broker email contacts through DROP (
              {pilot.groups.find((g) => g.id === "filed")?.count} in this release). This overrides
              the registered group above, including reminders and fallback mail. Choose another
              group to keep sending email. Web visits stay separate.
            </Check>
          ) : (
            <Note>
              Already filed with California? Record your DROP date in Autopilot before excluding
              registered contacts.
            </Note>
          ))}
        {!limited && (
          <>
            {!delegate && (
              <Check name="include_new" defaultChecked={pilot.draft?.include_new ?? false}>
                Include new brokers added to these groups by future updates
              </Check>
            )}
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
                <Check name="summary" defaultChecked={plan?.summary ?? false}>
                  Email me a short monthly summary
                </Check>
              </div>
            </details>
          </>
        )}
        <div className="buttons">
          <button className="primary" disabled={busy || missing}>
            Review the letter
          </button>
          {!pilot.approved && !delegate && (
            <button value="save" disabled={busy || missing}>
              Save for later
            </button>
          )}
        </div>
      </form>
      {preview && (
        <Modal title="Approve your request" onClose={() => setPreview(undefined)}>
          <p>Approval lasts up to one year, including while signed out. Stop at any time.</p>
          {!!Object.keys(preview.result.web || {}).length && (
            <>
              {Object.entries(preview.result.web).map(([site, v]) => (
                <section key={site}>
                  <h3>{site}</h3>
                  <p>Scripts can read the form. Hosts include {v.hosts.join(", ")}.</p>
                  {v.monitor && (
                    <p>
                      {v.monitor.discover &&
                        "Find one exact full name, city and state match under " +
                          v.monitor.prefix +
                          ". "}
                      Check that URL and repeat the search{" "}
                      {v.monitor.historical
                        ? "using all listed names "
                        : v.monitor.alias && "including your alias "}
                      after seven days and again at least 48 hours later.{" "}
                      {v.monitor.relist
                        ? "A returning match at a new address needs a separate direct check and another search before sending again."
                        : "Repeat removal only for the same returning match."}
                    </p>
                  )}
                  {v.disclosures.map((step, index) => (
                    <p key={index}>
                      {step.follow_up ? "Follow-up" : "Form"} · {step.host} ·{" "}
                      {step.fields.length ? step.fields.map(title).join(", ") : "Open one link"}
                    </p>
                  ))}
                  <p>
                    {Object.entries(v.details)
                      .map(([k, value]) => title(k) + " · " + value)
                      .join(", ")}
                  </p>
                  <p>{v.terms}</p>
                  <p>
                    Check every {preview.plan.repeat_days} days and remove a returning match.{" "}
                    {v.provider
                      ? "Send challenge images to " + v.provider
                      : "Ask me for unresolved challenges."}{" "}
                    {v.fallback &&
                      "If refused before submission, send the reviewed letter for " +
                        v.fallback.names.join(", ") +
                        " to " +
                        v.fallback.mailbox +
                        ". "}
                    {v.sender &&
                      (v.code
                        ? "Use one verified removal code from "
                        : "Open verified removal links from ") +
                        v.sender +
                        "."}
                  </p>
                </section>
              ))}
              {!preview.plan.manager && (
                <>
                  <label>
                    Password
                    <input
                      type="password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                    />
                  </label>
                  <label>
                    Fresh authenticator code
                    <input value={otp} onChange={(e) => setOtp(e.target.value)} />
                  </label>
                </>
              )}
            </>
          )}
          {preview.plan.skip_drop_filed && (
            <Note>
              Registered broker contacts are excluded from email, including future additions to that
              group. Check your DROP status separately.
            </Note>
          )}
          {preview.plan.pilot ? (
            <>
              <p>
                Send from <b>{preview.result.sender}</b>. Each selected contact receives one
                request. No reminder, repeat or future recipient is authorized. A failed connection
                can retry before delivery.
              </p>
              {preview.result.destinations.map((entry) => (
                <div className="stack" key={entry.mailbox}>
                  <h3>{entry.names.join(", ")}</h3>
                  <p>{entry.mailbox}</p>
                  <pre tabIndex={0} className="letter">
                    {preview.result.subject}
                    {"\n\n"}
                    {entry.letter}
                  </pre>
                </div>
              ))}
            </>
          ) : (
            <>
              <p>
                This letter goes to{" "}
                <b>{preview.result.recipients.toLocaleString()} broker contacts</b> from{" "}
                {preview.result.sender}, over about {quantity(preview.result.days, "day")}. One
                reminder follows after {preview.result.reminder_days || 45} days without an answer.
                You can pause at any time. Eligible requests repeat after {preview.plan.repeat_days}{" "}
                days.{" "}
                {preview.plan.include_new
                  ? "New brokers in these groups can receive your details after updates."
                  : "New broker destinations require another approval."}
              </p>
              <details>
                <summary>Review all recipients and covered brands</summary>
                <PageList
                  items={preview.result.destinations}
                  limit={6}
                  render={(item) => (
                    <Row key={item.mailbox} title={item.names.join(", ")} detail={item.mailbox} />
                  )}
                />
              </details>
              <pre tabIndex={0} className="letter">
                {preview.result.subject}
                {"\n\n"}
                {preview.result.letter}
              </pre>
            </>
          )}
          <Note>
            Some brokers may not have these details yet. Share only what you are comfortable
            sending. Email that has gone out cannot be recalled.
          </Note>
          {preview.plan.manager ? (
            <form
              className="stack"
              onSubmit={async (e) => {
                e.preventDefault();
                const form = e.currentTarget;
                const { password, otp } = Object.fromEntries(new FormData(form));
                form.reset();
                const signed = await change<{ code: string; permission: string }>(
                  "mandates/mail",
                  {
                    ...preview.plan,
                    token: preview.result.token,
                    authorize_agent: true,
                    verification: { password, otp },
                  },
                  { refresh: false },
                );
                if (signed) {
                  setPreview(undefined);
                  setReceipt(signed);
                }
              }}
            >
              <Check required>
                I authorize {preview.plan.agent_name} ({preview.plan.manager}) to review these
                details and start this exact plan for me for up to one year.
              </Check>
              <VerifyAccount />
              <div className="buttons end">
                <button type="button" onClick={() => setPreview(undefined)}>
                  Go back
                </button>
                <button className="primary" disabled={busy}>
                  Grant sending permission
                </button>
              </div>
            </form>
          ) : (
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
                    {
                      ...preview.plan,
                      token: preview.result.token,
                      verification: Object.keys(preview.result.web || {}).length
                        ? { password, otp }
                        : null,
                    },
                    { success: "Autopilot is on. You can close this page." },
                  );
                  setPassword("");
                  setOtp("");
                  if (ok) {
                    setPreview(undefined);
                    await reload();
                  }
                }}
              >
                <Rocket size={18} aria-hidden="true" />{" "}
                {preview.plan.pilot ? "Approve pilot" : "Approve and start"}
              </button>
            </div>
          )}
        </Modal>
      )}
      {receipt && (
        <Modal
          title="Save your sending stop code"
          onClose={() => {
            setReceipt(undefined);
            void refresh();
          }}
        >
          <p>
            Keep this one-time display private. Use the code on the sign-in page to revoke sending.
            You can also revoke from Family.
          </p>
          <pre className="private-code">{receipt.code}</pre>
          <p>Ask the agent to open Family and review the plan. Nothing sends before they accept.</p>
          <PermissionSlip text={receipt.permission} />
          <button
            onClick={() => {
              setReceipt(undefined);
              go("Family");
              void refresh();
            }}
          >
            Done
          </button>
        </Modal>
      )}
    </>
  );
}

function FirstCheck({ pilot }: { pilot: AutopilotState }) {
  const { data, change, busy } = useHousehold();
  const sites = pilot.guided.filter((s) => s.priority && !data.paused_brokers.includes(s.id));
  const [bid, setBid] = useState(sites[0]?.id || "");
  const [terms, setTerms] = useState<string[]>();
  const subject = { profile_id: data.profile.id, broker_id: bid };
  const scheduled = data.cases.some((c) => c.broker_id === bid && c.monitor && c.monitor !== "off");
  if (!sites.length) return null;
  return (
    <details
      className="operations"
      onToggle={(e) => {
        if (!e.currentTarget.open) setTerms(undefined);
      }}
    >
      <summary>Plan a first check (optional)</summary>
      <div className="stack">
        <p>
          Pick a people-search site. Preview matching terms privately and set a reminder to check it
          yourself. The app does not send these terms to the site. Check its rules first.
        </p>
        <label>
          Site to check
          <Choice
            value={bid}
            onChange={(e) => {
              setBid(e.target.value);
              setTerms(undefined);
            }}
          >
            {sites.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </Choice>
        </label>
        <button
          disabled={busy}
          onClick={async () => {
            const result = await change<{ variants: { terms: string[] }[] }>(
              "discovery/plan",
              { ...subject, options: { aliases: false, historical: false } },
              { refresh: false },
            );
            setTerms(result?.variants.map((v) => v.terms.join(" ")));
          }}
        >
          Preview private search terms
        </button>
        {terms && (
          <div className="inset stack">
            {terms.length ? (
              terms.map((t, i) => <p key={i}>{t}</p>)
            ) : (
              <p>Allow discovery matching with a full name to prepare search terms.</p>
            )}
            <button onClick={() => setTerms(undefined)}>Hide terms</button>
          </div>
        )}
        {scheduled ? (
          <p role="status">Review scheduled. Check the Action Center for reminders.</p>
        ) : (
          <button
            disabled={busy}
            onClick={() => void change("discovery/watch", { ...subject, frequency: "default" })}
          >
            Start monitoring
          </button>
        )}
      </div>
    </details>
  );
}

export function Setup({ pilot, reload }: StepProps) {
  const { data, go, busy, change } = useHousehold();
  const [edit, setEdit] = useState(false);
  const [controls, setControls] = useState(false);
  const { profile } = data;
  const kinds = new Set(pilot.fields.map((f) => f.kind));
  const named = kinds.has("name") || (kinds.has("first_name") && kinds.has("last_name"));
  const ready = named && profile.authorized;
  const active = ready && !data.stopped && !profile.suspended;
  const finished = pilot.local_only && active;
  const verified = pilot.mailbox === "ok";
  return (
    <Panel title={finished ? "Local tools and optional services" : "Guided setup"}>
      <p>
        Your household and authenticator are ready. Each adult controls their own profile. Saved
        steps stay here when you sign out.
      </p>
      <ol className="steps">
        <Step n={1} name="Your profile and privacy choices" done={ready}>
          {!pilot.has_identifiers ? (
            <Details pilot={pilot} reload={reload} />
          ) : (
            <>
              {ready ? (
                <p>
                  {title(profile.frequency)} reviews · {profile.retention_days} days of evidence.
                  You can edit matching permissions at any time.
                </p>
              ) : (
                <Note warning>
                  Add your full name and authorize local processing in Profile controls to continue.
                </Note>
              )}
              <div className="buttons">
                <button onClick={() => setEdit(!edit)}>
                  {edit ? "Close details" : "Edit details"}
                </button>
                <button onClick={() => setControls(true)}>Profile controls</button>
              </div>
              {edit && <OwnerVault />}
              {controls && <Preferences close={() => setControls(false)} />}
            </>
          )}
          {active && (
            <>
              <FirstCheck key={profile.policy_version} pilot={pilot} />
              <details>
                <summary>Browser agent help (optional)</summary>
                <p>
                  Browser agents start off. You can pair one for specific tasks in the Action
                  Center. Review the destination and fields before allowing access. A hosted agent
                  can see the sites you select for research. Identity details stay private.
                </p>
                <button onClick={() => go("Action Center")}>Open browser tasks</button>
              </details>
              {!pilot.approved && !pilot.mailbox && !finished && (
                <div className="buttons">
                  <button
                    disabled={busy}
                    onClick={async () => {
                      if (
                        await change("autopilot/setup", {
                          profile_id: profile.id,
                          action: "finish",
                        })
                      )
                        go("Overview");
                    }}
                  >
                    Finish without email
                  </button>
                </div>
              )}
            </>
          )}
        </Step>
        {pilot.available && (
          <>
            <Step n={2} name="Dedicated mailbox (optional)" done={verified}>
              {verified ? (
                <p role="status">
                  {pilot.address} is connected. Outgoing sign-in and read-only inbox checks passed.
                  Delivery still depends on your provider.
                </p>
              ) : active ? (
                <Connect pilot={pilot} reload={reload} />
              ) : (
                <p>Requires an active profile. Email is optional for private checks.</p>
              )}
            </Step>
            <Step n={3} name="Review email coverage and authorize" done={false}>
              {active && verified ? (
                <Approval key={pilot.policy_version} pilot={pilot} reload={reload} />
              ) : (
                <p>
                  Try a small supervised pilot or review recurring coverage. No email approval is
                  required for local tools.
                </p>
              )}
            </Step>
          </>
        )}
      </ol>
    </Panel>
  );
}
