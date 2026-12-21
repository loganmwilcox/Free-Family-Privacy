import { useState } from "react";
import { FilePenLine } from "lucide-react";
import { profileBlocked, title, useHousehold } from "./api";
import type { Right } from "./contracts";
import { BrokerSelect, Check, Choice, Facts, Modal, Note, PageList, Panel, Pill, Row } from "./ui";

type Draft = {
  draft: string;
  basis: string;
  due_on: string | null;
  remind_on: string | null;
  disclaimer: string;
  notes: string[];
  escalation: string[];
};
const today = () => new Date().toISOString().slice(0, 10);

export function DraftRequest({ broker = "", onClose }: { broker?: string; onClose: () => void }) {
  const { data, change, busy, brokerName } = useHousehold();
  const { rights } = data;
  const [id, setId] = useState(broker);
  const [action, setAction] = useState(rights.actions[0]?.id);
  const [basis, setBasis] = useState("voluntary");
  const [received, setReceived] = useState("");
  const [checks, setChecks] = useState<string[]>([]);
  const [draft, setDraft] = useState<Draft>();
  const requirements = [
    ...(basis === "TN" ? rights.requirements : []),
    ...(action === "appeal"
      ? [{ id: "denial", label: "I received a refusal for this request." }]
      : []),
  ];
  const payload = {
    profile_id: data.profile.id,
    broker_id: id,
    action,
    basis,
    checks,
    ...(received ? { received_on: received } : {}),
  };
  return (
    <Modal title="Draft a privacy request" subtitle={data.profile.name} onClose={onClose}>
      <Note>{rights.disclaimer}</Note>
      {!draft ? (
        <form
          className="stack"
          onSubmit={async (e) => {
            e.preventDefault();
            setDraft(await change<Draft>("rights/preview", payload, { refresh: false }));
          }}
        >
          <BrokerSelect
            required
            value={id}
            onChange={(v) => {
              setId(v);
              setChecks([]);
            }}
          />
          <label>
            Request type
            <Choice
              value={action}
              onChange={(e) => {
                setAction(e.target.value);
                setChecks([]);
              }}
            >
              {rights.actions.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.label}
                </option>
              ))}
            </Choice>
          </label>
          <label>
            Basis
            <Choice
              value={basis}
              onChange={(e) => {
                setBasis(e.target.value);
                setChecks([]);
              }}
            >
              <option value="voluntary">Voluntary request</option>
              <option value="TN">Tennessee Information Protection Act</option>
            </Choice>
          </label>
          {requirements.map((r) => (
            <Check
              key={r.id}
              required
              checked={checks.includes(r.id)}
              onChange={(e) =>
                setChecks(e.target.checked ? [...checks, r.id] : checks.filter((v) => v !== r.id))
              }
            >
              {r.label}
            </Check>
          ))}
          <label>
            Date received by broker (optional)
            <input
              type="date"
              max={today()}
              value={received}
              onChange={(e) => {
                setReceived(e.target.value);
                setChecks([]);
              }}
            />
          </label>
          <p>
            For an existing request, enter the actual receipt date to track follow-up. Leave blank
            for a new draft.
          </p>
          {profileBlocked(data, id) && (
            <Note warning>Check consent and resume processing before preparing a request.</Note>
          )}
          <button className="primary" disabled={busy || profileBlocked(data, id)}>
            Preview draft
          </button>
        </form>
      ) : (
        <>
          <h3>{brokerName(id)}</h3>
          <pre>{draft.draft}</pre>
          {draft.due_on && (
            <Facts
              items={[
                [draft.basis === "TN" ? "Estimated deadline" : "Voluntary follow-up", draft.due_on],
                ["Reminder", draft.remind_on],
              ]}
            />
          )}
          {draft.notes.map((n) => (
            <p key={n}>{n}</p>
          ))}
          {draft.escalation.length > 0 && (
            <details>
              <summary>Preparing an escalation</summary>
              {draft.escalation.map((n) => (
                <p key={n}>{n}</p>
              ))}
            </details>
          )}
          <div className="buttons">
            <button onClick={() => setDraft(undefined)}>Edit details</button>
            {received && (
              <button
                className="primary"
                disabled={busy}
                onClick={async () => {
                  if (
                    await change("rights/track", payload, { success: "Request added to tracking." })
                  )
                    onClose();
                }}
              >
                Track existing request
              </button>
            )}
          </div>
        </>
      )}
    </Modal>
  );
}

function RequestDetails({ item, onClose }: { item: Right; onClose: () => void }) {
  const { data, change, busy, brokerName } = useHousehold();
  const update = async (action: string, extra = {}) => {
    if (
      await change(
        "rights/update",
        { profile_id: data.profile.id, id: item.id, action, ...extra },
        { success: "Request updated." },
      )
    )
      onClose();
  };
  return (
    <Modal
      title={brokerName(item.broker_id)}
      subtitle={data.rights.actions.find((a) => a.id === item.action)?.label}
      onClose={onClose}
    >
      <Facts
        items={[
          ["Basis", title(item.basis)],
          ["Received", item.received_on],
          ["Status", title(item.status)],
          ["Reminder", item.remind_on],
          [item.basis === "TN" ? "Estimated deadline" : "Follow-up", item.due_on],
          ["Extended", item.extended ? "Yes" : "No"],
        ]}
      />
      {item.status === "open" && (
        <>
          <Note>
            Closing or recording a denial ends tracking. These records do not establish removal.
          </Note>
          <div className="buttons">
            <button disabled={busy} onClick={() => void update("close")}>
              Close request
            </button>
            <button disabled={busy} onClick={() => void update("deny")}>
              Record denial
            </button>
          </div>
          {item.basis === "TN" && item.action !== "appeal" && !item.extended && (
            <details>
              <summary>Record an extension</summary>
              <form
                className="stack"
                onSubmit={(e) => {
                  e.preventDefault();
                  void update("extend", {
                    notice_on: new FormData(e.currentTarget).get("notice"),
                    reason_given: true,
                  });
                }}
              >
                <label>
                  Date of notice
                  <input required name="notice" type="date" min={item.received_on} max={today()} />
                </label>
                <Check required>The controller provided a reason for the extension.</Check>
                <button disabled={busy}>Record extension</button>
              </form>
            </details>
          )}
        </>
      )}
      {item.status === "denied" && (
        <Note warning>
          Review the controller’s response for appeal instructions. You can prepare a separate
          appeal from Draft request.
        </Note>
      )}
    </Modal>
  );
}

export function Requests() {
  const { data, brokerName } = useHousehold();
  const [draft, setDraft] = useState(false);
  const [item, setItem] = useState<Right>();
  return (
    <Panel
      title="Privacy requests"
      action={
        <button onClick={() => setDraft(true)}>
          <FilePenLine size={16} />
          Draft request
        </button>
      }
    >
      <p>Draft a voluntary or Tennessee request and track receipt dates. No messages are sent.</p>
      <PageList
        items={data.rights.tracked}
        empty="No requests tracked yet."
        render={(r) => (
          <Row
            key={r.id}
            title={
              brokerName(r.broker_id) +
              " · " +
              (data.rights.actions.find((a) => a.id === r.action)?.label || title(r.action))
            }
            detail={[
              title(r.basis),
              "Received " + r.received_on,
              (r.basis === "TN" ? "Est. deadline " : "Follow-up ") + r.due_on,
            ].join(" · ")}
            end={<Pill status={r.status} />}
            onClick={() => setItem(r)}
          />
        )}
      />
      {draft && <DraftRequest onClose={() => setDraft(false)} />}
      {item && <RequestDetails item={item} onClose={() => setItem(undefined)} />}
    </Panel>
  );
}
