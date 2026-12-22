import { useState } from "react";
import { ArrowDownToLine, AlertTriangle, ShieldCheck, Search, History } from "lucide-react";
import { profileBlocked, timestamp, title, useHousehold } from "./api";
import { Choice, Confirmation, Facts, Note, Panel, Row, Tile } from "./ui";
import { exposed } from "./work";
import { CaseDetails } from "./Cases";

export function Operations() {
  const { data, go, brokerName, refresh } = useHousehold();
  const [id, setId] = useState("");
  const issues = data.cases.filter(
    (c) =>
      c.progress !== "dismissed" &&
      (c.exposure === "reappeared" || c.health !== "healthy" || exposed(c)),
  );
  const sorted = [...issues].sort(
    (a, b) =>
      Number(b.exposure === "reappeared") - Number(a.exposure === "reappeared") ||
      b.updated_at - a.updated_at,
  );
  const claims = data.cases.filter((c) =>
    ["suppression_confirmed", "no_record_claimed"].includes(c.response),
  ).length;
  const quiet = data.cases.filter((c) => c.owner_absent && exposed(c)).length;
  const active = data.jobs.filter(
    (j) =>
      j.kind === "manual_review" &&
      j.broker_id &&
      j.status !== "dead" &&
      !data.paused_brokers.includes(j.broker_id),
  ).length;
  const signals = new Set(issues.flatMap((c) => c.signals));
  const limits = issues.filter((c) => c.health !== "healthy").length;
  return (
    <Panel
      title="Privacy operations"
      action={
        <button className="link" onClick={() => go("Reports")}>
          Review progress
        </button>
      }
    >
      <div className="ops-summary">
        <button onClick={() => go("Exposures")}>
          <Search size={19} /> <strong>{data.overview.active}</strong> <span>Active exposures</span>
        </button>
        <button onClick={() => go("Removals")}>
          <ShieldCheck size={19} /> <strong>{data.overview.verified}</strong>{" "}
          <span>Verified absent</span>
        </button>
        <button onClick={() => go("Exposures")}>
          <History size={19} /> <strong>{data.overview.reappeared}</strong> <span>Reappeared</span>
        </button>
        <button onClick={() => go("Monitoring")}>
          <AlertTriangle size={19} /> <strong>{limits}</strong> <span>Check issues</span>
        </button>
      </div>
      {data.profile.owner && (
        <p>
          {profileBlocked(data)
            ? "Processing paused or awaiting consent."
            : data.demo
              ? "Demo scans and removals stay in the simulator."
              : active
                ? active +
                  " broker review schedules. The worker queues local reminders. You perform the checks."
                : "Set up a review schedule from a broker’s discovery controls."}{" "}
          {claims} broker claims in tracked cases. Only separate public checks can verify absence.
          {quiet > 0 &&
            ` You no longer found ${quiet} of the active exposures in two rounds of your own checks.`}
        </p>
      )}
      {sorted.length > 0 && (
        <div className="rows">
          {sorted.slice(0, 3).map((c) => (
            <Row
              key={c.id}
              title={brokerName(c.broker_id)}
              icon={
                <Tile
                  icon={c.health === "healthy" ? Search : AlertTriangle}
                  color={c.exposure === "reappeared" ? "red" : "gold"}
                />
              }
              detail={[
                title(c.exposure),
                c.health !== "healthy" ? title(c.health) : "",
                ...c.signals.map(title),
              ]
                .filter(Boolean)
                .join(" · ")}
              end={timestamp(c.last_valid_at)}
              onClick={() => setId(c.id)}
            />
          ))}
        </div>
      )}
      {data.profile.owner && (
        <div className="buttons">
          <button onClick={() => go("Brokers")}>Check a broker</button>
          <button onClick={() => go("Action Center")}>Review actions</button>
          {signals.size > 0 && (
            <details className="operations">
              <summary>Prevention tips for these findings</summary>
              <div className="stack">
                {signals.has("email") && (
                  <p>
                    Use unique passwords, turn on MFA and check the optional breach alerts under
                    Autopilot.
                  </p>
                )}
                {signals.has("phone") && (
                  <p>
                    Ask your carrier about a port-out lock. Ignore unexpected verification calls or
                    codes.
                  </p>
                )}
                {(signals.has("address") || signals.has("historical_address")) && (
                  <p>Check public filings and review the home imagery options in Autopilot.</p>
                )}
                <p>
                  Check the source before sharing more information. Review linked search results
                  separately under Brokers.
                </p>
              </div>
            </details>
          )}
        </div>
      )}
      {data.household.length > 1 && (
        <details className="operations">
          <summary>Household summaries · {data.household.length} profiles</summary>
          <div className="rows">
            {data.household.map((p) => (
              <Row
                key={p.id}
                title={data.profiles.find((item) => item.id === p.id)?.name}
                detail={
                  p.active +
                  " active · " +
                  p.verified +
                  " verified absent · " +
                  p.reappeared +
                  " returned"
                }
                onClick={() => void refresh(p.id)}
              />
            ))}
          </div>
        </details>
      )}
      {id && <CaseDetails id={id} close={() => setId("")} />}
    </Panel>
  );
}

type Counts = {
  days: number;
  at: number;
  first_seen: number;
  additional_findings: number;
  absence_events: number;
  returns: number;
  unresolved: number;
  high_risk: number;
  recent_verified: number;
  tasks: number;
  upcoming: number;
  overdue: number;
  check_issues: number;
  pending: number;
  mail_pending: number;
  mail_attention: number;
  index_open: number;
  custom_open: number;
  new_brokers: number;
  assisted_guides: number;
  held_guides: number;
  commissioned: number;
};
type Prepared = { summary: Counts; pdf: string };
export function PeriodReport({ days, onDays }: { days: number; onDays: (n: number) => void }) {
  const { data, busy, change } = useHousehold();
  const [prepared, setPrepared] = useState<Prepared>();
  const [confirm, setConfirm] = useState(false);
  const s = prepared?.summary.days === days ? prepared.summary : undefined;
  function download() {
    if (!prepared || !s) return;
    const bytes = Uint8Array.from(atob(prepared.pdf), (c) => c.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([bytes], { type: "application/pdf" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "privacy-progress-" + s.days + "-days.pdf";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setConfirm(false);
  }
  return (
    <Panel
      title="Privacy progress"
      action={
        <Choice
          aria-label="Summary period"
          disabled={busy}
          value={days}
          onChange={(e) => {
            onDays(Number(e.target.value));
            setPrepared(undefined);
            setConfirm(false);
          }}
        >
          <option value={30}>Monthly · 30 days</option>
          <option value={90}>Quarterly · 90 days</option>
        </Choice>
      }
    >
      <p>
        Generate a private summary of retained evidence for {data.profile.name}. Monthly and
        quarterly snapshots run on the worker.
      </p>
      <div className="buttons">
        <button
          className="primary"
          disabled={busy || profileBlocked(data)}
          onClick={async () =>
            setPrepared(
              await change<Prepared>(
                "report/summary",
                { profile_id: data.profile.id, days },
                { refresh: false },
              ),
            )
          }
        >
          {s ? "Refresh report" : "Generate report"}
        </button>
        {s && (
          <button disabled={busy || profileBlocked(data)} onClick={() => setConfirm(true)}>
            <ArrowDownToLine size={17} />
            Download PDF
          </button>
        )}
      </div>
      {s && (
        <>
          <p>
            As of {timestamp(s.at)} · {data.demo ? "Synthetic data" : "One profile"}
          </p>
          <div className="fields progress-counts">
            <Facts
              items={[
                ["First recorded matches", s.first_seen],
                ["Additional findings", s.additional_findings],
                ["Verified absence events", s.absence_events],
                ["Re-exposure events", s.returns],
                ["New catalog entries", s.new_brokers],
                ["Unresolved cases", s.unresolved],
                ["High risk", s.high_risk],
                ["Verified within 30 days", s.recent_verified],
                ["Check issues", s.check_issues],
              ]}
            />
            <Facts
              items={[
                ["Pending case actions", s.pending],
                ["Queued or waiting for mail", s.mail_pending],
                ["Mail needing review", s.mail_attention],
                ["Custom sources open", s.custom_open],
                ["Search results open", s.index_open],
                ["Open tasks", s.tasks],
                ["Due or overdue", s.overdue],
                ["Due within a week", s.upcoming],
              ]}
            />
          </div>
          <Note>
            {s.assisted_guides} local guides · {s.held_guides} restricted or held · {s.commissioned}{" "}
            live-tested adapters. Older observations may have expired. Categories can overlap.
          </Note>
        </>
      )}
      {confirm && (
        <Confirmation
          title="Save an unencrypted report?"
          button="Save PDF"
          onConfirm={download}
          onCancel={() => setConfirm(false)}
        >
          The PDF contains counts and dates only. Keep the downloaded file private.
        </Confirmation>
      )}
    </Panel>
  );
}
