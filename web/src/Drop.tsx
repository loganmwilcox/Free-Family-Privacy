import { useState } from "react";
import { ExternalLink, Landmark } from "lucide-react";
import { problem, request, useHousehold } from "./api";
import type { AutopilotState } from "./contracts";
import { Check, Choice, ErrorNotice, Modal, Note, Tile } from "./ui";

type Filing = NonNullable<AutopilotState["drop"]>;
type Details = Filing & { reference: string; brokers: string[] };
type Draft = { body: string; regulator_url: string };

export function Drop({ pilot, reload }: { pilot: AutopilotState; reload: () => Promise<void> }) {
  const { data, change, busy } = useHousehold();
  const { drop, california } = pilot;
  const pid = data.profile.id;
  const [open, setOpen] = useState<"record" | "remove" | "draft">();
  const [details, setDetails] = useState<Details>();
  const [draft, setDraft] = useState<Draft>();
  const [error, setError] = useState("");
  const active = data.profile.authorized && !data.profile.suspended && !data.stopped;
  const close = () => {
    setOpen(undefined);
    setDetails(undefined);
    setDraft(undefined);
    setError("");
  };
  async function show(action: "record" | "draft") {
    setError("");
    if (drop) {
      try {
        const current = await request<Details | null>("drop?profile_id=" + encodeURIComponent(pid));
        if (!current || current.revision !== drop.revision) {
          await reload();
          setError("This filing changed. Review the new details.");
          return;
        }
        setDetails(current);
      } catch (e) {
        setError(problem(e));
        return;
      }
    }
    setOpen(action);
  }
  async function save(path: string, body: object) {
    if (
      await change(
        path,
        { profile_id: pid, revision: drop?.revision, ...body },
        { success: path === "drop" ? "Filing saved locally." : "Local filing removed." },
      )
    ) {
      close();
      await reload();
    }
  }
  return (
    <section className={california || drop ? "drop highlight" : "drop"}>
      <Tile icon={Landmark} color="violet" />
      <div className="stack">
        <div>
          <h2>
            {drop
              ? "California DROP"
              : california
                ? "Start with California DROP"
                : "Live in California?"}
          </h2>
          {drop ? (
            <>
              <p>
                Filed {drop.filed_on} · Check status {drop.check_45} · Review listings{" "}
                {drop.verify_90}
              </p>
              <p>
                These 45- and 90-day reminders are for your own checks. Only independent evidence
                can verify removal.
              </p>
              <p>
                {pilot.plan?.skip_drop_filed
                  ? "Your last approval excluded registered email contacts. If the filing changed, review the plan again."
                  : "To skip registered contacts, choose California in a recurring mail plan, select the DROP option and approve the revised list. Saving a date alone leaves existing mail unchanged."}
              </p>
            </>
          ) : (
            <p>
              California residents can request deletion from registered data brokers for free. File
              on the state website, then record the date here for reminders.
            </p>
          )}
        </div>
        <ErrorNotice text={error} />
        <div className="buttons">
          <a
            className="button"
            href="https://privacy.ca.gov/drop/"
            target="_blank"
            rel="noreferrer"
          >
            Open DROP <ExternalLink size={16} />
          </a>
          {!data.demo && active && (
            <button disabled={busy} onClick={() => void show("record")}>
              {drop ? "Review filing" : "Record filing"}
            </button>
          )}
          {active && drop?.can_review && (
            <button disabled={busy} onClick={() => void show("draft")}>
              Draft a complaint
            </button>
          )}
          {drop && (
            <button className="negative" disabled={busy} onClick={() => setOpen("remove")}>
              Remove record
            </button>
          )}
        </div>
      </div>
      {open === "record" && (
        <Modal title="Record a DROP filing" onClose={close}>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              const form = new FormData(event.currentTarget);
              void save("drop", {
                filed_on: form.get("filed_on"),
                reference: form.get("reference"),
                confirmed_ca_filing: form.has("confirm"),
              });
            }}
          >
            <p>
              The date and optional reference stay encrypted here. This app never submits a filing
              or checks its status online.
            </p>
            <label>
              Filing date
              <input
                type="date"
                name="filed_on"
                required
                min="2026-01-01"
                defaultValue={details?.filed_on}
              />
            </label>
            <label>
              Confirmation reference (optional)
              <input
                name="reference"
                autoComplete="off"
                spellCheck={false}
                maxLength={64}
                defaultValue={details?.reference}
              />
            </label>
            <p>
              Use only letters, numbers, dots, dashes or underscores. Leave out passwords, access
              codes and government ID numbers.
            </p>
            <Check name="confirm" required>
              I am a California resident and submitted this DROP request for myself.
            </Check>
            {drop && pilot.plan?.skip_drop_filed && (
              <Note warning>
                Changing this record puts your mail plan on hold until you approve it again.
              </Note>
            )}
            <button className="primary" disabled={busy}>
              Save filing
            </button>
          </form>
        </Modal>
      )}
      {open === "remove" && (
        <Modal title="Remove this DROP record?" onClose={close}>
          <p>
            This clears the local filing and both reminders. Your request with California stays in
            place. A mail plan using this filing will require new approval.
          </p>
          <button className="danger" disabled={busy} onClick={() => void save("drop/remove", {})}>
            Remove local record
          </button>
        </Modal>
      )}
      {open === "draft" && details && (
        <Modal title="Request a review from California" onClose={close}>
          {draft ? (
            <>
              <p>Complete the placeholders and review the facts. Nothing has been sent.</p>
              <pre className="letter" tabIndex={0}>
                {draft.body}
              </pre>
              <a className="button" href={draft.regulator_url} target="_blank" rel="noreferrer">
                Open complaint form <ExternalLink size={16} />
              </a>
            </>
          ) : (
            <form
              className="stack"
              onSubmit={async (event) => {
                event.preventDefault();
                const form = new FormData(event.currentTarget);
                const result = await change<Draft>(
                  "drop/complaint",
                  {
                    profile_id: pid,
                    revision: details.revision,
                    broker_id: form.get("broker"),
                    still_visible: form.has("visible"),
                  },
                  { refresh: false },
                );
                if (result) setDraft(result);
              }}
            >
              <p>
                Check the official status first. A listing after 90 days does not establish a legal
                violation.
              </p>
              <label>
                Registered broker
                <Choice name="broker" defaultValue="" required>
                  <option disabled value="">
                    Select a broker
                  </option>
                  {data.brokers
                    .filter((b) => details.brokers.includes(b.id))
                    .map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.name} · {b.domains[0]}
                      </option>
                    ))}
                </Choice>
              </label>
              <Check required name="visible">
                I checked again and my own public listing is still visible.
              </Check>
              <button disabled={busy} className="primary">
                Prepare draft
              </button>
            </form>
          )}
        </Modal>
      )}
    </section>
  );
}
