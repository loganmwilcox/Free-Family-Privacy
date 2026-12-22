import { useEffect, useState } from "react";
import { problem, profileBlocked, request, timestamp, title, useHousehold } from "./api";
import type { Case, Profile, State } from "./contracts";
import { Check, Choice, Confirmation, Facts, Note } from "./ui";

type Plan = {
  known: string[];
  variants: { terms: string[]; kinds: string[] }[];
  truncated: boolean;
};

type Assessment = NonNullable<Case["assessment"]> & {
  candidates?: { url: string; signals: string[] }[];
};

const explanations: Record<string, string> = {
  candidate: "Matching details found. Check each listing yourself before recording a finding.",
  possible_return:
    "This file may show a return. Check the source now, since the file could predate your last search.",
  empty_export: "The file lists no results. A fresh public search is still needed.",
  ambiguous: "The details don’t establish a match. Check the record and your discovery settings.",
  technical_failure:
    "The file could not be read safely. Check the format, listing domain and row count.",
};

function ListingImport({ bid, seen }: { bid: string; seen?: Assessment }) {
  const { data, change, busy } = useHousehold();
  const [reading, setReading] = useState(false);
  const [error, setError] = useState("");
  const [authorized, setAuthorized] = useState(false);
  const blocked = profileBlocked(data, bid);
  return (
    <>
      <details className="operations">
        <summary>Compare a saved listing file</summary>
        <form
          className="stack"
          onSubmit={async (event) => {
            event.preventDefault();
            const form = event.currentTarget;
            const file = new FormData(form).get("listings");
            if (!(file instanceof File) || blocked || !authorized) return;
            setReading(true);
            setError("");
            try {
              if (!/\.(csv|json|jsonld)$/i.test(file.name) || file.size > 65536 || !file.size)
                throw Error();
              const evidence = new TextDecoder("utf-8", { fatal: true }).decode(
                await file.arrayBuffer(),
              );
              if (!form.isConnected) return;
              const result = await change("discovery/import", {
                profile_id: data.profile.id,
                policy_version: data.profile.policy_version,
                broker_id: bid,
                format: /\.csv$/i.test(file.name) ? "csv" : "jsonld",
                authorized,
                evidence,
              });
              if (result) {
                form.reset();
                setAuthorized(false);
              }
            } catch {
              setError("Choose a UTF-8 CSV or JSON-LD file up to 64 KB.");
            } finally {
              setReading(false);
            }
          }}
        >
          <p>
            Compare up to 20 listings from this site against your approved details. Your household
            server keeps matching references and the assessment. The file is discarded. No site is
            visited and no request is sent.
          </p>
          <p>
            Use a CSV with name and URL columns, or a schema.org Person or ItemList in JSON-LD.
            Include an email and another matching detail, or a phone and birth year. Leave out
            secrets, tracking links and other people’s details.
          </p>
          <label>
            Saved listings up to 64 KB
            <input
              name="listings"
              type="file"
              accept=".csv,.json,.jsonld"
              required
              disabled={reading || busy || blocked}
              onChange={() => {
                setAuthorized(false);
                setError("");
              }}
            />
          </label>
          <Check
            required
            checked={authorized}
            disabled={reading || busy || blocked}
            onChange={(e) => setAuthorized(e.target.checked)}
          >
            I have permission to compare this file with my own profile.
          </Check>
          {error && <p role="alert">{error}</p>}
          <button disabled={reading || busy || blocked || !authorized}>Compare listings</button>
        </form>
      </details>
      {seen?.method.startsWith("offline_") && !blocked && (
        <div role="status" className="inset stack">
          <strong>File comparison · {timestamp(seen.at)}</strong>
          <p>{explanations[seen.outcome]}</p>
          {seen.candidates?.map((lead) => (
            <div key={lead.url}>
              <p className="source">{lead.url}</p>
              <p>{lead.signals.map(title).join(" · ")}</p>
            </div>
          ))}
          <p>Public visibility remains unverified. Review the source before acting.</p>
        </div>
      )}
    </>
  );
}

const matchable = [
  "name",
  "first_name",
  "middle_name",
  "last_name",
  "email",
  "phone",
  "address",
  "city",
  "state",
  "birth_year",
  "birth_date",
];

/** Confirm a listing by pointing at saved details, without typing them again. */
export function ThisIsMe({ bid, url, done }: { bid: string; url?: string; done?: () => void }) {
  const { data, change, busy } = useHousehold();
  const id = data.profile.id;
  const [profile, setProfile] = useState<Profile>();
  const [error, setError] = useState("");
  // The shared state leaves private values out. Fetch them only while this form is open.
  useEffect(() => {
    const controller = new AbortController();
    setProfile(undefined);
    request<State>(
      "state?vault=true&profile_id=" + encodeURIComponent(id),
      undefined,
      undefined,
      controller.signal,
    )
      .then(({ profile: p }) => p.owner && p.id === id && p.vault_loaded && setProfile(p))
      .catch((e) => !controller.signal.aborted && setError(problem(e)));
    return () => controller.abort();
  }, [id]);
  if (error) return <p role="alert">{error}</p>;
  if (!profile) return <p role="status">Opening your details…</p>;
  const fields = profile.identifiers.filter(
    (f) => f.id && f.discover && !f.to_year && matchable.includes(f.kind),
  );
  if (!fields.length)
    return <p>Allow your details for discovery in Family to confirm listings with one tap.</p>;
  return (
    <form
      className="stack"
      autoComplete="off"
      onSubmit={async (e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        const saved = await change(
          "discovery/confirm",
          {
            profile_id: id,
            broker_id: bid,
            policy_version: profile.policy_version,
            url: url ?? String(f.get("url")).trim(),
            shown: f.getAll("shown"),
            checked: f.has("checked"),
          },
          { success: "Listing confirmed. No request was sent." },
        );
        if (saved) done?.();
      }}
    >
      {!url && (
        <label>
          Listing URL
          <input name="url" type="url" required maxLength={1024} placeholder="https://…" />
        </label>
      )}
      <fieldset>
        <legend>Tick only what the page shows</legend>
        {fields.map((f) => (
          <Check
            key={f.id}
            name="shown"
            value={f.id}
            // An agent's lead already matched the name. A name alone never confirms anything.
            defaultChecked={!!url && ["name", "first_name", "last_name"].includes(f.kind)}
          >
            {title(f.kind)} · {f.value}
          </Check>
        ))}
      </fieldset>
      <Check name="checked" required>
        I looked at this page and it is about me, not a relative or namesake.
      </Check>
      <button className="primary" disabled={busy || profileBlocked(data, bid)}>
        This is me
      </button>
    </form>
  );
}

export function AgentLeads({ finding }: { finding: Case }) {
  const seen = finding.assessment as Assessment | undefined;
  if (seen?.method !== "agent_search" || !seen.candidates?.length) return null;
  const bid = finding.broker_id;
  return (
    <div className="stack">
      <strong>Possible listings your agent found · {timestamp(seen.at)}</strong>
      <p>These are only leads. Open each one yourself. Leave it alone if it is someone else.</p>
      {seen.candidates.map((lead) => (
        <details
          className="operations"
          key={lead.url}
          open={seen.candidates?.length === 1 || undefined}
        >
          <summary className="source">{lead.url}</summary>
          <div className="stack">
            <a className="button" href={lead.url} target="_blank" rel="noreferrer">
              Open listing
            </a>
            <ThisIsMe bid={bid} url={lead.url} />
          </div>
        </details>
      ))}
    </div>
  );
}

export function Discovery({ bid, finding }: { bid: string; finding?: Case }) {
  const { data, change, busy, brokerById } = useHousehold();
  const subject = { profile_id: data.profile.id, broker_id: bid };
  const blocked = profileBlocked(data, bid);
  const [plan, setPlan] = useState<Plan>();
  const [frequency, setFrequency] = useState(finding?.monitor ?? "default");
  const [outcome, setOutcome] = useState("");
  const seen = finding?.assessment;
  const pair = finding?.checks;
  return (
    <details
      className="operations"
      onToggle={(e) => {
        if (!e.currentTarget.open) setPlan(undefined);
      }}
    >
      <summary>Discovery and rechecks</summary>
      <div className="stack">
        <Note>
          Search only where allowed. Family Privacy builds a private checklist and schedules
          reminders. It never visits a broker or sends your search terms.
        </Note>
        {brokerById.get(bid)?.local_discovery && (
          <ListingImport
            key={[data.profile.id, data.profile.policy_version, bid].join("-")}
            bid={bid}
            seen={seen}
          />
        )}
        <form
          className="stack"
          onChange={() => setPlan(undefined)}
          onSubmit={async (e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            const options = {
              locations: f.get("locations"),
              aliases: f.has("aliases"),
              historical: f.has("historical"),
              email: f.has("email"),
              phone: f.has("phone"),
            };
            setPlan(
              await change<Plan>("discovery/plan", { ...subject, options }, { refresh: false }),
            );
          }}
        >
          <label>
            Location combinations
            <Choice name="locations" defaultValue="both">
              <option value="both">City and state</option>
              <option value="state">State only</option>
              <option value="city">City only</option>
              <option value="none">No location</option>
            </Choice>
          </label>
          <div className="fields">
            <Check name="aliases" defaultChecked>
              Include aliases
            </Check>
            <Check name="historical" defaultChecked>
              Include former details
            </Check>
            <Check name="phone">Include phone numbers</Check>
            <Check name="email">Include email addresses</Check>
          </div>
          <button disabled={busy || blocked}>Preview private search terms</button>
        </form>
        {plan && !blocked && (
          <div className="inset stack">
            <p>
              Only details enabled for discovery appear here. Type the minimum necessary yourself. A
              search provider can retain your query.
            </p>
            {plan.known.map((url, i) => (
              <p key={i} className="source">
                {url}
              </p>
            ))}
            {plan.variants.map((item, i) => (
              <p key={i}>{item.terms.join(" · ")}</p>
            ))}
            {!plan.variants.length && !plan.known.length && (
              <p>
                No matching terms. Review discovery consent in Family or change the location
                selection.
              </p>
            )}
            {plan.truncated && (
              <p>Showing the first 64 combinations. Narrow the search to see other terms.</p>
            )}
            <button onClick={() => setPlan(undefined)}>Hide terms</button>
          </div>
        )}
        <h3>Monitoring</h3>
        <label>
          Review frequency
          <Choice value={frequency} onChange={(e) => setFrequency(e.target.value)}>
            <option value="default">Use profile schedule</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
            <option value="quarterly">Quarterly</option>
            {finding && <option value="off">Off</option>}
          </Choice>
        </label>
        <button
          disabled={busy || (blocked && frequency !== "off")}
          onClick={() =>
            void change(
              "discovery/watch",
              { ...subject, frequency },
              { success: "Review schedule saved." },
            )
          }
        >
          Save schedule
        </button>
        <h3>Record a check</h3>
        {seen && !seen.method.startsWith("offline_") && (
          <Facts
            items={[
              ["Last check", title(seen.outcome) + " · " + timestamp(seen.at)],
              ["Confidence", title(seen.confidence)],
              ["Method", title(seen.method)],
            ]}
          />
        )}
        <p>
          Use Record finding or Add observation for a visible listing. For absence, check each
          original and run a fresh search within 24 hours. Repeat after seven days. Owner checks
          remain unverified.
        </p>
        {finding?.owner_absent && (
          <Note>
            You found nothing in two complete rounds. This stays unverified. If you see the listing
            again, record it and it will be marked as a return.
          </Note>
        )}
        {pair && (pair.first || pair.checked?.length || pair.fresh) ? (
          <Facts
            items={[
              ["First pair", timestamp(pair.first)],
              ["Second pair", timestamp(pair.second)],
              [
                "Originals this round",
                String(pair.checked?.length || 0) + " of " + finding?.urls.length,
              ],
              ["Fresh search this round", pair.fresh ? "Checked" : "Pending"],
            ]}
          />
        ) : null}
        <form
          className="stack"
          onSubmit={async (e) => {
            e.preventDefault();
            const form = new FormData(e.currentTarget);
            const original = String(form.get("original") || "");
            const reading = {
              method: original ? "original_listing" : "fresh_search",
              original,
              outcome,
              complete: form.has("complete"),
            };
            const result = await change(
              "discovery/check",
              { ...subject, reading, policy_version: data.profile.policy_version },
              { success: "Owner check recorded. No message was sent." },
            );
            if (result) setOutcome("");
          }}
        >
          <label>
            Where you checked
            <Choice name="original">
              <option value="">Fresh public search</option>
              {finding?.urls.map((url, i) => (
                <option key={url} value={url}>
                  Original {i + 1} · {url}
                </option>
              ))}
            </Choice>
          </label>
          <label>
            Check result
            <Choice required value={outcome} onChange={(e) => setOutcome(e.target.value)}>
              <option value="">Choose a result</option>
              <option value="explicit_empty">Clear no-match or listing gone</option>
              <option value="ambiguous">Ambiguous match</option>
              <option value="captcha">CAPTCHA</option>
              <option value="blocked">Access blocked</option>
              <option value="paywall">Payment required</option>
              <option value="login">Login required</option>
              <option value="changed">Site changed</option>
              <option value="empty_response">Blank page</option>
              <option value="timeout">Connection failed</option>
              <option value="parse_failure">Unreadable results</option>
            </Choice>
          </label>
          {outcome === "explicit_empty" && (
            <Check name="complete" required>
              I saw an explicit result after a complete check without errors or restrictions.
            </Check>
          )}
          <button className="primary" disabled={busy || blocked}>
            Save check
          </button>
        </form>
      </div>
    </details>
  );
}

type Crop = { width: number; height: number; gray8: string };
async function readCrop(file: File): Promise<Crop> {
  if (file.size > 1048576 || file.size < 33 || file.type !== "image/png") throw Error();
  const bytes = new DataView(await file.slice(0, 24).arrayBuffer());
  const width = bytes.getUint32(16),
    height = bytes.getUint32(20);
  if (
    bytes.getUint32(0) !== 0x89504e47 ||
    bytes.getUint32(4) !== 0x0d0a1a0a ||
    bytes.getUint32(12) !== 0x49484452 ||
    !width ||
    !height ||
    width > 1024 ||
    height > 1024 ||
    width * height > 160000
  )
    throw Error();
  const image = await createImageBitmap(file);
  try {
    if (image.width !== width || image.height !== height) throw Error();
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d", { alpha: false })!;
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, width, height);
    ctx.drawImage(image, 0, 0);
    const raw = ctx.getImageData(0, 0, width, height).data;
    let pixels = "";
    for (let i = 0; i < raw.length; i += 4)
      pixels += String.fromCharCode(Math.round((raw[i] + raw[i + 1] + raw[i + 2]) / 3));
    return { width, height, gray8: btoa(pixels) };
  } finally {
    image.close();
  }
}

export function Captures({ finding }: { finding: Case }) {
  const { data, busy, change } = useHousehold();
  const [phase, setPhase] = useState("before");
  const [image, setImage] = useState<{ png: string; phase: string }>();
  const [error, setError] = useState("");
  const [remove, setRemove] = useState(false);
  const [processing, setProcessing] = useState(false);
  const blocked = profileBlocked(data, finding.broker_id);
  const path = "discovery/" + finding.id + "/";
  const body = { profile_id: data.profile.id, phase };
  const saved = finding.captures?.[phase];
  return (
    <details
      className="operations"
      onToggle={(e) => {
        if (!e.currentTarget.open) setImage(undefined);
      }}
    >
      <summary>Private screenshots</summary>
      <div className="stack">
        <Note>
          Only where permitted, crop and permanently redact a PNG before adding it. Remove faces,
          names, contact details, codes and bystanders. No automatic redaction. Images expire under
          your evidence policy.
        </Note>
        <label>
          Evidence phase
          <Choice
            disabled={processing || busy}
            value={phase}
            onChange={(e) => {
              setPhase(e.target.value);
              setImage(undefined);
              setError("");
              setRemove(false);
            }}
          >
            <option value="before">Before request</option>
            <option value="after">After request</option>
          </Choice>
        </label>
        {saved ? (
          <>
            <p>Saved {timestamp(saved)}</p>
            <div className="buttons">
              <button
                disabled={busy || blocked}
                onClick={async () => {
                  if (image) {
                    setImage(undefined);
                    return;
                  }
                  const result = await change<{ png: string }>(path + "view", body, {
                    refresh: false,
                  });
                  if (result) setImage({ ...result, phase });
                }}
              >
                {image ? "Hide screenshot" : "View screenshot"}
              </button>
              <button className="danger" disabled={busy} onClick={() => setRemove(true)}>
                Delete screenshot
              </button>
            </div>
            {remove && (
              <Confirmation
                destructive
                title="Delete this screenshot?"
                button="Delete"
                onCancel={() => setRemove(false)}
                onConfirm={async () => {
                  await change(path + "erase", body);
                  setRemove(false);
                  setImage(undefined);
                }}
              >
                Encrypted backups may retain an earlier copy.
              </Confirmation>
            )}
            {!blocked && image?.phase === phase && (
              <img
                className="private-crop"
                alt={title(phase) + " request, owner-redacted evidence"}
                src={"data:image/png;base64," + image.png}
              />
            )}
          </>
        ) : (
          <form
            className="stack"
            key={phase}
            onSubmit={async (e) => {
              e.preventDefault();
              const form = e.currentTarget;
              const file = new FormData(form).get("crop");
              if (!(file instanceof File)) return;
              setError("");
              setProcessing(true);
              try {
                const crop = await readCrop(file);
                if (
                  await change(
                    path + "capture",
                    { ...body, redacted: true, image: crop },
                    { success: "Redacted image encrypted locally." },
                  )
                )
                  form.reset();
              } catch {
                setError("Choose a valid cropped PNG up to 160,000 pixels and 1 MB.");
              } finally {
                setProcessing(false);
              }
            }}
          >
            <label>
              Redacted PNG up to 400 × 400 or equivalent
              <input type="file" accept="image/png" name="crop" required />
            </label>
            <Check required>I have permission and removed all identifying details.</Check>
            {error && <p role="alert">{error}</p>}
            <button disabled={processing || busy || blocked}>Save redacted screenshot</button>
          </form>
        )}
      </div>
    </details>
  );
}
