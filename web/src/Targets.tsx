import { useState } from "react";
import { CirclePlus, FileSearch, Trash2 } from "lucide-react";
import { profileBlocked, timestamp, title, useHousehold } from "./api";
import type { State } from "./contracts";
import {
  Check,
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
  submitted: ["escalated", "acknowledged", "claimed_suppressed", "denied", "closed"],
  acknowledged: ["escalated", "claimed_suppressed", "denied", "closed"],
  denied: ["review", "closed", "escalated"],
  escalated: ["review", "closed", "claimed_suppressed", "denied"],
  claimed_suppressed: ["review", "closed"],
  closed: ["review"],
};
const labels: Record<string, string> = {
  review: "Review",
  escalated: "Escalated",
  checked: "Owner check",
  returned: "Reported return",
  research_saved: "Research saved",
  submitted: "Reported submission",
  acknowledged: "Acknowledged",
  denied: "Denied",
  claimed_suppressed: "Suppression claimed",
  closed: "Tracking closed",
};
const actions: Record<string, string> = {
  review: "Reopen review",
  escalated: "Record escalation",
  submitted: "Record submission",
  acknowledged: "Record acknowledgement",
  denied: "Record denial",
  claimed_suppressed: "Record suppression claim",
  closed: "Close tracking",
};

const engines = new Map<string, { guide: string; links: [string, string][] }>([
  [
    "Google",
    {
      guide:
        "Search your name and the publisher. Use Results about you for contact details. Request a refresh only after the source has changed.",
      links: [
        ["Personal information", "https://support.google.com/websearch/answer/9673730?hl=en"],
        ["Outdated result", "https://support.google.com/websearch/answer/6349986?hl=en"],
      ],
    },
  ],
  [
    "Bing",
    {
      guide:
        "Search Bing for the page. Use the content removal tool for missing or changed content. Review Microsoft’s reporting options for a privacy concern. Sign-in may be required.",
      links: [
        ["Content removal", "https://www.bing.com/webmasters/tools/contentremoval"],
        ["Report a concern", "https://www.microsoft.com/en-us/digitalsafety/report-a-concern"],
      ],
    },
  ],
  [
    "DuckDuckGo",
    {
      guide:
        "Check the same query here and on Bing. Request removal through Bing first for traditional results. If the listing persists after Bing removes it, follow DuckDuckGo’s instructions.",
      links: [
        [
          "Removal instructions",
          "https://duckduckgo.com/duckduckgo-help-pages/results/can-a-result-be-removed",
        ],
      ],
    },
  ],
  [
    "Yahoo",
    {
      guide:
        "Check whether Yahoo publishes the page. For other sites, contact the publisher and check again after the index refresh. Yahoo says this can take 10–12 weeks.",
      links: [["Yahoo Search help", "https://help.yahoo.com/kb/SLN4530.html"]],
    },
  ],
]);

function EngineGuide({ name }: { name: string }) {
  const engine = engines.get(name);
  if (!engine) return null;
  return (
    <div className="inset stack">
      <p>{engine.guide}</p>
      <div className="buttons">
        {engine.links.map(([text, url]) => (
          <a key={url} href={url} target="_blank" rel="noopener noreferrer">
            {text} ↗
          </a>
        ))}
      </div>
      <p>
        Check the index and the publisher independently. Links open without your query or listing.
      </p>
    </div>
  );
}

function Research({ target }: { target: Target }) {
  const { data, change, busy } = useHousehold();
  const subject = { profile_id: data.profile.id };
  const saved = target.research;
  const [basis, setBasis] = useState(saved?.jurisdiction ?? "voluntary");
  const rule = data.jurisdictions.find((j) => j.code === basis);
  const chosen = data.jurisdictions.find((j) => j.code === saved?.jurisdiction);
  const blocked = busy || profileBlocked(data);
  const prefix = "targets/" + target.id + "/";
  return (
    <>
      {target.category === "search_result" && <EngineGuide name={target.label} />}
      <details className="operations">
        <summary>Controller, policy and eligibility</summary>
        <form
          autoComplete="off"
          className="stack"
          onSubmit={async (e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            await change(
              prefix + "research",
              {
                ...subject,
                controller: f.get("controller"),
                policy: f.get("policy"),
                channel: f.get("channel"),
                jurisdiction: basis,
                eligible: f.has("eligible"),
              },
              { success: "Private research saved." },
            );
          }}
        >
          <p>
            Compare the publisher’s legal notice, privacy policy and request process. Check where
            you live, exemptions and the type of record. Leave the request voluntary when unsure.
          </p>
          <label>
            Organization responsible
            <input
              name="controller"
              required={basis !== "voluntary"}
              maxLength={80}
              defaultValue={saved?.controller}
            />
          </label>
          <label>
            Public privacy policy URL
            <input
              name="policy"
              type="url"
              required={basis !== "voluntary"}
              maxLength={1024}
              defaultValue={saved?.policy}
            />
          </label>
          <label>
            Request channel
            <Choice name="channel" defaultValue={saved?.channel ?? "unknown"}>
              <option value="unknown">Research needed</option>
              <option value="email">Email draft</option>
              <option value="form">Guided form</option>
              <option value="manual">Manual</option>
            </Choice>
          </label>
          <label>
            Jurisdiction
            <Choice value={basis} onChange={(e) => setBasis(e.target.value)}>
              {data.jurisdictions.map((j) => (
                <option key={j.code} value={j.code}>
                  {j.name}
                </option>
              ))}
            </Choice>
          </label>
          {rule && basis !== "voluntary" && (
            <>
              <p>
                {rule.law} · {rule.citation}. Typical response window of {rule.response_days} days.
                Check the applicable deadline separately.
              </p>
              <Check key={basis} name="eligible" required>
                I confirmed my eligibility and that the organization and record are covered.
              </Check>
            </>
          )}
          <button disabled={blocked}>Save research</button>
        </form>
      </details>
      <details className="operations">
        <summary>Request and follow-up drafts</summary>
        <div className="stack">
          <p>
            {saved?.channel === "form"
              ? "Review every required field on the publisher’s form and stop at new requests for identity documents."
              : "Use only a verified recipient. Send any request outside this application."}
          </p>
          <h3>Initial request</h3>
          <p>
            Please help me with {requests[target.request]}.{" "}
            {chosen && saved?.eligible && chosen.code !== "voluntary"
              ? "I request this under " + chosen.law + " (" + chosen.citation + ")."
              : "I ask for your voluntary assistance."}{" "}
            Please explain the minimum information needed and confirm the scope of your response.
          </p>
          <h3>Follow-up or escalation</h3>
          <p>
            Please review my earlier request and confirm what action you took. If you cannot act,
            please explain the reason, the records still held and the available appeal process.
          </p>
          {chosen && (
            <a href={chosen.regulator_url} target="_blank" rel="noopener noreferrer">
              Review guidance from {chosen.regulator} ↗
            </a>
          )}
          <p>Drafts stay local. No legal advice or automatic filing.</p>
        </div>
      </details>
      {target.status !== "closed" && (
        <details className="operations">
          <summary>Log a visibility check</summary>
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              await change(
                prefix + "check",
                { ...subject, surface: f.get("surface"), outcome: f.get("outcome") },
                { success: "Observation saved." },
              );
            }}
          >
            <p>
              Compare the original page with a fresh search on separate days. An inaccessible page
              stays unknown.
            </p>
            <label>
              Surface checked
              <Choice name="surface">
                {target.category === "search_result" && (
                  <option value="index">Search engine result</option>
                )}
                <option value="source">Original source</option>
                <option value="fresh_search">Fresh search</option>
              </Choice>
            </label>
            <label>
              What you observed
              <Choice name="outcome" defaultValue="" required>
                <option value="">Choose a result</option>
                {["visible", "not_observed", "ambiguous", "inaccessible", "failed"].map((k) => (
                  <option key={k} value={k}>
                    {title(k)}
                  </option>
                ))}
              </Choice>
            </label>
            <button disabled={blocked}>Record check</button>
          </form>
        </details>
      )}
    </>
  );
}

function NewTarget({ close, search }: { close: () => void; search: boolean }) {
  const { data, busy, change } = useHousehold();
  const [category, setCategory] = useState(search ? "search_result" : "directory");
  const [engine, setEngine] = useState("Google");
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
        {category === "search_result" ? (
          <>
            <label>
              Search engine
              <Choice name="label" value={engine} onChange={(e) => setEngine(e.target.value)}>
                {Array.from(engines.keys()).map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </Choice>
            </label>
            <EngineGuide name={engine} />
          </>
        ) : (
          <label>
            Service or publisher
            <input name="label" required maxLength={80} placeholder="Directory name" />
          </label>
        )}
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
          <Choice
            name="request"
            key={category}
            defaultValue={category === "search_result" ? "deindex" : "suppression"}
          >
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
      <Research target={target} />
      <div className="stack">
        <h3>Review history</h3>
        <ol className="timeline">
          {[...target.history].reverse().map((event, i) => (
            <li key={target.history.length - i}>
              <strong>
                {labels[event.status]}
                {event.surface ? " · " + title(event.surface) + " · " + title(event.outcome) : ""}
              </strong>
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
  const [creating, setCreating] = useState("");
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
        <div className="buttons">
          <button disabled={busy || profileBlocked(data)} onClick={() => setCreating("search")}>
            Track search result
          </button>
          <button
            type="button"
            disabled={busy || profileBlocked(data)}
            onClick={() => setCreating("target")}
          >
            <CirclePlus size={17} />
            Add target
          </button>
        </div>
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
      {creating && <NewTarget search={creating === "search"} close={() => setCreating("")} />}
      {target && <Review target={target} close={() => setSelected("")} />}
    </Panel>
  );
}
