import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ExternalLink,
  MailCheck,
  MailQuestion,
  Pause,
  Play,
  Rocket,
  Send,
  Settings2,
  Hourglass,
} from "lucide-react";
import { problem, request, timestamp, useHousehold } from "./api";
import type { AutopilotState, GuidedSite, Mandate, Outreach } from "./contracts";
import {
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
import { Drop } from "./Drop";
import { Approval, Setup, mailboxErrors } from "./Onboarding";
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
export function Progress({ value, total, label }: { value: number; total: number; label: string }) {
  return <progress className="progress" max={total || 1} value={value} aria-label={label} />;
}

/** Overview entry point. Hidden for read-only viewers. */
export function AutopilotCard() {
  const { data, go } = useHousehold();
  const pilot = data.autopilot;
  if (!pilot || !data.profile.owner) return null;
  const { counts } = pilot;
  if (!pilot.approved && !pilot.simulated) {
    const started = data.profile.authorized || !!pilot.mailbox;
    return (
      <section className="pilot-card" aria-label="Privacy setup">
        <span className="pilot-icon">
          <Rocket aria-hidden="true" />
        </span>
        <div>
          <h2>{pilot.local_only ? "Local tools" : "Set up your privacy profile"}</h2>
          <p>
            {pilot.local_only
              ? "Automatic email is off. You can add a first check or review optional services at any time."
              : started
                ? "Your saved choices are here. Nothing is sent to brokers until you approve it."
                : "Choose your details, schedule private checks and decide whether to try email requests."}
          </p>
        </div>
        <button className={pilot.local_only ? "" : "primary"} onClick={() => go("Autopilot")}>
          {pilot.local_only ? "Review options" : started ? "Resume setup" : "Start setup"}
          <ArrowRight aria-hidden="true" size={17} />
        </button>
      </section>
    );
  }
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
          {pilot.pilot ? "Supervised pilot" : "Autopilot"}{" "}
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

const requirements: Record<string, string> = {
  listing_url: "Listing URL",
  email_confirm: "Email confirmation",
  email: "Email",
  phone_call: "Phone call",
  phone: "Phone number",
  address: "Address",
  record: "Select listing",
};

export function Guided({
  sites,
  reload,
  mandate,
}: {
  sites: GuidedSite[];
  reload: () => void;
  mandate?: Mandate;
}) {
  const { data, change, busy } = useHousehold();
  const [all, setAll] = useState(false);
  const [find, setFind] = useState("");
  const now = Date.now() / 1000;
  const finished = (s: GuidedSite) => !!s.done_at && (s.due_at || 0) > now;
  const pool = sites.filter(
    (s) =>
      (all || s.priority) &&
      (s.name + " " + s.covers_names.join(" ")).toLowerCase().includes(find.toLowerCase()),
  );
  const items = [...pool.filter((s) => !finished(s)), ...pool.filter(finished)];
  const priority = sites.filter((s) => s.priority);
  const left = priority.filter((s) => !finished(s));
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
        {mandate
          ? "Mark a step only after the profile owner confirms it. Items return in six months."
          : "Open a site, opt out and tick it off. It returns in six months. The steps below are guides and can change."}
      </p>
      <Progress
        value={priority.length - left.length}
        total={priority.length}
        label="Quick opt-outs finished"
      />
      {!mandate && <QuickCopyBar />}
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
                disabled={busy || (!!mandate && data.paused_brokers.includes(s.id))}
                onChange={async (e) => {
                  await change(
                    mandate ? "mandates/guided" : "autopilot/guided",
                    {
                      profile_id: mandate?.profile_id ?? data.profile.id,
                      mandate_id: mandate?.id,
                      broker_id: s.id,
                      done: e.target.checked,
                    },
                    { refresh: !mandate },
                  );
                  reload();
                }}
              />
            }
            title={s.name}
            detail={
              <>
                {s.covers_names.length > 0 && <>Also: {s.covers_names.join(", ")}. </>}
                {finished(s)
                  ? "Recheck " + timestamp(s.due_at)
                  : !mandate && (
                      <>
                        {s.note}
                        {!!s.requirements.length && (
                          <span className="tags">
                            {s.requirements.map((key) => (
                              <Pill key={key} status="gray">
                                {requirements[key]}
                              </Pill>
                            ))}
                          </span>
                        )}
                        {s.dark_patterns.map((text) => (
                          <span key={text} className="block">
                            <strong>Watch for upsells.</strong> {text}
                          </span>
                        ))}
                      </>
                    )}
              </>
            }
            end={
              !mandate && (
                <a className="button mini" href={s.url} target="_blank" rel="noreferrer">
                  Opt out<span className="sr"> of {s.name}</span> <ExternalLink size={15} />
                </a>
              )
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
                  {r.reply?.ticket && <p>Broker ticket · {r.reply.ticket}</p>}
                  {r.reply?.summary && (
                    <span className="block">
                      {r.reply.summary}
                      {r.reply.ai_used ? " · AI summary" : ""}
                    </span>
                  )}
                  {r.state === "needs_you" && r.reply?.action_type === "partial" && (
                    <span className="block">Check which listings still need removal.</span>
                  )}
                  {r.state === "needs_you" && r.reply?.action_type === "scope_review" && (
                    <span className="block">
                      This mailbox covers several products. Check each result separately.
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
  }, [pid, data.profile.policy_version]);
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
  const running =
    pilot.enabled &&
    !pilot.review &&
    !data.stopped &&
    data.profile.authorized &&
    !data.profile.suspended;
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
            ? "Set up your profile and choose which work to automate."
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
          Email is off on this installation. You can use private checks and reminders without it.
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
      {(pilot.california || pilot.drop) && <Drop pilot={pilot} reload={reload} />}
      {setup && !pilot.simulated && <Setup pilot={pilot} reload={reload} />}
      {!setup && pilot.pilot && (
        <Panel title="Supervised pilot">
          <p>
            One request per selected contact. No automatic reminders, repeats or new destinations.
            Check delivery and replies in Requests before expanding. Choose Change to review a new
            plan.
          </p>
          <button onClick={() => go("Action Center")}>Browser tasks and help</button>
        </Panel>
      )}
      {pilot.counts.total > 0 && <Totals pilot={pilot} />}
      <Guided sites={pilot.guided} reload={reload} />
      <OfficialHubs pilot={pilot} reload={reload} />
      {pilot.counts.total > 0 && <Requests pilot={pilot} reload={reload} />}
      {!pilot.california && !pilot.drop && <Drop pilot={pilot} reload={reload} />}
      {pilot.approved && <AICard pilot={pilot} reload={reload} />}
      {pilot.available && data.profile.authorized && (
        <NotificationsCard pilot={pilot} reload={reload} />
      )}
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
