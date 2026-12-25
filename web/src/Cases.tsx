import { BrowserTasks } from "./BrowserTasks";
import { useState } from "react";
import {
  ArrowRight,
  CirclePlus,
  FileText,
  History,
  Mail,
  ScanSearch,
  ShieldCheck,
  UserRoundSearch,
} from "lucide-react";
import { duration, profileBlocked, timestamp, quantity, title, useHousehold } from "./api";
import type { Case, Task } from "./contracts";
import { actionNames, exposed, queue } from "./work";
import {
  BrokerSelect,
  Check,
  Choice,
  Confirmation,
  Empty,
  Facts,
  Modal,
  Note,
  PageList,
  PageTitle,
  Panel,
  Pill,
  Row,
  SearchBox,
  Tile,
} from "./ui";
import { AgentLeads, Discovery, Captures, ThisIsMe } from "./Discovery";
import { Visibility } from "./Visibility";
import { Requests } from "./Requests";

const labels: Record<string, string> = {
  confirmed: "Confirmed exposed",
  possible: "Potential match",
  absent: "Not observed",
  no_match: "No match observed",
  disputed: "Disputed",
  unknown: "Unknown",
  reappeared: "Reappeared",
  verified: "Verified absent",
  first_check: "One absence check",
  prepared: "Removal prepared",
  review: "Review required",
};
function status(value: string) {
  return <Pill status={value}>{labels[value] || title(value)}</Pill>;
}

export function ObservationForm({ broker = "", close }: { broker?: string; close: () => void }) {
  const { data, change, busy } = useHousehold();
  const [id, setId] = useState(broker);
  const fields = [
    ["url", "Listing URL", "url"],
    ["name", "Listed name"],
    ["email", "Email", "email"],
    ["phone", "Phone", "tel"],
    ["address", "Address"],
    ["city", "City"],
    ["state", "State"],
    ["birth_year", "Birth year", "number"],
    ["year", "Year observed", "number"],
  ];
  return (
    <Modal title="Record a finding" subtitle={data.profile.name} onClose={close}>
      <Note>Record only your own listing. Nothing opens the address or contacts the site.</Note>
      <BrokerSelect excludeSynthetic required value={id} onChange={setId} />
      {id && <ThisIsMe bid={id} done={close} />}
      <details className="operations">
        <summary>Enter different details</summary>
        <form
          className="stack"
          autoComplete="off"
          onSubmit={async (e) => {
            e.preventDefault();
            const values = new FormData(e.currentTarget);
            const observation: Record<string, string | number> = {};
            for (const [key] of fields) {
              const value = String(values.get(key) || "").trim();
              if (value) observation[key] = key === "year" ? Number(value) : value;
            }
            if (
              await change(
                observation.url && observation.name ? "discovery/check" : "observations",
                observation.url && observation.name
                  ? {
                      profile_id: data.profile.id,
                      broker_id: id,
                      policy_version: data.profile.policy_version,
                      reading: {
                        method: "fresh_search",
                        outcome: "listings",
                        complete: true,
                        rows: [observation],
                      },
                    }
                  : { profile_id: data.profile.id, broker_id: id, observation },
                { success: "Finding recorded." },
              )
            )
              close();
          }}
        >
          <div className="fields">
            {fields.map(([key, label, type]) => (
              <label key={key} className={key === "url" ? "full" : ""}>
                {label}
                <input
                  name={key}
                  type={type || "text"}
                  maxLength={key === "url" ? 1024 : 200}
                  placeholder={key === "url" ? "https://…" : undefined}
                  min={type === "number" ? 1900 : undefined}
                  max={type === "number" ? new Date().getFullYear() : undefined}
                />
              </label>
            ))}
          </div>
          <button disabled={busy || !id || profileBlocked(data, id)}>Record finding</button>
        </form>
      </details>
    </Modal>
  );
}

const confirmActions: Record<string, string> = {
  dispute: "Flag this finding as a false positive. Review the matching signals before continuing.",
  dismiss: "Close this task without recording proof of absence.",
  revoke: "Withdraw permission for this workflow. This cannot undo a previous submission.",
  marked_drafted: "Record that you prepared a draft. Nothing will be sent.",
  marked_acknowledged: "Record that delivery was acknowledged. This does not verify removal.",
  marked_no_record:
    "Record the broker’s statement that it found no record. Public visibility remains unknown.",
  marked_submitted:
    "Use only if you already sent the request yourself. Family Privacy will record your statement locally.",
  marked_confirmed:
    "Record that the broker confirmed suppression in writing. This does not establish that the listing disappeared.",
  marked_unanswered:
    "Record that nothing came of the earlier request. You can then send another. The history stays.",
  report: "Flag a missed exposure for human review.",
};
export function CaseDetails({ id, close }: { id: string; close: () => void }) {
  const { data, brokerName, change, busy, clearError } = useHousehold();
  const [recurring, setRecurring] = useState(false);
  const [confirmation, setConfirmation] = useState("");
  const [mail, setMail] = useState(false);
  const [guidance, setGuidance] = useState<{ source: string; message: string }>();
  const [observing, setObserving] = useState(false);
  const c = data.cases.find((item) => item.id === id);
  if (!c) return null;
  const { preview } = c;
  const apply = async (action: string) => {
    const options = action === "approve" ? { token: preview?.token, recurring } : {};
    const result = await change(
      "cases/" + encodeURIComponent(id) + "/" + encodeURIComponent(action),
      { profile_id: data.profile.id, options },
    );
    setConfirmation("");
    setRecurring(false);
    setGuidance(undefined);
    if (result) {
      clearError();
      document.querySelector("dialog[open]")?.scrollTo({ top: 0 });
    }
  };
  const held = data.brokers.some((b) => b.id === c.broker_id && b.health === "changed");
  const blocked = held || profileBlocked(data, c.broker_id);
  const demoCase = data.brokers.some((b) => b.id === c.broker_id && b.tier === "Synthetic");
  const approvals = c.actions.includes("approve");
  return (
    <Modal
      title={brokerName(c.broker_id)}
      subtitle={data.profile.name + " · " + timestamp(c.updated_at)}
      onClose={close}
    >
      {held && (
        <Note warning>Controller changed. Monitoring is on hold. Do not disclose information.</Note>
      )}
      {demoCase && <Note>Synthetic case. All checks and submissions stay in the simulator.</Note>}
      {c.limitation && <Note warning>{c.limitation}</Note>}
      {data.profile.owner && <AgentLeads finding={c} />}
      <Facts
        items={[
          ["Exposure", status(c.exposure)],
          ["Removal", status(c.progress)],
          ["Broker response", status(c.response)],
          ["Verification", status(c.verification)],
          ["Integration", status(c.health)],
          ["Last valid observation", timestamp(c.last_valid_at)],
          ...(c.due_at ? [["Follow-up", timestamp(c.due_at)] as [string, string]] : []),
        ]}
      />
      {data.profile.owner && (
        <div>
          <h3>Match evidence</h3>
          <p>
            Score {c.score} · {title(c.severity)} severity
          </p>
          <div className="tags">
            {c.signals.map((s, i) => (
              <span className="pill gray" key={i}>
                {title(s)}
              </span>
            ))}
          </div>
          {(c.urls?.length ? c.urls : c.url ? [c.url] : []).map((url) => (
            <p className="source" key={url}>
              {url}
            </p>
          ))}
        </div>
      )}
      {preview && data.profile.owner && (
        <div className="inset stack">
          <h3>{approvals ? "Review disclosure" : "Workflow details"}</h3>
          <Facts
            items={[
              ["Action", title(preview.action)],
              ["Destination", preview.destination],
              ["Scope", preview.scope.map(brokerName).join(", ")],
              ["Version", preview.version],
              ["Channel", title(preview.channel)],
              ["Jurisdiction", preview.jurisdiction],
              ["Confirmation", title(preview.confirmation)],
              ["Terms", preview.terms],
              ["Success criteria", title(preview.criteria)],
              ["Approval window", duration(preview.expires_in)],
              ["Cooldown", duration(preview.cooldown)],
              ...Object.entries(preview.fields).map(([key, val]): [string, string] => [
                title(key),
                val,
              ]),
            ]}
          />
          {preview.steps?.length > 0 && <p>{preview.steps.map(title).join(" → ")}</p>}
          {approvals && (
            <Check checked={recurring} onChange={(e) => setRecurring(e.target.checked)}>
              Allow repeat removal if this listing reappears under the same workflow and
              permissions.
              {!data.controls.recurring ? " Recurring execution is currently disabled." : ""}
            </Check>
          )}
        </div>
      )}
      {c.recurring && (
        <Note>
          Recurring removal has been authorized for this workflow.
          {!data.controls.recurring ? " Recurring execution is currently disabled." : ""}
        </Note>
      )}
      {data.profile.owner && c.actions.length > 0 && (
        <>
          {blocked && (
            <Note warning>
              Processing is paused or consent is missing. Check the profile and broker settings.
            </Note>
          )}
          <div className="buttons">
            {c.actions.map((action, index) => (
              <button
                type="button"
                key={action}
                className={index === 0 ? "primary" : ""}
                disabled={
                  busy || (blocked && action !== "revoke") || (action === "approve" && !preview)
                }
                onClick={() =>
                  confirmActions[action] ? setConfirmation(action) : void apply(action)
                }
              >
                {action === "approve" && <ShieldCheck size={17} />}
                {actionNames[action] || title(action)}
              </button>
            ))}
          </div>
        </>
      )}
      {c.verification === "verified" && (
        <Note>
          Separate checks found no public listing. Internal deletion and paid visibility remain
          unverified.
        </Note>
      )}
      {data.profile.owner && (
        <div className="buttons">
          <button
            type="button"
            disabled={busy || blocked}
            onClick={async () =>
              setGuidance(
                await change<{ source: string; message: string }>(
                  "cases/" + id + "/guidance",
                  { profile_id: data.profile.id },
                  { refresh: false },
                ),
              )
            }
          >
            Review guidance
          </button>
          <button type="button" disabled={busy || blocked} onClick={() => setMail(true)}>
            <Mail size={16} />
            Correspondence
          </button>
          {!demoCase && (
            <button type="button" disabled={busy || blocked} onClick={() => setObserving(true)}>
              <CirclePlus size={16} />
              Add observation
            </button>
          )}
        </div>
      )}
      {guidance && (
        <Note>
          <strong>
            {guidance.source === "local_model" ? "Local model suggestion" : "Rule-based guidance"}
          </strong>
          <p>{guidance.message}</p>
        </Note>
      )}
      {!demoCase && !held && data.profile.owner && <Discovery bid={c.broker_id} finding={c} />}
      {held && data.profile.owner && c.monitor !== "off" && (
        <button
          disabled={busy}
          onClick={() =>
            void change("discovery/watch", {
              profile_id: data.profile.id,
              broker_id: c.broker_id,
              frequency: "off",
            })
          }
        >
          Turn off schedule
        </button>
      )}
      {data.profile.owner && <Captures finding={c} />}
      <Visibility finding={c} />
      <div>
        <h3>
          <History size={18} /> Evidence history
        </h3>
        <ol className="timeline">
          {[...c.history].reverse().map((h, i) => (
            <li key={i}>
              <strong>{title(h.event)}</strong>
              <span>{timestamp(h.at)}</span>
              <span>
                {[h.exposure, h.progress, h.verification, h.method, h.surface, h.result]
                  .filter(Boolean)
                  .map(title)
                  .join(" · ")}
              </span>
              {h.urls?.map((url) => (
                <span key={url}>{url}</span>
              ))}
            </li>
          ))}
        </ol>
        {!c.history.length && <p>No retained events.</p>}
      </div>
      {confirmation && (
        <Confirmation
          title={actionNames[confirmation]}
          button="Confirm"
          onConfirm={() => void apply(confirmation)}
          onCancel={() => setConfirmation("")}
        >
          <p>{confirmActions[confirmation]}</p>
        </Confirmation>
      )}
      {mail && <Correspondence finding={c} close={() => setMail(false)} />}
      {observing && <ObservationForm broker={c.broker_id} close={() => setObserving(false)} />}
    </Modal>
  );
}
type Draft = { subject: string; recipient: string; body: string };
function Correspondence({ finding, close }: { finding: Case; close: () => void }) {
  const { data, change, busy, brokerName } = useHousehold();
  const [draft, setDraft] = useState<Draft>();
  const messages = data.messages.filter((m) => m.case_id === finding.id);
  return (
    <Modal title="Correspondence" subtitle={brokerName(finding.broker_id)} onClose={close}>
      <Note>Local review only. No email will be sent. Links and attachments remain closed.</Note>
      <button
        type="button"
        disabled={busy}
        onClick={async () =>
          setDraft(
            await change<Draft>(
              "mail/preview",
              { profile_id: data.profile.id, case_id: finding.id },
              { refresh: false },
            ),
          )
        }
      >
        <FileText size={17} />
        Preview email
      </button>
      {draft && (
        <div className="inset stack">
          <Facts
            items={[
              ["Recipient", draft.recipient],
              ["Subject", draft.subject],
            ]}
          />
          <pre>{draft.body}</pre>
        </div>
      )}
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const form = e.currentTarget;
          const payload = new FormData(form);
          payload.append("case_id", finding.id);
          payload.append("profile_id", data.profile.id);
          if (await change("mail/ingest", payload)) form.reset();
        }}
      >
        <label>
          Import a reply (.eml, up to 512 KiB)
          <input name="file" type="file" accept=".eml,message/rfc822" required />
        </label>
        <button disabled={busy || profileBlocked(data, finding.broker_id)}>
          Review reply locally
        </button>
      </form>
      <h3>Messages</h3>
      {messages.map((m) => (
        <div key={m.id} className="inset stack">
          <strong>{m.subject || "No subject"}</strong>
          <Facts
            items={[
              ["Received", timestamp(m.at)],
              ["Classification", title(m.classification)],
              ["Trust", title(m.trust)],
              ["Expires", timestamp(m.expires_at)],
            ]}
          />
        </div>
      ))}
      {!messages.length && <p>No messages for this case.</p>}
    </Modal>
  );
}

function TaskDetails({ task, close }: { task: Task; close: () => void }) {
  const { data, change, busy, brokerName, go } = useHousehold();
  const target = data.targets?.find((t) => t.task_id === task.id);
  const [details, setDetails] = useState(false);
  return (
    <Modal title={title(task.kind)} subtitle={brokerName(task.broker_id)} onClose={close}>
      {target && <h3>{target.label}</h3>}
      <p>{task.detail}</p>
      <Facts
        items={[
          ["Opened", timestamp(task.created_at)],
          ["Due", timestamp(task.due_at)],
          ["Status", status(task.status)],
        ]}
      />
      <Note>
        Keep verification answers, identity documents and payment details outside Family Privacy.
        Marking this task done records your review only.
      </Note>
      <div className="buttons">
        {target && <button onClick={() => go("Brokers")}>Review custom targets</button>}
        {task.kind === "deadline" && (
          <button onClick={() => go("Removals")}>Check deadlines</button>
        )}
        {task.case_id && data.cases.some((c) => c.id === task.case_id) && (
          <button onClick={() => setDetails(true)}>View case</button>
        )}
        {task.kind === "guardian_review" && (
          <button onClick={() => go("Family")}>Review in Family</button>
        )}
        {task.browser && (
          <button
            onClick={() => {
              close();
              go("Action Center");
            }}
          >
            Open browser tasks
          </button>
        )}
        {data.profile.owner && task.kind === "web_visit" && task.status === "open" && (
          <a href={"#action-center/visit/" + task.id} onClick={close}>
            Open this browser visit
          </a>
        )}
        {data.profile.owner &&
          !task.browser &&
          task.kind !== "web_visit" &&
          task.kind !== "guardian_review" &&
          task.status === "open" && (
            <button
              className="primary"
              disabled={busy}
              onClick={async () => {
                if (
                  await change(
                    "tasks/" + task.id + "/complete",
                    { profile_id: data.profile.id },
                    { success: "Task complete." },
                  )
                )
                  close();
              }}
            >
              Mark done
            </button>
          )}
      </div>
      {task.case_id && details && <CaseDetails id={task.case_id} close={() => setDetails(false)} />}
    </Modal>
  );
}
export function ActionQueue({ compact = false }: { compact?: boolean }) {
  const { data, brokerName, go } = useHousehold();
  const [id, setId] = useState("");
  const [task, setTask] = useState<Task>();
  const pending = queue(data);
  const items = compact ? pending.slice(0, 3) : pending;
  return (
    <Panel
      title={compact ? "Action center" : "Needs attention"}
      action={
        compact ? (
          <button type="button" className="link" onClick={() => go("Action Center")}>
            View all <ArrowRight size={17} />
          </button>
        ) : (
          <Pill status="pending">{items.length} open</Pill>
        )
      }
    >
      {items.length > 0 ? (
        <div className="rows actions">
          {items.map((item) => (
            <Row
              key={item.id}
              icon={<Tile icon={item.icon} color={item.color} />}
              title={item.label}
              detail={[
                item.mail
                  ? "Autopilot"
                  : item.finding?.preview?.scope?.map(brokerName).join(" + ") ||
                    brokerName(item.broker),
                data.profile.name,
                item.task?.due_at ? "Due " + timestamp(item.task.due_at) : null,
              ]
                .filter(Boolean)
                .join(" · ")}
              onClick={() =>
                item.mail ? go("Autopilot") : item.task ? setTask(item.task) : setId(item.id)
              }
            />
          ))}
        </div>
      ) : (
        <Empty>No open actions for this profile.</Empty>
      )}
      {id && <CaseDetails id={id} close={() => setId("")} />}
      {task && <TaskDetails task={task} close={() => setTask(undefined)} />}
    </Panel>
  );
}
export function Actions() {
  const { data, brokerName } = useHousehold();
  const [task, setTask] = useState<Task>();
  return (
    <>
      <PageTitle title="Action Center" sub="Review matches, approvals and manual steps." />
      {data.profile.owner && <BrowserTasks />}
      <ActionQueue />
      <Panel title="Completed tasks">
        <PageList
          items={data.tasks.filter((t) => t.status === "done")}
          render={(t) => (
            <Row
              key={t.id}
              title={title(t.kind)}
              detail={brokerName(t.broker_id)}
              end={status("done")}
              onClick={() => setTask(t)}
            />
          )}
          empty="No completed tasks."
        />
      </Panel>
      {task && <TaskDetails task={task} close={() => setTask(undefined)} />}
    </>
  );
}

export function Cases({ removals = false }: { removals?: boolean }) {
  const { data, brokerName } = useHousehold();
  const [id, setId] = useState("");
  const [observing, setObserving] = useState(false);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("");
  const [order, setOrder] = useState("updated");
  const examples = data.cases.filter(
    (c) => !removals || !["none", "review", "dismissed"].includes(c.progress),
  );
  const field = removals ? "progress" : "exposure";
  const possible = data.cases.filter((c) => c.exposure === "possible").length;
  const results = examples
    .filter(
      (c) =>
        (!filter || c[field] === filter) &&
        brokerName(c.broker_id).toLowerCase().includes(query.trim().toLowerCase()),
    )
    .sort((a, b) =>
      order === "updated"
        ? b.updated_at - a.updated_at
        : order === "score"
          ? b.score - a.score
          : brokerName(a.broker_id).localeCompare(brokerName(b.broker_id)),
    );
  return (
    <>
      <PageTitle
        title={removals ? "Removals" : "Exposures"}
        sub={
          removals
            ? "Track requests separately from evidence of absence."
            : data.cases.filter(exposed).length +
              " active · " +
              possible +
              " potential " +
              (possible === 1 ? "match" : "matches")
        }
      >
        {!removals && data.profile.owner && (
          <button
            className="primary"
            disabled={profileBlocked(data)}
            onClick={() => setObserving(true)}
          >
            <CirclePlus />
            Record finding
          </button>
        )}
      </PageTitle>
      <Panel
        title={removals ? "Removal cases" : "Findings"}
        action={<span className="muted">{quantity(results.length, "result")}</span>}
      >
        <div className="toolbar">
          <SearchBox placeholder="Search by broker" value={query} onChange={setQuery} />
          <Choice
            aria-label="Filter status"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            <option value="">All statuses</option>
            {Array.from(new Set(examples.map((c) => c[field]))).map((s) => (
              <option key={s} value={s}>
                {labels[s] || title(s)}
              </option>
            ))}
          </Choice>
          <Choice aria-label="Sort by" value={order} onChange={(e) => setOrder(e.target.value)}>
            <option value="updated">Most recent</option>
            <option value="score">Highest match</option>
            <option value="broker">Broker A–Z</option>
          </Choice>
        </div>
        <PageList
          key={query + filter + order}
          items={results}
          render={(c) => (
            <Row
              key={c.id}
              icon={
                <Tile
                  icon={removals ? ShieldCheck : exposed(c) ? UserRoundSearch : ScanSearch}
                  color={c.verification === "verified" ? "green" : exposed(c) ? "red" : "blue"}
                />
              }
              title={brokerName(c.broker_id)}
              detail={
                removals
                  ? [
                      title(c.response),
                      c.due_at ? "Due " + timestamp(c.due_at) : timestamp(c.updated_at),
                    ].join(" · ")
                  : [
                      title(c.severity) + " severity",
                      data.profile.owner ? "Match " + c.score : "Read only",
                      timestamp(c.updated_at),
                    ].join(" · ")
              }
              end={
                <span className="tags">
                  {status(c[field])}
                  {status(c.verification)}
                </span>
              }
              onClick={() => setId(c.id)}
            />
          )}
          empty={examples.length ? "No cases match these filters." : "No cases recorded yet."}
        />
      </Panel>
      {removals && data.profile.owner && <Requests />}
      {id && <CaseDetails id={id} close={() => setId("")} />}
      {observing && <ObservationForm close={() => setObserving(false)} />}
    </>
  );
}
