import { useState } from "react";
import { CirclePlus, FileSearch, Trash2 } from "lucide-react";
import { profileBlocked, timestamp, title, useHousehold } from "./api";
import type { State } from "./contracts";
import {
  Choice,
  Confirmation,
  Facts,
  Modal,
  Note,
  PageList,
  Panel,
  Pill,
  Row,
  SearchBox,
  Tile,
} from "./ui";

type Target = NonNullable<State["targets"]>[number];

const guidance: Record<string, string> = {
  search_result:
    "Record the source page. Check the search engine’s personal information or outdated content process separately. Removing an index entry leaves the source intact.",
  directory:
    "Check the publisher’s free suppression route and confirm the listing belongs to you before sharing any detail.",
  public_document:
    "Identify the publisher and ask about redaction or replacement. A cached copy may outlive the document.",
  public_filing:
    "Check the issuing office’s correction or redaction policy. Public record rules may limit what can change.",
  other:
    "Identify the controller and its published process. Stop at payment, account or identity checks.",
};
const requests: Record<string, string> = {
  suppression: "suppressing a public listing",
  deindex: "removing a page from search results",
  access: "obtaining a copy of personal data",
  correction: "correcting inaccurate information",
  redaction: "redacting sensitive details",
  deletion: "deleting personal information",
};
const transitions: Record<string, string[]> = {
  review: ["submitted", "closed"],
  submitted: ["acknowledged", "claimed_suppressed", "denied", "closed"],
  acknowledged: ["claimed_suppressed", "denied", "closed"],
  denied: ["review", "closed"],
  claimed_suppressed: ["review", "closed"],
  closed: ["review"],
};
const labels: Record<string, string> = {
  review: "Review",
  submitted: "Reported submission",
  acknowledged: "Acknowledged",
  denied: "Denied",
  claimed_suppressed: "Suppression claimed",
  closed: "Tracking closed",
};
const actions: Record<string, string> = {
  review: "Reopen review",
  submitted: "Record submission",
  acknowledged: "Record acknowledgement",
  denied: "Record denial",
  claimed_suppressed: "Record suppression claim",
  closed: "Close tracking",
};

function NewTarget({ close }: { close: () => void }) {
  const { data, busy, change } = useHousehold();
  const [category, setCategory] = useState("directory");
  return (
    <Modal title="Add custom target" subtitle={data.profile.name} onClose={close}>
      <Note>
        Store a private reference for manual review. Family Privacy never opens this page, downloads
        a file or sends a request.
      </Note>
      <form
        className="stack"
        autoComplete="off"
        onSubmit={async (e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          const result = await change(
            "targets",
            {
              profile_id: data.profile.id,
              category,
              label: form.get("label"),
              url: form.get("url"),
              request: form.get("request"),
            },
            { success: "Target saved for manual review." },
          );
          if (result) close();
        }}
      >
        <label>
          Service or publisher
          <input name="label" required maxLength={80} placeholder="Directory name" />
        </label>
        <label>
          Source type
          <Choice value={category} onChange={(e) => setCategory(e.target.value)}>
            {Object.keys(guidance).map((key) => (
              <option key={key} value={key}>
                {title(key)}
              </option>
            ))}
          </Choice>
        </label>
        <p>{guidance[category]}</p>
        <label>
          Public source URL
          <input
            name="url"
            type="url"
            required
            maxLength={1024}
            placeholder="https://example.test/listing"
            spellCheck={false}
            aria-describedby="target-url-hint"
          />
        </label>
        <p id="target-url-hint">
          Use a direct HTTPS address without a query, fragment, credentials or private tokens. Omit
          personal details whenever possible.
        </p>
        <label>
          Request type
          <Choice name="request">
            {Object.keys(requests).map((key) => (
              <option key={key} value={key}>
                {title(key)}
              </option>
            ))}
          </Choice>
        </label>
        <button className="primary" disabled={busy || profileBlocked(data)}>
          Save for review
        </button>
      </form>
    </Modal>
  );
}

function Review({ target, close }: { target: Target; close: () => void }) {
  const { data, change, busy } = useHousehold();
  const [next, setNext] = useState("");
  const removing = next === "delete";
  async function record() {
    const options = removing ? {} : { previous: target.status, status: next };
    const result = await change(
      "targets/" + encodeURIComponent(target.id) + "/" + (removing ? "delete" : "update"),
      { profile_id: data.profile.id, ...options },
      { success: removing ? "Target deleted." : "Review updated." },
    );
    setNext("");
    if (result && removing) close();
  }
  return (
    <Modal
      title={target.label}
      subtitle={data.profile.name + " · " + title(target.category)}
      onClose={close}
    >
      <Facts
        items={[
          ["Request", title(target.request)],
          ["Status", labels[target.status]],
          ["Next review", timestamp(target.due_at)],
        ]}
      />
      <p className="source">{target.url}</p>
      <Note>{guidance[target.category]}</Note>
      <details>
        <summary>Voluntary inquiry draft</summary>
        <p>
          Please explain your free process for {requests[target.request]}. What minimum information
          is necessary, and how will you confirm the outcome?
        </p>
        <p>This draft stays local. Verify the recipient first. No legal eligibility is assumed.</p>
      </details>
      <div className="stack">
        <h3>Review history</h3>
        <ol className="timeline">
          {[...target.history].reverse().map((event, i) => (
            <li key={target.history.length - i}>
              <strong>{labels[event.status]}</strong>
              <span>{timestamp(event.at)}</span>
            </li>
          ))}
        </ol>
      </div>
      <Note>
        Record only steps you took or responses you received. Review dates are reminders. No action
        here confirms a removal.
      </Note>
      <div className="buttons">
        {transitions[target.status]?.map((status) => (
          <button
            key={status}
            type="button"
            disabled={busy || profileBlocked(data)}
            onClick={() => setNext(status)}
          >
            {actions[status]}
          </button>
        ))}
        <button type="button" className="danger" disabled={busy} onClick={() => setNext("delete")}>
          <Trash2 size={16} />
          Delete target
        </button>
      </div>
      {next && (
        <Confirmation
          title={removing ? "Delete target?" : actions[next]}
          button={removing ? "Delete" : "Record"}
          destructive={removing}
          onCancel={() => setNext("")}
          onConfirm={() => void record()}
        >
          <p>
            {removing
              ? "Delete this stored reference, its history and reminders from the active database. This cannot be undone."
              : "Update the local tracking status to “" +
                labels[next] +
                "”. No message will be sent."}
          </p>
        </Confirmation>
      )}
    </Modal>
  );
}

export function Targets() {
  const { data, busy } = useHousehold();
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState("");
  const [filter, setFilter] = useState("");
  if (!data.profile.owner) return null;
  const targets = data.targets ?? [];
  const target = targets.find((x) => x.id === selected);
  const query = filter.trim().toLowerCase();
  const results = query
    ? targets.filter((t) =>
        [t.label, t.url, title(t.category), title(t.request), labels[t.status]].some((value) =>
          value.toLowerCase().includes(query),
        ),
      )
    : targets;
  return (
    <Panel
      title="Custom targets"
      action={
        <button
          type="button"
          disabled={busy || profileBlocked(data)}
          onClick={() => setCreating(true)}
        >
          <CirclePlus size={17} />
          Add target
        </button>
      }
    >
      {(targets.length > 5 || filter !== "") && (
        <div className="toolbar">
          <SearchBox placeholder="Search private targets" value={filter} onChange={setFilter} />
        </div>
      )}
      <PageList
        items={results}
        limit={5}
        empty={
          targets.length
            ? "No matching targets."
            : "Track a search result, directory, public document or filing privately."
        }
        render={(t) => (
          <Row
            key={t.id}
            title={t.label}
            icon={<Tile icon={FileSearch} />}
            detail={title(t.category) + " · " + title(t.request)}
            end={<Pill status={t.status}>{labels[t.status]}</Pill>}
            onClick={() => setSelected(t.id)}
          />
        )}
      />
      {creating && <NewTarget close={() => setCreating(false)} />}
      {target && <Review target={target} close={() => setSelected("")} />}
    </Panel>
  );
}
