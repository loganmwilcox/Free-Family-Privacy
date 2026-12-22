import { PlannerImport } from "./PlannerImport";
import { Discovery } from "./Discovery";
import { Targets } from "./Targets";
import { useEffect, useState } from "react";
import { Building2, FilePenLine, Plus, Scan } from "lucide-react";
import { problem, profileBlocked, request, quantity, title, useHousehold } from "./api";
import type { Broker, BrokerDetail } from "./contracts";
import { CaseDetails, ObservationForm } from "./Cases";
import { DraftRequest } from "./Requests";
import {
  Choice,
  ErrorNotice,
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

const facets = [
  "researched",
  "contact_validated",
  "discoverable",
  "assisted",
  "automated",
  "verifiable",
  "tested",
] as const;
const tasks = ["research", "manual_discovery", "false_negative", "access", "deletion", "appeal"];
function Details({ broker: b, close }: { broker: Broker; close: () => void }) {
  const { data, change, busy, brokerName } = useHousehold();
  const [info, setInfo] = useState<BrokerDetail>();
  const [error, setError] = useState("");
  const [mode, setMode] = useState("");
  const [task, setTask] = useState("research");
  const [added, setAdded] = useState(false);
  const id = encodeURIComponent(b.id);
  const paused = data.paused_brokers.includes(b.id);
  const finding = data.cases.find((c) => c.broker_id === b.id);
  useEffect(() => {
    let active = true;
    void request<BrokerDetail>("brokers/" + id)
      .then((body) => {
        if (active) setInfo(body);
      })
      .catch((e) => {
        if (active) setError(problem(e));
      });
    return () => {
      active = false;
    };
  }, [id]);
  return (
    <Modal
      title={b.name}
      subtitle={[b.tier, b.category].filter(Boolean).join(" · ")}
      onClose={close}
    >
      <ErrorNotice text={error} />
      {b.tier === "Synthetic" ? (
        <Note>Demo integration. All actions stay local.</Note>
      ) : (
        <Note warning>
          Directory references are unverified. No links are opened and no requests are sent. Check
          the controller and destination before any manual disclosure.
        </Note>
      )}
      <Facts
        items={[
          ["Domains", b.domains?.join(", ") || "Unknown"],
          ["Parent", b.parent || "Unknown"],
          ["Health", <Pill status={paused ? "paused" : b.health} />],
          ...facets.map((k): [string, string] => [title(k), b[k] ? "Yes" : "No"]),
        ]}
      />
      {info && (
        <>
          {info.adapter && (
            <div className="inset stack">
              <h3>{title(info.adapter.method)} · human review</h3>
              {info.adapter.stale && (
                <Note warning>
                  These notes are more than six months old. Check the site’s current process first.
                </Note>
              )}
              <p>{info.adapter.checkpoint}</p>
              <Facts
                items={[
                  ["Fields to review", info.adapter.fields.join(", ") || "Check current policy"],
                  ["Eligibility", info.adapter.eligibility],
                  ["Evidence", info.adapter.verification],
                  ["Source review", info.adapter.reviewed_on + " · " + title(info.adapter.health)],
                  ["Automatic site requests", info.adapter.external_attempts],
                ]}
              />
            </div>
          )}
          {info.instructions && <p>{info.instructions}</p>}
          {info.mechanism && (
            <Facts
              items={[
                ["No-cost route to check", info.mechanism],
                ["Human verification", info.checkpoint],
                ["Verification limit", info.limitation],
              ]}
            />
          )}
          {info.opt_out_url && (
            <div>
              <h3>Unverified reference</h3>
              <p className="source">{info.opt_out_url}</p>
            </div>
          )}
          {info.related?.length ? (
            <p>Related brands · {info.related.map(brokerName).join(", ")}</p>
          ) : null}
          {info.registry_filings?.length ? (
            <p>California filing IDs · {info.registry_filings.join(", ")}</p>
          ) : null}
          {info.cofiled_hosts?.length ? (
            <p>
              Also named on a filing · {info.cofiled_hosts.join(", ")}. Suppression scope is
              unconfirmed.
            </p>
          ) : null}
          {info.conflicts?.length ? (
            <p>Needs review · {info.conflicts.map(title).join(", ")}</p>
          ) : null}
          {info.sources?.length ? <p>Sources · {info.sources.join(", ")}</p> : null}
        </>
      )}
      <div className="buttons">
        {finding && <button onClick={() => setMode("case")}>View case</button>}
        {data.user.admin && (
          <button
            disabled={busy}
            onClick={() => void change("brokers/" + id + "/pause", { paused: !paused })}
          >
            {paused ? "Resume" : "Pause"} broker
          </button>
        )}
      </div>
      {data.profile.owner && b.health !== "changed" && (
        <>
          <div className="buttons">
            {b.tier === "Synthetic" && (
              <button
                disabled={busy || profileBlocked(data, b.id)}
                onClick={async () => {
                  if (await change("scan", { profile_id: data.profile.id, broker_id: b.id }))
                    setMode("case");
                }}
              >
                <Scan size={16} />
                Run scan
              </button>
            )}
            {b.tier !== "Synthetic" && (
              <button disabled={profileBlocked(data, b.id)} onClick={() => setMode("record")}>
                <Plus size={16} />
                Record finding
              </button>
            )}
            <button onClick={() => setMode("draft")}>
              <FilePenLine size={16} />
              Draft request
            </button>
          </div>
          <label>
            Manual task
            <Choice
              value={task}
              onChange={(e) => {
                setAdded(false);
                setTask(e.target.value);
              }}
            >
              {tasks.map((t) => (
                <option key={t} value={t}>
                  {title(t)}
                </option>
              ))}
            </Choice>
          </label>
          <button
            className="primary"
            disabled={busy || added || profileBlocked(data, b.id)}
            onClick={async () => {
              if (
                await change("tasks", { profile_id: data.profile.id, broker_id: b.id, kind: task })
              )
                setAdded(true);
            }}
          >
            {added ? "Added to Action Center" : "Create task"}
          </button>
        </>
      )}
      {data.profile.owner && b.tier !== "Synthetic" && b.health !== "changed" && (
        <Discovery bid={b.id} finding={finding} />
      )}
      {mode === "record" && <ObservationForm broker={b.id} close={() => setMode("")} />}
      {mode === "draft" && <DraftRequest broker={b.id} onClose={() => setMode("")} />}
      {mode === "case" && finding && <CaseDetails id={finding.id} close={() => setMode("")} />}
    </Modal>
  );
}

export function Brokers() {
  const { data } = useHousehold();
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("");
  const [tier, setTier] = useState("");
  const [broker, setBroker] = useState<Broker>();
  const [importing, setImporting] = useState(false);
  const inventory = data.brokers.filter((b) => b.tier !== "Synthetic");
  const results = data.brokers
    .filter((b) => {
      if (tier && b.tier !== tier) return false;
      if (filter === "paused" && !data.paused_brokers.includes(b.id)) return false;
      if (filter && filter !== "paused" && !b[filter as (typeof facets)[number]]) return false;
      return [b.name, b.parent, b.category, ...(b.domains || [])]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase());
    })
    .sort(
      (a, b) =>
        Number(b.tier === "Synthetic") - Number(a.tier === "Synthetic") ||
        Number(b.researched) - Number(a.researched) ||
        a.name.localeCompare(b.name),
    );
  return (
    <>
      <PageTitle
        title="Brokers"
        sub={
          inventory.length.toLocaleString() +
          " cataloged · " +
          inventory.filter((b) => b.researched).length +
          " researched · " +
          inventory.filter((b) => b.tested).length +
          " tested outside the simulator"
        }
      />
      <Panel
        title="Broker directory"
        action={<span className="muted">{quantity(results.length, "result")}</span>}
      >
        <div className="toolbar">
          <SearchBox
            value={query}
            onChange={setQuery}
            placeholder="Search name, domain or parent"
          />
          <Choice aria-label="Filter tier" value={tier} onChange={(e) => setTier(e.target.value)}>
            <option value="">All tiers</option>
            {Array.from(new Set(data.brokers.map((b) => b.tier)))
              .sort()
              .map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
          </Choice>
          <Choice
            aria-label="Filter capability"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            <option value="">All capabilities</option>
            {[...facets, "paused"].map((f) => (
              <option key={f} value={f}>
                {title(f)}
              </option>
            ))}
          </Choice>
        </div>
        <PageList
          key={query + filter + tier}
          items={results}
          render={(b) => (
            <Row
              key={b.id}
              icon={<Tile icon={Building2} color={b.tier === "Synthetic" ? "violet" : "blue"} />}
              title={b.name}
              detail={[b.domains?.[0], b.category, b.tier].filter(Boolean).join(" · ")}
              end={
                <Pill
                  status={
                    data.paused_brokers.includes(b.id)
                      ? "paused"
                      : b.tier === "Synthetic"
                        ? "demo"
                        : b.researched
                          ? "researched"
                          : "cataloged"
                  }
                />
              }
              onClick={() => setBroker(b)}
            />
          )}
        />
      </Panel>
      {data.profile.owner && (
        <>
          <button onClick={() => setImporting(true)}>Open offline plan</button>
          {importing && (
            <PlannerImport
              key={data.profile.id}
              close={() => setImporting(false)}
              select={(b) => {
                setImporting(false);
                setBroker(b);
              }}
            />
          )}
          <Targets />
        </>
      )}
      <p className="attribution">
        Catalog adapted from Optery, Inc. (CC BY-NC-SA 4.0) and Delistd (MIT). See the third-party
        notices for source and licensing details.
      </p>
      {broker && <Details broker={broker} close={() => setBroker(undefined)} />}
    </>
  );
}
