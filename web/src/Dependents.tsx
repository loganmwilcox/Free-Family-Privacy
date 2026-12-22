import { useEffect, useState } from "react";
import { Eye, EyeOff, ShieldCheck, UserPlus } from "lucide-react";
import { problem, profileBlocked, request, timestamp, title, useHousehold } from "./api";
import {
  BrokerSelect,
  Check,
  Choice,
  Confirmation,
  Modal,
  Note,
  PageList,
  Panel,
  Pill,
  Row,
} from "./ui";

type Observation = {
  requested_at?: number;
  id: string;
  broker_id: string;
  at: number;
  state: "review" | "held" | "manual_only" | "unverified" | "unknown" | "dismissed" | "restricted";
};
type Entry = {
  id: string;
  label: string;
  age_band: "child" | "teen" | "adult";
  relationship: string;
  expires: number;
  review_removal: boolean;
  observations: Observation[];
};
type Records = { entries: Entry[]; labels: string[]; year: number };
type Dialog =
  | { action: "add" }
  | { action: "revoke" | "observe"; id: string }
  | { action: "review" | "draft"; id: string; observation: string };

const outcomes = {
  review: "Needs your review",
  held: "On hold",
  restricted: "On hold · provider restricted or outside local review coverage",
  manual_only: "Guardian review recorded · manual only",
  unverified: "Not seen · unverified",
  unknown: "Unknown",
  dismissed: "Dismissed",
};

export function Dependents() {
  const { data, busy, change } = useHousehold();
  const [open, setOpen] = useState(false);
  const [records, setRecords] = useState<Records>();
  const [dialog, setDialog] = useState<Dialog>();
  const [error, setError] = useState("");
  const profile = data.profile;
  const blocked = profileBlocked(data);

  // Keep this response out of profile state. The owner session check also refreshes
  // the panel every minute and on tab focus, so revocation in another tab takes effect.
  useEffect(() => {
    if (!open || !profile.owner) return;
    const controller = new AbortController();
    const signal = controller.signal;
    void request<Records>(
      "dependents?profile_id=" + encodeURIComponent(profile.id),
      undefined,
      undefined,
      signal,
    )
      .then((result) => {
        if (!signal.aborted) {
          setRecords(result);
          setError("");
        }
      })
      .catch((e) => {
        if (!signal.aborted) {
          setRecords(undefined);
          setDialog(undefined);
          setError(problem(e));
        }
      });
    return () => controller.abort();
  }, [data, open]);

  if (!profile.owner) return null;
  const selected =
    dialog && dialog.action !== "add"
      ? records?.entries.find((e) => e.id === dialog.id)
      : undefined;
  const concern =
    dialog?.action === "review"
      ? selected?.observations.find((o) => o.id === dialog.observation && o.state === "review")
      : undefined;
  const listing =
    dialog?.action === "draft" && selected
      ? selected.observations.find((o) => o.id === dialog.observation && canDraft(selected, o))
      : undefined;
  const close = () => setDialog(undefined);
  const labels =
    records?.labels.filter((label) => !records.entries.some((e) => e.label === label)) || [];

  async function save(path: string, fields: object, success: string) {
    if (await change("dependents" + path, { profile_id: profile.id, ...fields }, { success })) {
      close();
      setRecords(undefined);
    }
  }

  return (
    <Panel
      title="Dependent protection"
      action={
        <button
          aria-expanded={open}
          onClick={() => {
            setOpen(!open);
            setRecords(undefined);
            setError("");
            close();
          }}
        >
          {open ? <EyeOff size={16} /> : <Eye size={16} />}
          {open ? "Hide dependent records" : "Open dependent records"}
        </button>
      }
    >
      <p>
        Keep a private record of a listing you already know about. Only you can review it. Nothing
        goes to brokers, other household members, AI or browser tools.
      </p>
      {open &&
        (error ? (
          <Note warning>{error}</Note>
        ) : !records ? (
          <p role="status">Opening private records…</p>
        ) : (
          <>
            {blocked && (
              <Note warning>
                Processing is paused or consent is missing. You can still revoke authority.
              </Note>
            )}
            {!records.entries.length && <p>No active enrollments.</p>}
            {records.entries.map((entry) => (
              <div className="inset stack" key={entry.id}>
                <div className="panel-title">
                  <h3>
                    <ShieldCheck size={18} />
                    {entry.label}
                  </h3>
                  <Pill status="limited">
                    {entry.review_removal ? "Local eligibility review" : "Observation only"}
                  </Pill>
                </div>
                <p>
                  {title(entry.age_band)} · {title(entry.relationship)} · Ends{" "}
                  {timestamp(entry.expires)}
                </p>
                {entry.observations.length > 0 && (
                  <Findings
                    entry={entry}
                    draft={(o) => setDialog({ action: "draft", id: entry.id, observation: o.id })}
                    review={(o) => setDialog({ action: "review", id: entry.id, observation: o.id })}
                  />
                )}
                <div className="buttons">
                  <button
                    disabled={busy || blocked}
                    onClick={() => setDialog({ action: "observe", id: entry.id })}
                  >
                    Record observation
                  </button>
                  <button
                    className="negative"
                    disabled={busy}
                    onClick={() => setDialog({ action: "revoke", id: entry.id })}
                  >
                    Revoke authority
                  </button>
                </div>
              </div>
            ))}
            {labels.length > 0 && (
              <div className="buttons">
                <button disabled={busy || blocked} onClick={() => setDialog({ action: "add" })}>
                  <UserPlus size={16} /> Add dependent
                </button>
              </div>
            )}
            {dialog?.action === "add" && (
              <Enroll labels={labels} year={records.year} close={close} save={save} />
            )}
            {selected && dialog?.action === "observe" && (
              <Observe entry={selected} close={close} save={save} />
            )}
            {selected && listing && !profileBlocked(data, listing.broker_id) && (
              <GuardianDraft entry={selected} observation={listing} close={close} save={save} />
            )}
            {selected && concern && (
              <Review entry={selected} observation={concern} close={close} save={save} />
            )}
            {selected && dialog?.action === "revoke" && (
              <Confirmation
                title={"End authority for " + selected.label + "?"}
                button="Revoke and erase"
                destructive
                onCancel={close}
                onConfirm={() =>
                  void save(
                    "/revoke",
                    { dependent_id: selected.id },
                    "Authority revoked and local records erased.",
                  )
                }
              >
                <p>
                  This permanently removes the enrollment, observations and reminders. You cannot
                  undo this.
                </p>
              </Confirmation>
            )}
          </>
        ))}
    </Panel>
  );
}

function canDraft(entry: Entry, item: Observation) {
  return (
    entry.age_band !== "adult" &&
    item.state === "manual_only" &&
    !item.requested_at &&
    entry.observations.filter((o) => o.broker_id === item.broker_id).at(-1)?.id === item.id
  );
}

function Findings({
  entry,
  review,
  draft,
}: {
  entry: Entry;
  review: (item: Observation) => void;
  draft: (item: Observation) => void;
}) {
  const { data, brokerName, busy } = useHousehold();
  return (
    <PageList
      limit={5}
      items={[...entry.observations]
        .reverse()
        .sort((a, b) => Number(b.state === "review") - Number(a.state === "review"))}
      render={(o) => (
        <Row
          key={o.id}
          title={brokerName(o.broker_id)}
          detail={
            <>
              {timestamp(o.at)} · <span>{outcomes[o.state]}</span>
              {o.requested_at && (
                <span className="block">
                  You reported a manual request on {timestamp(o.requested_at)}. Outcome unknown.
                </span>
              )}
            </>
          }
          end={
            canDraft(entry, o) ? (
              <button disabled={busy || profileBlocked(data, o.broker_id)} onClick={() => draft(o)}>
                Guardian draft
              </button>
            ) : (
              o.state === "review" && (
                <button
                  disabled={busy || profileBlocked(data, o.broker_id)}
                  onClick={() => review(o)}
                >
                  Review concern
                </button>
              )
            )
          }
        />
      )}
    />
  );
}

type FormActions = {
  close: () => void;
  save: (path: string, fields: object, success: string) => Promise<void>;
};

function Enroll({ labels, year, close, save }: FormActions & { labels: string[]; year: number }) {
  const { data, busy } = useHousehold();
  const [relationship, setRelationship] = useState("");
  const [birthYear, setBirthYear] = useState("");
  const adult = relationship === "adult_guardian";
  const needsAgreement = adult || (birthYear.length === 4 && year - Number(birthYear) >= 13);
  return (
    <Modal title="Add dependent" onClose={close}>
      <Note>
        {data.demo && "Use invented details only. "}
        Choose a label instead of a name. Records expire automatically and are excluded from app
        backups. Never put a dependent's details in your own profile.
      </Note>
      <form
        className="stack"
        autoComplete="off"
        onSubmit={(e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          void save(
            "",
            {
              label: form.get("label"),
              relationship,
              birth_year: adult ? null : Number(birthYear),
              days: Number(form.get("days")),
              authority_confirmed: form.has("authority"),
              agreement: form.has("agreement"),
              review_removal: form.has("review"),
              verification: data.demo
                ? undefined
                : { password: form.get("password"), otp: form.get("otp") },
            },
            "Local enrollment saved. No information was sent.",
          );
        }}
      >
        <div className="fields">
          <label>
            Local label
            <Choice name="label" required defaultValue="">
              <option value="" disabled>
                Choose a label
              </option>
              {labels.map((label) => (
                <option key={label}>{label}</option>
              ))}
            </Choice>
          </label>
          <label>
            Your relationship
            <Choice required value={relationship} onChange={(e) => setRelationship(e.target.value)}>
              <option value="" disabled>
                Choose a role
              </option>
              <option value="parent">Parent</option>
              <option value="legal_guardian">Child's legal guardian</option>
              <option value="adult_guardian">Adult's legal guardian</option>
            </Choice>
          </label>
          {!adult && (
            <label>
              Birth year
              <input
                type="number"
                inputMode="numeric"
                min={year - 17}
                max={year}
                required
                value={birthYear}
                onChange={(e) => setBirthYear(e.target.value)}
              />
            </label>
          )}
          <label>
            Duration in days
            <input
              name="days"
              type="number"
              inputMode="numeric"
              min={1}
              max={90}
              defaultValue={30}
              required
            />
          </label>
        </div>
        {!adult && (
          <p>
            We use the year once to set age limits. Enrollment ends by the year they turn 13 or 18.
            Teens must agree to a new enrollment. Adults can open their own account.
          </p>
        )}
        <Check required name="authority">
          I have verified my legal authority for this period and authorize local recordkeeping. I
          will revoke access if my authority ends.
        </Check>
        {needsAgreement && (
          <Check name="agreement" required>
            The dependent understands this review and agrees to it.
          </Check>
        )}
        <Check name="review">
          Allow local removal eligibility reviews for individual concerns. No requests can be sent.
        </Check>
        {!data.demo && (
          <>
            <p>
              Confirm your account with a fresh code. The app cannot verify your legal authority.
            </p>
            <div className="fields">
              <label>
                Current password
                <input
                  name="password"
                  required
                  type="password"
                  maxLength={256}
                  autoComplete="current-password"
                />
              </label>
              <label>
                Authenticator code
                <input
                  name="otp"
                  required
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  maxLength={6}
                  autoComplete="one-time-code"
                />
              </label>
            </div>
          </>
        )}
        <button className="primary" disabled={busy || profileBlocked(data)}>
          Enroll locally
        </button>
      </form>
    </Modal>
  );
}

function Observe({ entry, close, save }: FormActions & { entry: Entry }) {
  const { data, busy } = useHousehold();
  const [broker, setBroker] = useState("");
  return (
    <Modal title="Record observation" subtitle={entry.label} onClose={close}>
      <p>
        Use only information you already have permission to review. The app will not search the site
        or contact the broker.
      </p>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          void save(
            "/observe",
            { dependent_id: entry.id, broker_id: broker, outcome: form.get("outcome") },
            "Private observation recorded.",
          );
        }}
      >
        <BrokerSelect required value={broker} onChange={setBroker} />
        <label>
          What you observed
          <Choice name="outcome" required defaultValue="">
            <option value="" disabled>
              Choose a result
            </option>
            <option value="possible">Possible listing</option>
            <option value="unknown">Blocked or inconclusive</option>
            <option value="not_seen">No listing seen · unverified</option>
          </Choice>
        </label>
        {data.paused_brokers.includes(broker) && <Note warning>This broker is paused.</Note>}
        <button className="primary" disabled={busy || profileBlocked(data, broker)}>
          Save observation
        </button>
      </form>
    </Modal>
  );
}

function Review({
  entry,
  observation,
  close,
  save,
}: FormActions & { entry: Entry; observation: Observation }) {
  const { data, busy, brokerName } = useHousehold();
  const [decision, setDecision] = useState("hold");
  return (
    <Modal
      title="Review concern"
      subtitle={entry.label + " · " + brokerName(observation.broker_id)}
      onClose={close}
    >
      <Note warning>
        Check the provider's current age rules and your authority independently. A shared name or
        contact alone cannot confirm a match. Never upload proof here.
      </Note>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          void save(
            "/review",
            {
              dependent_id: entry.id,
              broker_id: observation.broker_id,
              observation_id: observation.id,
              decision,
              corroborated: form.has("corroborated"),
              provider_accepts_guardian: form.has("provider"),
              authority_checked: form.has("authority"),
              eligibility_checked: form.has("eligibility"),
            },
            "Review recorded. Nothing was sent.",
          );
        }}
      >
        <label>
          Decision
          <Choice value={decision} onChange={(e) => setDecision(e.target.value)}>
            <option value="hold">Hold · uncertain or unsupported</option>
            <option value="dismiss">Dismiss incorrect match</option>
            {entry.review_removal && (
              <option value="assess">Check removal eligibility locally</option>
            )}
          </Choice>
        </label>
        {decision === "assess" && (
          <>
            <Check name="corroborated">Independent evidence supports this match.</Check>
            <Check name="provider">
              This provider accepts requests from guardians for this age group.
            </Check>
            <Check name="authority">
              I verified my authority and the provider's proof requirements.
            </Check>
            <Check name="eligibility">I confirmed eligibility under the applicable rules.</Check>
            <p>
              Any unchecked item puts this concern on hold. We also hold restricted or unresearched
              sites and services outside public people search. Your assessment cannot authorize a
              request.
            </p>
          </>
        )}
        <button className="primary" disabled={busy || profileBlocked(data, observation.broker_id)}>
          Save review
        </button>
      </form>
    </Modal>
  );
}

function GuardianDraft({
  entry,
  observation,
  close,
  save,
}: FormActions & { entry: Entry; observation: Observation }) {
  const { data, brokerName, busy, change } = useHousehold();
  const [draft, setDraft] = useState("");
  const target = {
    dependent_id: entry.id,
    broker_id: observation.broker_id,
    observation_id: observation.id,
  };
  return (
    <Modal title={"Guardian draft · " + brokerName(observation.broker_id)} onClose={close}>
      {draft ? (
        <div className="stack">
          <p>
            Use only the provider’s official process. Add the exact listing reference there. Keep
            the child’s other details out of the request.
          </p>
          <pre tabIndex={0} className="letter">
            {draft}
          </pre>
          <form
            className="stack"
            onSubmit={(event) => {
              event.preventDefault();
              void save(
                "/draft",
                { ...target, action: "record_sent", confirmed_listing: true, sent_manually: true },
                "Manual request recorded. Outcome unknown.",
              );
            }}
          >
            <Check required>I sent this request myself outside Family Privacy.</Check>
            <button disabled={busy}>Record manual request</button>
          </form>
        </div>
      ) : (
        <form
          className="stack"
          onSubmit={async (event) => {
            event.preventDefault();
            const result = await change<{ draft: string }>(
              "dependents/draft",
              { profile_id: data.profile.id, ...target, action: "draft", confirmed_listing: true },
              { refresh: false },
            );
            if (result) setDraft(result.draft);
          }}
        >
          <p>
            This prepares text only. The app does not look up the child or contact this provider.
          </p>
          <Check required>
            I confirmed this exact public listing for {entry.label} is still visible. My authority
            and the provider’s eligibility requirements still apply.
          </Check>
          <button className="primary" disabled={busy}>
            Prepare guardian draft
          </button>
        </form>
      )}
    </Modal>
  );
}
