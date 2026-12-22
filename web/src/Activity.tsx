import { useState } from "react";
import { ArrowDownToLine, FilePlus2, RefreshCw } from "lucide-react";
import { profileBlocked, timestamp, quantity, title, useHousehold } from "./api";
import type { Job, Snapshot } from "./contracts";
import { Comparison, Imports } from "./Migration";
import { PeriodReport } from "./Progress";
import { Trend, Verification } from "./Overview";
import { CaseDetails } from "./Cases";
import { Confirmation, Facts, Modal, PageList, PageTitle, Panel, Pill, Row, Tabs } from "./ui";

function JobDetails({ job, close }: { job: Job; close: () => void }) {
  const { data, brokerName, busy, change } = useHousehold();
  return (
    <Modal title={title(job.kind)} subtitle={brokerName(job.broker_id)} onClose={close}>
      <Facts
        items={[
          ["Status", <Pill status={job.status} />],
          ["Last run", timestamp(job.last_run)],
          ["Due", timestamp(job.due_at)],
          ["Attempts", job.attempts],
          ["Interval", job.interval ? job.interval / 60 + " minutes" : "Once"],
          ["Last error", job.last_error || "None"],
        ]}
      />
      {job.status === "dead" && data.profile.owner && (
        <button
          className="primary"
          disabled={busy || profileBlocked(data, job.broker_id)}
          onClick={async () => {
            if (
              await change(
                "jobs/" + job.id + "/retry",
                { profile_id: data.profile.id },
                { success: "Retry queued." },
              )
            )
              close();
          }}
        >
          Queue retry
        </button>
      )}
    </Modal>
  );
}
export function Monitoring() {
  const { data, brokerName, refresh, busy } = useHousehold();
  const [tab, setTab] = useState("Schedule");
  const [job, setJob] = useState<Job>();
  const [finding, setFinding] = useState("");
  const exceptions = data.cases.filter(
    (c) =>
      c.health !== "healthy" ||
      c.exposure === "reappeared" ||
      c.history.some((h) => h.event === "reappeared"),
  );
  return (
    <>
      <PageTitle
        title="Monitoring"
        sub={
          data.worker.last_seen
            ? "Worker last seen " + timestamp(data.worker.last_seen)
            : "No worker heartbeat recorded"
        }
      >
        <button onClick={() => void refresh()} disabled={busy}>
          <RefreshCw />
          Refresh
        </button>
      </PageTitle>
      <Panel
        title="Processing status"
        action={
          <Pill status={data.stopped ? "stopped" : data.worker.healthy ? "online" : "offline"} />
        }
      >
        <Facts
          items={[
            ["Profile schedule", title(data.profile.frequency)],
            ["Stopped brokers", data.paused_brokers.length],
            ["Failed jobs", data.jobs.filter((j) => j.status === "dead").length],
            [
              "Reappearances",
              data.cases.flatMap((c) => c.history.filter((e) => e.event === "reappeared")).length,
            ],
          ]}
        />
        <p>
          Scheduled checks use local records and available fixtures. Real broker research and
          verification require manual review.
        </p>
      </Panel>
      <Panel>
        <Tabs
          values={["Schedule", "Integration issues", "Activity"]}
          current={tab}
          onSelect={setTab}
        />
        {tab === "Schedule" && (
          <PageList
            items={data.jobs}
            empty="No visible jobs."
            render={(j) => (
              <Row
                key={j.id}
                title={title(j.kind)}
                detail={brokerName(j.broker_id) + " · Due " + timestamp(j.due_at)}
                end={<Pill status={j.status} />}
                onClick={() => setJob(j)}
              />
            )}
          />
        )}
        {tab === "Integration issues" && (
          <PageList
            items={exceptions}
            empty="No integration failures or reappearances recorded."
            render={(c) => (
              <Row
                key={c.id}
                title={brokerName(c.broker_id)}
                detail={c.limitation || title(c.exposure)}
                end={<Pill status={c.health} />}
                onClick={() => setFinding(c.id)}
              />
            )}
          />
        )}
        {tab === "Activity" && (
          <PageList
            items={data.activity.map((a, i) => ({ ...a, i }))}
            render={(a) => <Row key={a.i} title={title(a.event)} detail={timestamp(a.at)} />}
          />
        )}
      </Panel>
      {job && <JobDetails job={job} close={() => setJob(undefined)} />}
      {finding && <CaseDetails id={finding} close={() => setFinding("")} />}
    </>
  );
}

// Explicit allowlist: never serialize user, profile, broker names, case IDs or event payloads.
function metrics(r: Omit<Snapshot, "at">) {
  return {
    active: r.active,
    verified_absent: r.verified,
    limited: r.limited,
    reappeared: r.reappeared,
    total: r.total,
  };
}
function SummaryExport() {
  const { data } = useHousehold();
  const [confirm, setConfirm] = useState(false);
  const download = () => {
    const body = {
      format: "family-privacy-summary-v1",
      synthetic: data.demo,
      generated_at: new Date().toISOString(),
      current: metrics(data.overview),
      snapshots: data.reports.map((r) => ({ at: r.at, ...metrics(r) })),
    };
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(body, null, 2)], { type: "application/json" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = "family-privacy-summary.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setConfirm(false);
  };
  return (
    <>
      <button onClick={() => setConfirm(true)}>
        <ArrowDownToLine />
        Export summary
      </button>
      {confirm && (
        <Confirmation
          title="Download a local summary?"
          button="Download JSON"
          onCancel={() => setConfirm(false)}
          onConfirm={download}
        >
          <p>
            This unencrypted file includes counts and timestamps for {data.profile.name}.
            Identifiers, broker names and case details are excluded. Store it privately.
          </p>
        </Confirmation>
      )}
    </>
  );
}
function Coverage() {
  const { data } = useHousehold();
  const all = data.brokers.filter((b) => b.tier !== "Synthetic");
  return (
    <Panel title="Broker coverage">
      <p>Catalog entries are research leads. The figures below exclude synthetic integrations.</p>
      <Facts
        items={[
          ["Cataloged", all.length],
          ["Researched", all.filter((b) => b.researched).length],
          ["Validated contacts", all.filter((b) => b.contact_validated).length],
          ["Discoverable", all.filter((b) => b.discoverable).length],
          ["Automated removal", all.filter((b) => b.automated).length],
          ["Assisted removal", all.filter((b) => b.assisted).length],
          ["Independently verifiable", all.filter((b) => b.verifiable).length],
          ["Operationally tested", all.filter((b) => b.tested).length],
        ]}
      />
    </Panel>
  );
}
export function Reports() {
  const [days, setDays] = useState(30);
  const { data, change, busy } = useHousehold();
  return (
    <>
      <PageTitle title="Reports" sub="Review changes in exposure and the limits of verification.">
        {data.profile.owner && (
          <>
            <SummaryExport />
            <button
              className="primary"
              disabled={busy || profileBlocked(data)}
              onClick={() =>
                void change(
                  "report",
                  { profile_id: data.profile.id, days },
                  { success: "Snapshot saved." },
                )
              }
            >
              <FilePlus2 />
              Save snapshot
            </button>
          </>
        )}
      </PageTitle>
      {data.profile.owner && <PeriodReport days={days} onDays={setDays} />}
      <div className="charts">
        <Trend />
        <Verification />
      </div>
      <Panel title="Verification quality">
        <p>
          Verified absence requires separate public checks. A broker statement, restricted result or
          failed integration cannot establish it. Other cases include potential matches and
          incomplete checks.
        </p>
        <Facts
          items={[
            ["Active exposures", data.overview.active],
            ["Verified absent", data.overview.verified],
            ["Limited verification", data.overview.limited],
            ["Reappeared", data.overview.reappeared],
            ["Total cases", data.overview.total],
          ]}
        />
      </Panel>
      {data.profile.owner && (
        <Panel title="Report history">
          <PageList
            items={data.reports.map((r, i) => ({ ...r, i }))}
            empty="No snapshots saved."
            render={(r) => (
              <Row
                key={r.i}
                title={timestamp(r.at) + (r.days ? " · " + r.days + " days" : "")}
                detail={
                  r.active +
                  " active · " +
                  r.verified +
                  " verified absent · " +
                  r.limited +
                  " limited · " +
                  r.reappeared +
                  " reappeared"
                }
                end={<Pill status="gray">{quantity(r.total, "case")}</Pill>}
              />
            )}
          />
        </Panel>
      )}
      <Coverage />
      {data.profile.owner && (
        <>
          <Comparison />
          <Imports />
        </>
      )}
    </>
  );
}
