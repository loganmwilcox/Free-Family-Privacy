import { useId, useMemo, useRef, useState } from "react";
import { ArrowRight, Building2, CircleCheck, Clock, Radio, Scan, ShieldCheck } from "lucide-react";
import { profileBlocked, timestamp, title, useHousehold } from "./api";
import type { Case } from "./contracts";
import { Operations } from "./Progress";
import { AutopilotCard } from "./Autopilot";
import { ActionQueue } from "./Cases";
import { Choice, Empty, PageTitle, Panel, Row, Tile } from "./ui";
import { exposed, queue } from "./work";

const independent = (c: Case) => c.verification === "verified" && c.exposure === "absent";
function bucket(c: Case) {
  if (independent(c)) return 0;
  if (["limited", "unverifiable"].includes(c.verification)) return 2;
  if (exposed(c)) return 1;
  return 3;
}
const categories = ["Verified absent", "Observed", "Limited", "Other"];
const colors = ["var(--chart)", "var(--teal)", "var(--amber)", "var(--neutral)"];

export function Verification() {
  const { data } = useHousehold();
  const total = data.cases.length;
  const counts = categories.map((_, i) => data.cases.filter((c) => bucket(c) === i).length);
  const start = counts.map(
    (_, i) => (counts.slice(0, i).reduce((a, b) => a + b, 0) * 100) / (total || 1),
  );
  return (
    <Panel className="verification" title="Verification">
      {!total ? (
        <Empty>No cases to verify yet.</Empty>
      ) : (
        <div className="ring-panel">
          <div className="ring" aria-hidden="true">
            <svg viewBox="0 0 196 196" role="presentation">
              {counts.map((value, i) => {
                const share = (value * 100) / total;
                const gap = share === 100 ? 0 : Math.min(0.5, share / 4);
                return (
                  value > 0 && (
                    <circle
                      key={i}
                      pathLength="100"
                      cx="98"
                      cy="98"
                      r="81"
                      fill="none"
                      strokeWidth="33"
                      stroke={colors[i]}
                      strokeDasharray={String(share - gap) + " " + String(100 - share + gap)}
                      strokeDashoffset={-start[i]}
                      transform="rotate(-90 98 98)"
                    />
                  )
                );
              })}
            </svg>
            <div>
              <strong>{total}</strong>
              <span>Cases</span>
            </div>
          </div>
          <div className="legend" aria-label="Verification by case">
            {categories.map((category, i) => (
              <div key={category}>
                <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
                  <circle cx="7" cy="7" r="7" fill={colors[i]} />
                </svg>
                <span>{category}</span>
                <b>{counts[i]}</b>
              </div>
            ))}
          </div>
        </div>
      )}
    </Panel>
  );
}

const dateLabel = (at: number) =>
  new Date(at * 1000).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
export function Trend() {
  const { data } = useHousehold();
  const [period, setPeriod] = useState(30);
  const [hover, setHover] = useState<number | null>(null);
  const areaId = useId().replaceAll(":", "");
  const points = data.overview.history.slice(-period);
  const n = points.length;
  const x = (i: number) => (n === 1 ? 300 : (i * 600) / (n - 1));
  const max = Math.max(0, ...points.map((p) => p.active));
  const min = Math.min(max, ...points.map((p) => p.active));
  const step = Math.max(1, Math.ceil((max - min) / 4));
  const high = Math.max(max + step, 5 * step);
  const low = Math.max(0, high - 6 * step);
  const y = (value: number) => (168 * (high - value)) / (high - low);
  const ticks = Array.from(
    { length: Math.round((high - low) / step) + 1 },
    (_, i) => high - i * step,
  );
  const trajectory = points
    .map((p, i) => {
      const v = y(p.active);
      if (!i) return "M" + x(i) + " " + v;
      const previous = y(points[i - 1].active);
      const m = (x(i) + x(i - 1)) / 2;
      return "C" + m + " " + previous + " " + m + " " + v + " " + x(i) + " " + v;
    })
    .join(" ");
  const selected = hover !== null && points[hover] ? hover : null;
  const ref = useRef<SVGSVGElement>(null);
  const labels = Array.from(
    { length: Math.min(n, 7) },
    (_, i) => points[Math.round((i * (n - 1)) / Math.max(1, Math.min(n, 7) - 1))],
  );
  return (
    <Panel
      title="Exposure history"
      className="trend-panel"
      action={
        <Choice
          aria-label="Exposure history period"
          value={period}
          onChange={(e) => {
            setHover(null);
            setPeriod(Number(e.target.value));
          }}
        >
          {[7, 30, 90].map((p) => (
            <option key={p} value={p}>
              Last {p} days
            </option>
          ))}
        </Choice>
      }
    >
      {!n ? (
        <Empty>No retained observations in this period.</Empty>
      ) : (
        <div className="trend">
          <div className="y-axis">
            {ticks.map((v) => (
              <span key={v}>{v}</span>
            ))}
          </div>
          <div className="plot">
            {n > 1 && (
              <input
                type="range"
                aria-label="Daily exposure count"
                aria-valuetext={
                  dateLabel(points[selected ?? n - 1].at) +
                  ", " +
                  points[selected ?? n - 1].active +
                  " active"
                }
                className="chart-keyboard"
                min={0}
                max={n - 1}
                value={selected ?? n - 1}
                onFocus={() => setHover(n - 1)}
                onBlur={() => setHover(null)}
                onChange={(e) => setHover(Number(e.target.value))}
              />
            )}
            <svg
              viewBox="0 0 600 168"
              className="series"
              preserveAspectRatio="none"
              ref={ref}
              role="img"
              aria-label={
                "Daily active exposures, " +
                dateLabel(points[0].at) +
                " to " +
                dateLabel(points[n - 1].at) +
                ", currently " +
                points[n - 1].active
              }
              onPointerMove={(e) => {
                const rect = ref.current!.getBoundingClientRect();
                setHover(
                  Math.max(
                    0,
                    Math.min(n - 1, Math.round(((n - 1) * (e.clientX - rect.left)) / rect.width)),
                  ),
                );
              }}
              onPointerLeave={() => setHover(null)}
            >
              <defs>
                <linearGradient id={areaId} x1="0" x2="0" y1="0" y2="1">
                  <stop offset="0" stopColor="var(--chart)" stopOpacity="0.24" />
                  <stop offset="1" stopColor="var(--chart)" stopOpacity="0.045" />
                </linearGradient>
              </defs>
              {ticks.map((t) => (
                <line
                  key={t}
                  x1="0"
                  y1={y(t)}
                  x2="600"
                  y2={y(t)}
                  stroke="var(--line)"
                  strokeDasharray="6 4"
                  vectorEffect="non-scaling-stroke"
                />
              ))}
              {n > 1 && (
                <>
                  <path d={trajectory + " L600 168 L0 168 Z"} fill={"url(#" + areaId + ")"} />
                  <path
                    d={trajectory}
                    fill="none"
                    stroke="var(--chart)"
                    strokeWidth="3"
                    vectorEffect="non-scaling-stroke"
                  />
                </>
              )}
              {selected !== null && (
                <line
                  x1={x(selected)}
                  y1="0"
                  x2={x(selected)}
                  y2="168"
                  stroke="var(--chart)"
                  strokeDasharray="4 3"
                  strokeOpacity=".6"
                />
              )}
              {(selected !== null || n === 1) && (
                <circle
                  cx={x(selected ?? 0)}
                  cy={y(points[selected ?? 0].active)}
                  r="5"
                  fill="var(--chart)"
                  stroke="var(--surface)"
                  strokeWidth="2"
                />
              )}
            </svg>
            {selected !== null && (
              <div className="tooltip">
                {dateLabel(points[selected].at)} · {points[selected].active} active
              </div>
            )}
            <div className="x-axis">
              {labels.map((p) => (
                <span key={p.at}>{dateLabel(p.at)}</span>
              ))}
            </div>
          </div>
        </div>
      )}
    </Panel>
  );
}

function MetricStrip() {
  const { data, go } = useHousehold();
  const pilot = data.autopilot;
  if (!data.demo && pilot?.approved) {
    const contacted =
      pilot.counts.total - pilot.counts.queued - pilot.counts.skipped - pilot.counts.undelivered;
    const realMetrics = [
      {
        name: "Requests in progress or settled",
        icon: Radio,
        color: "blue",
        count: contacted,
        page: "Autopilot",
      },
      {
        name: "Settled",
        icon: ShieldCheck,
        color: "green",
        count: pilot.counts.settled,
        page: "Autopilot",
      },
      {
        name: "Need your action",
        icon: Clock,
        color: "gold",
        count: pilot.counts.review,
        page: "Autopilot",
      },
      {
        name: "Quick opt-outs done",
        icon: Building2,
        color: "violet",
        count: pilot.guided_done,
        page: "Autopilot",
      },
    ] as const;
    return (
      <section className="metrics" aria-label="Privacy summary">
        {realMetrics.map((m) => (
          <button type="button" key={m.name} onClick={() => go(m.page)}>
            <span>
              <Tile icon={m.icon} color={m.color} />
              {m.name}
            </span>
            <strong>{m.count.toLocaleString()}</strong>
          </button>
        ))}
      </section>
    );
  }
  const metrics = [
    {
      name: "Active exposures",
      icon: Radio,
      color: "red",
      count: data.cases.filter(exposed).length,
      page: "Exposures",
    },
    {
      name: "Verified absent",
      icon: ShieldCheck,
      color: "green",
      count: data.cases.filter(independent).length,
      page: "Removals",
    },
    {
      name: "Pending actions",
      icon: Clock,
      color: "gold",
      count: queue(data).length,
      page: "Action Center",
    },
    {
      name: "Brokers cataloged",
      icon: Building2,
      color: "violet",
      count: data.brokers.filter((b) => b.tier !== "Synthetic").length,
      page: "Brokers",
    },
  ] as const;
  return (
    <section className="metrics" aria-label="Privacy summary">
      {metrics.map((m) => (
        <button type="button" key={m.name} onClick={() => go(m.page)}>
          <span>
            <Tile icon={m.icon} color={m.color} />
            {m.name}
          </span>
          <strong>{m.count.toLocaleString()}</strong>
        </button>
      ))}
    </section>
  );
}
export function Recent() {
  const { data, go } = useHousehold();
  return (
    <Panel
      title="Recent activity"
      action={
        <button className="link" onClick={() => go("Monitoring")}>
          Monitoring <ArrowRight size={17} />
        </button>
      }
    >
      {data.activity.length > 0 ? (
        <div className="rows">
          {data.activity.slice(0, 5).map((a, i) => (
            <Row key={i} title={title(a.event)} detail={timestamp(a.at)} />
          ))}
        </div>
      ) : (
        <Empty>No activity yet.</Empty>
      )}
    </Panel>
  );
}

export function Overview() {
  const { data, busy, change, go } = useHousehold();
  const last = useMemo(() => {
    const latest = data.activity.find(
      (a) => a.event === "discovery.completed" || a.event.includes("scan"),
    );
    const times = data.jobs
      .filter((j) => j.kind === "discovery" || j.kind === "scan")
      .map((j) => j.last_run || 0);
    const scans = data.cases
      .filter((c) => c.broker_id.startsWith("demo-"))
      .map((c) => c.last_valid_at || 0);
    return Math.max(latest?.at || 0, ...times, ...scans);
  }, [data]);
  const date = new Date(last * 1000);
  const lastText =
    date.toDateString() === new Date().toDateString()
      ? "today at " + date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })
      : timestamp(last);
  return (
    <>
      <PageTitle
        title="Overview"
        sub={
          last ? (
            <>
              <CircleCheck className="positive" size={18} />
              <span className="wide">Last scan {lastText}</span>
              <span className="narrow">
                Last scan {date.toLocaleDateString(undefined, { month: "short", day: "numeric" })}
              </span>
            </>
          ) : data.demo ? (
            <>No recent scans</>
          ) : (
            <>Your privacy at a glance</>
          )
        }
      >
        {data.profile.owner &&
          (!data.profile.authorized || data.profile.suspended ? (
            <button className="primary" onClick={() => go("Family")}>
              Review consent
            </button>
          ) : !data.demo ? (
            <button className="primary" onClick={() => go("Autopilot")}>
              Open Autopilot
            </button>
          ) : (
            <button
              className="primary run"
              disabled={busy || profileBlocked(data)}
              onClick={() =>
                void change(
                  "scan",
                  { profile_id: data.profile.id },
                  {
                    success: "Synthetic scan complete.",
                  },
                )
              }
            >
              <Scan />
              Run scan
            </button>
          ))}
      </PageTitle>
      <AutopilotCard />
      {!data.demo && data.autopilot?.approved && <MetricStrip />}
      <Operations />
      <div className="charts">
        <Trend />
        <Verification />
      </div>
      <ActionQueue compact />
      <Recent />
    </>
  );
}
