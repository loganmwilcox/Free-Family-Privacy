import { useState } from "react";
import { timestamp, title, useHousehold } from "./api";
import { VerifyAccount } from "./Invitations";
import { Note } from "./ui";
import type { Visit } from "./WebVisits";

type Result = { site: string; signal: string; previous?: string; review: boolean };
export type Checks = {
  session?: string;
  manifest: string;
  weekly: boolean;
  retry_after: number;
  due?: number;
  destinations: Record<string, string>;
  resources: Record<string, string[]>;
  candidates: string[];
  pending: string[];
  evidence: { observations: Result[]; attempts: unknown[] };
};

function download(checks: Checks) {
  // Only the server's fixed-code projection. No session, timestamps or visit details.
  const data = new Blob([JSON.stringify(checks.evidence, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(data);
  a.download = "route-checks.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

const labels: Record<string, string> = {
  form_observed: "Public form matches",
  page_reached: "Page reached · no form test",
  access_challenge: "Site requested a security check",
  redirect_outside_scope: "Redirect to a different destination",
  refused: "Site refused access",
  review_expired: "Workflow needs a new review",
  renderer_failed: "Isolated browser unavailable",
  connect_failed: "Could not reach the site",
  address_denied: "Network address blocked for safety",
  relay_failed: "Private relay unavailable",
  unchecked: "No result yet",
};

export function Qualification({
  checks,
  visits,
  refresh,
}: {
  checks: Checks;
  visits: Visit[];
  refresh: () => void;
}) {
  const { data, change, busy, brokerName } = useHousehold();
  const [weekly, setWeekly] = useState(false);
  const [selected, setSelected] = useState<{ site: string; url: string; mine: boolean }[]>([]);
  const profile_id = data.profile.id;
  const targets = Object.entries(checks.destinations);
  const options = visits.filter((v) => v.site === v.case && checks.candidates.includes(v.site));
  const review = selected.map((s) => ({ ...s, v: options.find((v) => v.site === s.site) }));
  const complete =
    review.length && review.every((s) => s.v && s.mine && s.url && s.v.details.email);
  async function schedule(action: string) {
    if (
      await change(
        "qualification",
        { profile_id, action, manifest: checks.manifest, weekly },
        { refresh: false },
      )
    ) {
      setSelected([]);
      refresh();
    }
  }
  const pending = checks.pending.length;
  return (
    <section className="stack">
      <h3>Check sites before sending</h3>
      <p>
        Start with a dry run. The app checks {targets.length} public pages, one at a time, and saves
        progress here. Matching forms also trigger checks of the scripts listed below. These sites
        and script hosts see your internet address. No name, listing or email is sent. You can close
        this tab.
      </p>
      <details open={!!pending}>
        <summary>Sites and results</summary>
        <ul className="stack">
          {checks.evidence.observations.map((r) => (
            <li key={r.site} style={{ overflowWrap: "anywhere" }}>
              <strong>{checks.destinations[r.site].replace("https://", "")}</strong> ·{" "}
              {checks.pending.includes(r.site) ? "Scheduled" : labels[r.signal] || title(r.signal)}
              {r.review && " · On hold for review"}
              {checks.resources[r.site]?.length > 0 && (
                <details>
                  <summary>
                    Script checks ·{" "}
                    {Array.from(
                      new Set(checks.resources[r.site].map((url) => new URL(url).hostname)),
                    ).join(", ")}
                  </summary>
                  <ul>
                    {checks.resources[r.site].map((url) => (
                      <li key={url}>{url}</li>
                    ))}
                  </ul>
                </details>
              )}
            </li>
          ))}
        </ul>
      </details>
      {!!pending && (
        <p role="status">
          {targets.length - pending} of {targets.length} checked. Leave the app running on this
          computer.
        </p>
      )}
      {checks.weekly && !pending && <p>Next weekly check · {timestamp(checks.due!)}</p>}
      {!pending && !checks.weekly && (
        <>
          <label>
            <input type="checkbox" checked={weekly} onChange={(e) => setWeekly(e.target.checked)} />{" "}
            Check these public pages weekly for one year
          </label>
          {checks.retry_after > 0 && (
            <p>Try again in {Math.ceil(checks.retry_after / 60)} minutes.</p>
          )}
          <button
            disabled={busy || checks.retry_after > 0}
            onClick={() => void schedule("inspect")}
          >
            Check public pages
          </button>
        </>
      )}
      {checks.session && (
        <button disabled={busy} onClick={() => void schedule("stop")}>
          Stop checks and related pilots
        </button>
      )}
      {checks.evidence.observations.some((r) => r.signal !== "unchecked") && (
        <>
          <p>
            Download only the site names, review codes and pilot outcomes. Sharing this file reveals
            which sites you tried.
          </p>
          <button onClick={() => download(checks)}>Download redacted results</button>
          {!options.length && !pending && (
            <Note>
              No current match for an experimental request. Your email plan can keep working
              independently.
            </Note>
          )}
        </>
      )}
      {!!options.length && (
        <details>
          <summary>Review eligible requests · experimental</summary>
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault();
              if (!complete) return;
              const form = e.currentTarget;
              const fields = new FormData(form);
              const listings = review.map(({ v, url, mine }) => ({
                site: v!.site,
                digest: v!.digest,
                mine,
                details: { ...v!.details, profile_url: url },
              }));
              const result = await change(
                "qualification/commission",
                {
                  profile_id,
                  session: checks.session,
                  listings,
                  verification: { password: fields.get("password"), otp: fields.get("otp") },
                },
                { refresh: false },
              );
              form.reset();
              if (result) {
                setSelected([]);
                refresh();
              }
            }}
          >
            <p>
              Matches expire after 24 hours. Add up to four listings and approve the whole selection
              once.
            </p>
            <Note warning>
              These requests can send real information. Each selected site gets your listing address
              and email once. Only add records you have checked and have not requested before. Check
              your inbox yourself for these two pilots. A sent form does not prove removal.
            </Note>
            {options.map((v) => (
              <div key={v.site}>
                <strong>{brokerName(v.site)}</strong> · {v.start}
                <p>Scripts on these sites can see the form · {v.hosts.join(", ")}</p>
                {v.details.email ? (
                  <>
                    <p>
                      {v.details.first_name} {v.details.last_name} · {v.details.city},{" "}
                      {v.details.state} · {v.details.email}
                    </p>
                    <button
                      type="button"
                      disabled={selected.length >= 4}
                      onClick={() =>
                        setSelected([...selected, { site: v.site, url: "", mine: false }])
                      }
                    >
                      Add {brokerName(v.site)} listing
                    </button>
                  </>
                ) : (
                  <p>
                    In Family, save one first name, last name, city, two-letter state and email.
                    Enable processing, then check again.
                  </p>
                )}
              </div>
            ))}
            {review.map(({ site, url, mine }, i) => (
              <fieldset className="stack" key={i}>
                <legend>
                  {brokerName(site)} · {i + 1}
                </legend>
                <label>
                  Exact public listing URL
                  <input
                    type="url"
                    autoComplete="off"
                    required
                    maxLength={512}
                    value={url}
                    onChange={(e) =>
                      setSelected(
                        selected.map((s, j) =>
                          i === j ? { ...s, url: e.target.value.trim(), mine: false } : s,
                        ),
                      )
                    }
                  />
                </label>
                <label>
                  <input
                    type="checkbox"
                    required
                    checked={mine}
                    onChange={(e) =>
                      setSelected(
                        selected.map((s, j) => (i === j ? { ...s, mine: e.target.checked } : s)),
                      )
                    }
                  />{" "}
                  I checked the name and location. This is my listing and I authorize one request.
                </label>
                <button
                  type="button"
                  onClick={() => setSelected(selected.filter((_, j) => i !== j))}
                >
                  Remove from selection
                </button>
              </fieldset>
            ))}
            {!!selected.length && (
              <>
                <VerifyAccount />
                <button disabled={busy || !complete}>Approve and send selected requests</button>
              </>
            )}
          </form>
        </details>
      )}
    </section>
  );
}
