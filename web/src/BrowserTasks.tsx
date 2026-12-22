import { WebVisits } from "./WebVisits";
import { useCallback, useEffect, useRef, useState } from "react";
import { problem, profileBlocked, request, timestamp, title, useHousehold } from "./api";
import { Check, Choice, Note, Panel, Pill } from "./ui";

type Route = {
  inspection?: boolean;
  verify?: string;
  status_url?: string;
  status_limit?: number;
  status_interval?: number;
  controller?: string;
  submit?: string;
  sender?: string;
  confirm?: string;
  hours?: number;
  checks?: number[];
  requires_link?: boolean;
  broker_id: string;
  purpose: string;
  destination: string;
  scope: string[];
};
type Plan = {
  profile_id: string;
  targets: { broker_id: string; purpose: string }[];
  method: string;
  mode: string;
  audience: string;
  capabilities: string[];
  minutes: number;
  attempts: number;
};
type Preview = {
  sessions: number[];
  token: string;
  targets: (Route & { disclosure: Record<string, string> })[];
};
type Task = {
  id: string;
  broker_id: string;
  state: string;
  result?: string;
  purpose: string;
  grant_id: string;
  lease_until: number;
  attempts: number;
  limit: number;
  fields?: string[];
  verify?: string;
  polls?: number;
  destination?: string;
  released?: string[];
};
type Session = {
  sessions: { sites: number; claims: number; budget: number; expires: number }[];
  id: string;
  mode: string;
  method: string;
  audience: string;
  paired: boolean;
  current: boolean;
  claims: number;
  expires: number;
};
type Status = {
  builtin: boolean;
  followups: {
    task_id: string;
    broker_id: string;
    active: boolean;
    confirmation: string;
    deadline: number;
    due: number[];
    events: [string, number][];
  }[];
  agents: boolean;
  forms: boolean;
  accepted: number;
  graduate: number;
  unchecked: { id: string; broker_id: string; at: number }[];
  destinations: Route[];
  session?: Session;
  tasks: Task[];
};
type Option = {
  inspection?: boolean;
  follow_link?: boolean;
  monitor?: boolean;
  broker_id: string;
  purpose: string;
  ready: boolean;
  reason?: string;
};
type Claim = {
  task_id: string;
  grant_id: string;
  proof: string;
  destination: string;
  purpose: string;
  broker_id: string;
  expires: number;
  admitted?: boolean;
  kit?: object;
};

const labels: Record<string, string> = {
  research: "Check public instructions",
  discovery: "Look for my listings",
  removal: "Send removal requests",
  confirmation: "Confirm a simulated request",
};
const skills = [
  "navigate",
  "report",
  "form",
  "evidence",
  "takeover",
  "submit",
  "verification",
  "confined",
];
const next: Record<string, string> = {
  owner_submission_required:
    "The form matches the archived review. Open the site yourself to enter the listing URL and email, then check your inbox. No details were sent.",
  human_required:
    "The site wants a person, often for a CAPTCHA. Open the page and finish it yourself.",
  check_unconfirmed:
    "The site did not confirm this check. Nothing was sent. Review the site before starting over.",
  blocked: "The site refused the visit. Try again later or open the page yourself.",
  form_changed: "The page no longer matches our notes. Check it before sharing anything.",
  missing_information:
    "The form asks for something you did not approve. Decide whether to give it.",
  retry_later: "The site did not respond. Nothing was sent.",
  interrupted: "The agent stopped partway. No request was approved.",
  expired: "The session ended first. No request was approved.",
  scope_changed: "Your details, listing or the site’s route changed. Set this up again.",
  stopped: "You stopped this task.",
  unsupported: "The connected agent cannot do this kind of task.",
};

function Verification() {
  return (
    <>
      <label>
        Current password
        <input
          type="password"
          name="password"
          autoComplete="current-password"
          maxLength={256}
          required
        />
      </label>
      <label>
        Fresh authenticator code
        <input
          name="otp"
          autoComplete="one-time-code"
          inputMode="numeric"
          pattern="[0-9]{6}"
          maxLength={6}
          required
        />
      </label>
    </>
  );
}

function Setup({ status, started }: { status: Status; started: (code?: string) => void }) {
  const { data, change, brokerName, busy } = useHousehold();
  const [worker, setWorker] = useState(status.builtin ? "builtin" : "helper");
  const [hosted, setHosted] = useState(false);
  const [purpose, setPurpose] = useState("");
  const [loaded, setLoaded] = useState<{ method: string; options: Option[] }>();
  const [issue, setIssue] = useState("");
  const [review, setReview] = useState<{ plan: Plan; preview: Preview }>();
  const method = worker === "agent" ? (hosted ? "hosted" : "local") : worker;
  const agent = worker === "agent";
  const coordinated = worker === "coordinated";
  const builtin = worker === "builtin" || coordinated;
  const id = data.profile.id;
  const version = data.profile.policy_version;
  useEffect(() => {
    let current = true;
    request<{ options: Option[] }>(
      `browser/options?profile_id=${encodeURIComponent(id)}&method=${method}`,
    )
      .then((reply) => current && setLoaded({ method, options: reply.options }))
      .catch((e) => current && setIssue(problem(e)));
    return () => {
      current = false;
    };
  }, [id, method, version, data.cases]);
  const options = loaded?.method === method ? loaded.options : undefined;
  const all = options || [];
  const purposes = ["removal", "discovery", "confirmation", "research"].filter((p) =>
    all.some((o) => o.purpose === p),
  );
  // Start on the most useful thing that can run now.
  const chosen = purposes.includes(purpose)
    ? purpose
    : purposes.find((p) => all.some((o) => o.purpose === p && o.ready)) || purposes[0];
  const routes = all.filter((o) => o.purpose === chosen);
  const ready = routes.filter((o) => o.ready);
  const waiting = routes.filter((o) => !o.ready);
  const earned = data.demo || status.accepted >= status.graduate;
  const largePlan = !coordinated && builtin && earned && chosen === "removal";
  const blocked = busy || profileBlocked(data);
  if (review) {
    const { plan, preview } = review;
    const disclosure = (values: Record<string, string>) =>
      Object.keys(values).length ? (
        Object.entries(values).map(([kind, value]) => (
          <p key={kind} className="browser-url">
            {title(kind)} · {value}
          </p>
        ))
      ) : (
        <p>No identity details shared.</p>
      );
    // One list when every site gets the same details, so the difference that matters stands out.
    const same =
      !builtin &&
      preview.targets.length > 1 &&
      new Set(preview.targets.map((t) => JSON.stringify(Object.entries(t.disclosure).sort())))
        .size === 1;
    return (
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const form = e.currentTarget;
          const f = new FormData(form);
          form.reset();
          const result = await change<{ token?: string }>("browser/start", {
            ...plan,
            token: preview.token,
            acknowledged: f.has("approve"),
            provider_acknowledged: f.has("provider"),
            verification: data.demo
              ? undefined
              : { password: f.get("password"), otp: f.get("otp") },
          });
          if (result) started(result.token && plan.audience + ":" + result.token);
        }}
      >
        <h3>{preview.sessions.length > 1 ? "Review this removal plan" : "Review this session"}</h3>
        {preview.sessions.length > 1 && (
          <div className="inset stack">
            <strong>One approval for {plan.targets.length} sites</strong>
            <p>
              The built-in browser works through these groups separately. Both expire together after
              at most {plan.minutes} minutes. Revoking the plan stops both groups.
            </p>
            {preview.sessions.map((size, i) => (
              <p key={i}>
                Session {i + 1} · {size} sites · up to {size * plan.attempts} attempts, at most{" "}
                {plan.attempts} per site
              </p>
            ))}
            <small>If a request may have been sent, it stops for review.</small>
          </div>
        )}
        <p>
          {plan.audience} · {plan.minutes} minutes ·{" "}
          {preview.targets.every((t) => t.inspection)
            ? "Checks the public form only"
            : plan.targets[0].purpose !== "removal"
              ? "No requests sent"
              : plan.mode === "bounded"
                ? "Sends this whole list without asking again"
                : "Asks you before each request"}
        </p>
        {same ? (
          <div className="inset">
            <strong>{labels[plan.targets[0].purpose]}</strong>
            {disclosure(preview.targets[0].disclosure)}
            <ul>
              {preview.targets.map((t) => (
                <li key={t.broker_id} className="browser-url">
                  {t.scope.map(brokerName).join(", ")} · {t.destination}
                </li>
              ))}
            </ul>
          </div>
        ) : (
          preview.targets.map((t, i) => (
            <div className="inset" key={t.broker_id}>
              {preview.sessions.length > 1 && (
                <small>
                  Session {i < preview.sessions[0] ? 1 : 2} · Site {i + 1} of{" "}
                  {preview.targets.length}
                </small>
              )}
              <strong>
                {t.scope.map(brokerName).join(", ")} · {labels[t.purpose]}
              </strong>
              <p className="browser-url">{t.destination}</p>
              {disclosure(t.disclosure)}
              {t.inspection && (
                <p>
                  The worker checks the public form. The site sees the network address. You enter
                  the listing and email on the site and submit it yourself.
                </p>
              )}
              {t.submit && (
                <>
                  <p className="browser-url">
                    Controller {t.controller} · POST {t.submit}
                  </p>
                  {t.verify && (
                    <p className="browser-url">
                      If needed, you’ll complete a private check at {t.verify}. Once opened, the
                      worker can read its status at {t.status_url} up to {t.status_limit} times,
                      {t.status_interval} seconds apart. The site receives its check reference. A
                      matching success lets the browser resume automatically while this plan is
                      active.
                    </p>
                  )}
                  {t.confirm ? (
                    <p className="browser-url">
                      Use one removal link from {t.sender} at {t.confirm} within {t.hours} hours of
                      submission. Read only matching mail in the connected inbox.
                    </p>
                  ) : (
                    t.requires_link && <p>You’ll need to confirm by email.</p>
                  )}
                  {!!t.checks?.length && (
                    <p>
                      Revisit this listing on days {t.checks.join(", ")} after submission. Checks
                      never send another request.
                    </p>
                  )}
                  <p>
                    Approved follow-ups can run after this session ends. You can stop them here. A
                    challenge requires your help.
                  </p>
                </>
              )}
            </div>
          ))
        )}
        <Note warning>
          {plan.targets[0].purpose === "discovery" &&
            "Searching tells each site the details above. "}
          A site keeps what it receives. Stopping cannot recall a request already sent. Never give
          an agent a password, code or document.
        </Note>
        {plan.method === "hosted" && (
          <Check required name="provider">
            The company running {plan.audience} can read and keep which sites I chose and the text
            of their public pages. The private browser keeps my details from it.
          </Check>
        )}
        {!data.demo && <Verification />}
        <Check required name="approve">
          I approve only these sites and details. I checked the site rules and that I qualify.
        </Check>
        <div className="buttons">
          <button className="primary" disabled={blocked}>
            {preview.sessions.length > 1 ? "Start removal plan" : "Start session"}
          </button>
          <button type="button" onClick={() => setReview(undefined)}>
            Change choices
          </button>
        </div>
      </form>
    );
  }
  return (
    <details className="operations">
      <summary>{status.builtin ? "Handle my removals" : "Set up browser tasks"}</summary>
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          const review = chosen === "research" && worker !== "helper";
          const plan: Plan = {
            method,
            mode: review ? "review" : String(f.get("mode") || "supervised"),
            profile_id: id,
            audience:
              agent || coordinated
                ? String(f.get("audience"))
                : builtin
                  ? "built-in-worker"
                  : "personal-browser",
            targets: f.getAll("site").map((broker_id) => ({
              broker_id: String(broker_id),
              purpose: chosen,
              ...(builtin
                ? {
                    follow_link: f.has("link-" + broker_id),
                    monitor: f.has("monitor-" + broker_id),
                  }
                : {}),
            })),
            capabilities: skills,
            minutes: Number(f.get("minutes")),
            attempts: 2,
          };
          const limit = largePlan && plan.mode === "bounded" ? 32 : 16;
          if (!plan.targets.length || plan.targets.length > limit) {
            setIssue(`Choose between one and ${limit} sites.`);
            return;
          }
          setIssue("");
          const preview = await change<Preview>("browser/preview", plan, { refresh: false });
          if (preview) setReview({ plan, preview });
        }}
      >
        <label>
          Who does the work
          <Choice value={worker} onChange={(e) => setWorker(e.target.value)}>
            {status.builtin && <option value="builtin">Built-in browser · no AI needed</option>}
            {status.builtin && status.agents && status.forms && (
              <option value="coordinated">Built-in browser with a status-only agent</option>
            )}
            <option value="helper">Me, with an optional form helper</option>
            {status.agents && <option value="agent">My AI agent, in a private browser</option>}
            {status.agents && <option value="handoff">Copy instructions for an assistant</option>}
          </Choice>
        </label>
        {!status.agents && (
          <p className="muted">
            Agent access is off. The person who runs this server can turn it on. You can still work
            through sites yourself.
          </p>
        )}
        {coordinated && (
          <>
            <Note>
              The agent can advance the approved list and see a status. It cannot read the page or
              your details.
            </Note>
            <label>
              Name for this agent
              <input
                name="audience"
                required
                maxLength={48}
                defaultValue="my-agent"
                pattern="[A-Za-z0-9][A-Za-z0-9._\-]*"
              />
            </label>
          </>
        )}
        {agent && (
          <>
            <Note>
              The agent sees public pages and field names. The private browser types your details
              and never shows them to it.
            </Note>
            <Check checked={hosted} onChange={(e) => setHosted(e.target.checked)}>
              Its model runs at a company, such as OpenAI, Anthropic or Google
            </Check>
            <label>
              Name for this agent
              <input
                name="audience"
                required
                maxLength={48}
                defaultValue="my-agent"
                pattern="[A-Za-z0-9][A-Za-z0-9._\-]*"
                title="Use letters, numbers, dots or dashes"
              />
            </label>
            {!status.forms && (
              <p className="muted">
                Form work is off on this server, so an agent can only check public instructions.
              </p>
            )}
          </>
        )}
        {purposes.length > 1 && (
          <label>
            What to do
            <Choice value={chosen} onChange={(e) => setPurpose(e.target.value)}>
              {purposes.map((k) => (
                <option key={k} value={k}>
                  {labels[k]}
                </option>
              ))}
            </Choice>
          </label>
        )}
        {(agent || builtin) && chosen === "removal" && !ready.every((r) => r.inspection) && (
          <>
            <label>
              Approval
              <Choice
                name="mode"
                key={String(earned) + method}
                defaultValue={builtin && earned ? "bounded" : "supervised"}
              >
                <option value="supervised">Ask me before each request</option>
                <option value="bounded" disabled={!earned}>
                  Send the whole reviewed list
                </option>
              </Choice>
            </label>
            {!earned && (
              <p className="muted">
                You can approve a whole list once you confirm that {status.graduate} browser
                requests arrived. So far: {status.accepted}.
              </p>
            )}
          </>
        )}
        <fieldset
          key={method + chosen + ready.length + String(largePlan)}
          className="browser-sites"
        >
          <legend>Ready now</legend>
          {largePlan && ready.length > 16 && (
            <p>
              Review up to 32 sites at once with whole-list approval. Individual review is limited
              to 16 sites.
            </p>
          )}
          {ready.map((r, i) => (
            <Check
              name="site"
              key={r.broker_id}
              value={r.broker_id}
              defaultChecked={chosen !== "research" && i < (largePlan ? 32 : 16)}
            >
              {brokerName(r.broker_id)}
              {r.inspection && " · Check form only, submit yourself"}
            </Check>
          ))}
          {options && !ready.length && <p>Nothing is ready for this yet.</p>}
        </fieldset>
        {builtin && ready.some((r) => r.follow_link || r.monitor) && (
          <fieldset key={method}>
            <legend>Optional follow-ups for selected sites</legend>
            {ready.map((r) => (
              <div key={r.broker_id}>
                {r.follow_link && (
                  <Check name={"link-" + r.broker_id}>
                    Confirm one removal link from {brokerName(r.broker_id)}
                  </Check>
                )}
                {r.monitor && (
                  <Check name={"monitor-" + r.broker_id}>
                    Check my listing later on {brokerName(r.broker_id)}
                  </Check>
                )}
              </div>
            ))}
          </fieldset>
        )}
        {!!waiting.length && (
          <details className="operations" open={!ready.length || undefined}>
            <summary>{waiting.length} not ready</summary>
            <ul>
              {waiting.map((r) => (
                <li key={r.broker_id}>
                  <strong>{brokerName(r.broker_id)}</strong> {r.reason}
                </li>
              ))}
            </ul>
          </details>
        )}
        <label>
          End after
          <Choice name="minutes" defaultValue="30">
            <option value="10">10 minutes</option>
            <option value="30">30 minutes</option>
          </Choice>
        </label>
        {issue && <p role="alert">{issue}</p>}
        <button className="primary" disabled={blocked || !ready.length}>
          Review session
        </button>
      </form>
    </details>
  );
}

function Current({
  session,
  claim,
  clear,
  update,
}: {
  session: Session;
  claim: Claim;
  clear: () => void;
  update: (c: Claim) => void;
}) {
  const { data, change, brokerName, busy } = useHousehold();
  const [copy, setCopy] = useState("");
  const binding = {
    profile_id: data.profile.id,
    grant_id: claim.grant_id,
    task_id: claim.task_id,
    proof: claim.proof,
    destination: claim.destination,
  };
  const admitted = claim.admitted;
  async function copyText(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopy("Copied. Clear your clipboard after pasting.");
    } catch {
      setCopy("The browser blocked clipboard access.");
    }
  }
  return (
    <div className="inset stack">
      <h3>
        {brokerName(claim.broker_id)} · {labels[claim.purpose]}
      </h3>
      <p className="browser-url">{claim.destination}</p>
      {data.demo ? (
        <Note>Simulation only. No site will open.</Note>
      ) : (
        (claim.purpose !== "removal" || admitted) && (
          <a className="button" target="_blank" rel="noreferrer" href={claim.destination}>
            Open approved page
          </a>
        )
      )}
      {session.method === "handoff" && (
        <button
          onClick={() =>
            copyText(
              "Review public instructions only at " +
                claim.destination +
                ". Do not redirect, search for a person, enter information or submit anything. Stop for a challenge. Return reviewed, form changed or human required. Permission ends " +
                new Date(claim.expires * 1000).toISOString() +
                ".",
            )
          }
        >
          Copy instructions
        </button>
      )}
      {claim.purpose === "removal" && !admitted && (
        <button
          disabled={busy}
          onClick={async () => {
            const response = await change<Claim>("browser/step", { ...binding, action: "admit" });
            if (response) update({ ...claim, ...response });
          }}
        >
          {data.demo ? "Simulate submission" : "Release approved email for this form"}
        </button>
      )}
      {admitted && claim.kit && !data.demo && (
        <>
          <Note warning>
            Paste into the extension only on the exact page. Review all fields and submit yourself.
            If unsure, report delivery uncertain.
          </Note>
          <button onClick={() => copyText(JSON.stringify(claim.kit))}>
            Copy for browser helper
          </button>
        </>
      )}
      {copy && <p role="status">{copy}</p>}
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const outcome = new FormData(e.currentTarget).get("outcome");
          if (
            await change(
              "browser/step",
              { ...binding, action: "result", outcome },
              { success: "Outcome recorded." },
            )
          )
            clear();
        }}
      >
        <label>
          Task outcome
          <Choice name="outcome" required defaultValue="" key={String(admitted)}>
            <option value="">Choose an outcome</option>
            {admitted ? (
              <>
                <option value="submitted">Submitted</option>
                <option value="confirmation_pending">Waiting for confirmation</option>
                <option value="delivery_uncertain">Delivery uncertain</option>
              </>
            ) : (
              <>
                {claim.purpose === "research" && <option value="reviewed">Reviewed</option>}
                <option value="human_required">Needs a person</option>
                <option value="missing_information">Missing information</option>
                <option value="form_changed">Form changed</option>
                <option value="blocked">Blocked</option>
              </>
            )}
          </Choice>
        </label>
        <button className="primary" disabled={busy}>
          Save outcome
        </button>
      </form>
    </div>
  );
}

export function BrowserTasks() {
  const { data, brokerName, change, busy } = useHousehold();
  const id = data.profile.id;
  const [status, setStatus] = useState<Status>();
  const [error, setError] = useState("");
  const [token, setToken] = useState("");
  const [claim, setClaim] = useState<Claim>();
  const [checkError, setCheckError] = useState("");
  const counter = useRef(0);
  const load = useCallback(async () => {
    const current = ++counter.current;
    try {
      const next = await request<Status>("browser?profile_id=" + encodeURIComponent(id));
      if (current !== counter.current) return;
      setStatus(next);
      setError("");
      if (!next.session?.current || next.session.paired) setToken("");
      setClaim((previous) =>
        previous &&
        next.session?.current &&
        previous.expires > Date.now() / 1000 &&
        next.tasks.some(
          (t) => t.id === previous.task_id && ["leased", "admitted"].includes(t.state),
        )
          ? previous
          : undefined,
      );
    } catch (e) {
      if (current === counter.current) {
        setStatus(undefined);
        setError(problem(e));
        setClaim(undefined);
        setToken("");
      }
    }
  }, [id]);
  useEffect(() => {
    void load();
    return () => {
      counter.current++;
    };
  }, [load, data.tasks]);
  const session = status?.session;
  useEffect(() => {
    if (!session) return;
    const timer = setInterval(() => void load(), 5000);
    return () => clearInterval(timer);
  }, [session, load]);
  const subject = { profile_id: id };
  const blocked = busy || profileBlocked(data);
  if (!status) return error ? <Note warning>{error}</Note> : null;
  function decision(t: { id: string }, choice: string, label: string) {
    return (
      <button
        disabled={busy}
        onClick={async () => {
          if (await change("browser/decision", { ...subject, task_id: t.id, decision: choice }))
            void load();
        }}
      >
        {label}
      </button>
    );
  }
  async function openCheck(t: Task) {
    if (!t.verify || !session?.current || t.grant_id !== session.id) return;
    setCheckError("");
    const popup = window.open("about:blank", "_blank");
    if (!popup) {
      setCheckError("Allow a new tab for this check, then try again.");
      return;
    }
    popup.opener = null;
    const reply = await change<{ url: string }>(
      "browser/decision",
      {
        ...subject,
        task_id: t.id,
        decision: "open_check",
      },
      { refresh: false },
    );
    const prefix = t.verify + "/";
    if (
      reply?.url.startsWith(prefix) &&
      /^https:\/\//.test(prefix) &&
      /^[A-Za-z0-9_-]{16,64}$/.test(reply.url.slice(prefix.length)) &&
      !popup.closed
    ) {
      popup.location.replace(reply.url);
    } else {
      popup.close();
      setCheckError("The private check could not open. Check your plan before continuing.");
    }
    void load();
  }
  const native = session?.method === "builtin";
  const manual = session && ["helper", "handoff"].includes(session.method);
  const queued = status.tasks.some((t) => t.state === "queued" && t.grant_id === session?.id);
  const active = status.tasks.some(
    (t) =>
      ["leased", "admitted", "waiting", "handoff", "checking", "observing"].includes(t.state) &&
      t.grant_id === session?.id,
  );
  const working = session?.current && (queued || active);
  const needs = (t: Task) => ["handoff", "waiting", "attention", "uncertain"].includes(t.state);
  const attention = status.tasks.filter(needs);
  const remaining = status.tasks.filter((t) => !needs(t));
  const arrivals = status.unchecked.map((t) => (
    <div key={t.id} className="inset stack">
      <strong>{brokerName(t.broker_id)} · Did the request arrive?</strong>
      <p>
        The browser reported a request on {timestamp(t.at)}. Check your email for a confirmation
        link or receipt, or look on the site.
      </p>
      <div className="buttons">
        {decision(t, "arrived", "Yes, it arrived")}
        {decision(t, "not_received", "No, nothing came")}
      </div>
    </div>
  ));
  return (
    <Panel
      title="Browser tasks"
      action={
        <Pill status={session?.current && working ? "active" : "gray"}>
          {!session?.current ? "Off" : working ? "Session open" : "Finished"}
        </Pill>
      }
    >
      <div className="stack">
        {!data.demo && data.profile.owner && <WebVisits key={id} />}
        {session && (
          <>
            <p>
              {session.audience} · {title(session.mode)} · {session.claims} claimed ·{" "}
              {!native &&
                !manual &&
                session.current &&
                (session.paired ? "Paired · " : "Waiting for client · ")}
              {session.current
                ? "Expires " + timestamp(session.expires)
                : "Expired or unavailable in this window"}
            </p>
            {session.sessions.map((group, i) => (
              <small key={i}>
                Session {i + 1} · {group.sites} sites · {group.claims} of {group.budget} attempts
                used
              </small>
            ))}
            {token && session.current && (
              <div className="inset stack">
                <strong>Connect your agent</strong>
                <ol>
                  <li>
                    On the computer that runs Family Privacy, run{" "}
                    <code>bash tools/agent.sh connect</code>
                  </li>
                  <li>Paste this one-time code there. Keep it out of chats.</li>
                  {session.method === "coordinated" && (
                    <li>
                      Use <code>bash tools/agent.sh coordinated</code> as the local MCP command.
                    </li>
                  )}
                  <li>Ask your agent to “work through my Family Privacy tasks”.</li>
                </ol>
                <pre className="source">{token}</pre>
                <button onClick={() => setToken("")}>Hide code</button>
              </div>
            )}
            {!native &&
              !manual &&
              session.method !== "coordinated" &&
              session.current &&
              session.paired && (
                <p>
                  If the agent restarts, it picks up again by itself until the session ends. Keep
                  this window signed in.
                </p>
              )}
            {session.current && !native && !manual && (queued || active) && (
              <details className="operations">
                <summary>Replace a lost connection</summary>
                <form
                  className="stack"
                  onSubmit={async (e) => {
                    e.preventDefault();
                    const f = new FormData(e.currentTarget);
                    e.currentTarget.reset();
                    const renewed = await change<{ token: string }>("browser/reconnect", {
                      ...subject,
                      grant_id: session.id,
                      verification: data.demo
                        ? undefined
                        : { password: f.get("password"), otp: f.get("otp") },
                    });
                    if (renewed) {
                      setToken(session.audience + ":" + renewed.token);
                      void load();
                    }
                  }}
                >
                  <p>
                    The old connection stops now. Your time and attempt limits stay the same. Check
                    any task that may have shared details or sent a request.
                  </p>
                  {!data.demo && <Verification />}
                  <button disabled={blocked}>Replace connection</button>
                </form>
              </details>
            )}
            {session.current && manual && !blocked && claim && (
              <Current
                key={claim.task_id}
                claim={claim}
                session={session}
                update={setClaim}
                clear={() => {
                  setClaim(undefined);
                  void load();
                }}
              />
            )}
            {session.current && manual && !claim && !active && queued && (
              <button
                className="primary"
                disabled={blocked}
                onClick={async () => {
                  const next = await change<Claim>("browser/step", { ...subject, action: "claim" });
                  if (next?.task_id) setClaim(next);
                }}
              >
                Start next task
              </button>
            )}
            <button
              className="negative"
              disabled={busy}
              onClick={async () => {
                if (await change("browser/revoke", subject)) {
                  setToken("");
                  setClaim(undefined);
                  void load();
                }
              }}
            >
              {status.followups.some((row) => row.active)
                ? "Revoke session and all follow-ups"
                : "Revoke session"}
            </button>
          </>
        )}
        {checkError && <p role="alert">{checkError}</p>}
        {!!attention.length && <h3>Needs you · {attention.length}</h3>}
        {[...attention, ...remaining].map((t) => (
          <div key={t.id} className="inset stack">
            <strong>
              {brokerName(t.broker_id)} · {labels[t.purpose]}
            </strong>
            <span>
              {["checking", "observing"].includes(t.state)
                ? "Waiting for verification"
                : title(t.result || t.state)}
            </span>
            {t.state === "handoff" && (
              <>
                <p>
                  Complete only the human check. The site opens in your browser and can use its own
                  cookies and history. Never submit the removal there.
                </p>
                <p className="browser-url">{t.verify}</p>
                <p>
                  On success, the worker will recheck the form and send only the approved{" "}
                  {t.fields?.map(title).join(", ")}. No restart is needed.
                </p>
                {session?.current && t.grant_id === session.id && (
                  <button className="primary" disabled={blocked} onClick={() => void openCheck(t)}>
                    Open private check
                  </button>
                )}
              </>
            )}
            {["checking", "observing"].includes(t.state) && (
              <p role="status">
                Finish the check in the other tab. The worker will continue automatically if the
                site confirms it before expiry. Status checks started · {t.polls}
              </p>
            )}
            {t.state === "uncertain" && (
              <Note warning>
                Check provider history before another attempt. Automatic retry is blocked.
              </Note>
            )}
            {t.state === "attention" && (
              <p>{next[t.result || ""] || "Check the page yourself before trying again."}</p>
            )}
            {t.state === "waiting" && (
              <p>
                The form on {t.destination} is filled and nothing has been sent. Allow it within
                five minutes.
              </p>
            )}
            {!!t.released?.length && (
              <p>
                {t.state === "waiting" ? "Will share" : "Typed into the page"}:{" "}
                {t.released.map(title).join(", ")}
              </p>
            )}
            {!!t.lease_until && <small>Task expires {timestamp(t.lease_until)}</small>}
            <div className="buttons">
              {t.state === "waiting" && decision(t, "allow", "Allow once")}
              {t.state === "attention" && t.destination && !data.demo && (
                <a className="button" target="_blank" rel="noreferrer" href={t.destination}>
                  Open the page
                </a>
              )}
              {t.state === "attention" &&
                ["human_required", "blocked", "retry_later"].includes(t.result || "") &&
                session?.current &&
                t.attempts < t.limit &&
                t.grant_id === session.id &&
                decision(
                  t,
                  "resume",
                  native ? "Resume after the check" : "Let the agent try again",
                )}
              {(t.state === "uncertain" || (t.state === "attention" && !data.demo)) &&
                t.purpose === "removal" &&
                decision(
                  t,
                  "submitted",
                  t.state === "uncertain" ? "I confirmed submission" : "I sent it myself",
                )}
              {t.state === "uncertain"
                ? decision(t, "reconciled", "I checked and reconciled this")
                : decision(t, "cancel", "Cancel task")}
            </div>
          </div>
        ))}
        {!working && (
          <>
            <p>
              {status.builtin
                ? "Choose the built-in browser, an agent or manual steps. Review every destination and detail first."
                : "Work through site forms yourself, or let your own AI agent do the repetitive part. You approve every site and detail first."}
            </p>
            <Setup
              status={status}
              started={(value) => {
                setToken(value || "");
                void load();
              }}
            />
          </>
        )}
        {status.followups.map((row) => (
          <div key={row.task_id} className="inset stack">
            <strong>{brokerName(row.broker_id)} · Removal history</strong>
            <ol>
              {row.events.map(([event, at], index) => (
                <li key={index}>
                  {timestamp(at)} ·{" "}
                  {event === "absent_once"
                    ? "Checked absent once"
                    : event === "sustained_absence"
                      ? "Checked absent on separate dates"
                      : title(event)}
                </li>
              ))}
            </ol>
            <p>
              Email confirmation · {title(row.confirmation)}
              {row.deadline > 0 &&
                ["pending", "ready"].includes(row.confirmation) &&
                " · due " + timestamp(row.deadline)}
            </p>
            {!!row.due.length && <p>Next listing check {timestamp(row.due[0])}</p>}
            <small>
              Checks cover this exact listing only. A receipt or a confirmation cannot prove
              deletion.
            </small>
            {row.active && (
              <button
                disabled={busy}
                onClick={async () => {
                  if (
                    await change("browser/decision", {
                      ...subject,
                      task_id: row.task_id,
                      decision: "stop_followup",
                    })
                  )
                    void load();
                }}
              >
                Stop follow-ups for this listing
              </button>
            )}
          </div>
        ))}
        {native && status.accepted >= status.graduate && arrivals.length > 0 ? (
          <details className="operations">
            <summary>Optional arrival reports ({arrivals.length})</summary>
            {arrivals}
          </details>
        ) : (
          arrivals
        )}
      </div>
    </Panel>
  );
}
