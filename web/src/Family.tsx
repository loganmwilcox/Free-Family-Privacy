import { SendingPermissions } from "./Sending";
import { ChecklistSharing } from "./Mandates";
import { useEffect, useState } from "react";
import {
  CirclePlus,
  Eye,
  EyeOff,
  KeyRound,
  Pause,
  Play,
  ShieldCheck,
  Trash2,
  UserPlus,
  X,
} from "lucide-react";
import { problem, request, quantity, title, useHousehold } from "./api";
import type { Identifier, Profile, State } from "./contracts";
import { Dependents } from "./Dependents";
import {
  BrokerSelect,
  Check,
  Choice,
  Confirmation,
  Empty,
  Modal,
  Note,
  PageTitle,
  Panel,
  Pill,
  Row,
  Tile,
} from "./ui";

const kinds: Record<string, string> = {
  name: "Full name",
  first_name: "First name",
  middle_name: "Middle name",
  last_name: "Last name",
  previous_name: "Previous name",
  maiden_name: "Maiden name",
  previous_last_name: "Previous last name",
  nickname: "Nickname",
  alias: "Alias",
  spelling: "Alternative spelling",
  birth_year: "Birth year",
  birth_date: "Date of birth",
  address: "Address",
  city: "City",
  state: "State",
  phone: "Phone number",
  email: "Email address",
  profession: "Professional identity",
  business: "Business affiliation",
  profile_url: "Profile URL",
  exposed_identifier: "Exposed identifier",
};
export function Preferences({ close }: { close: () => void }) {
  const { data, change, busy } = useHousehold();
  const p = data.profile;
  return (
    <Modal title="Profile controls" onClose={close}>
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const fields = new FormData(e.currentTarget);
          const body = {
            profile_id: p.id,
            name: fields.get("name"),
            frequency: fields.get("frequency"),
            retention_days: Number(fields.get("retention")),
            authorized: fields.has("authorized"),
          };
          if (await change("profile", body, { success: "Profile controls updated." })) close();
        }}
      >
        <label>
          Display name
          <input name="name" required maxLength={80} defaultValue={p.name} />
        </label>
        <label>
          Monitoring frequency
          <Choice name="frequency" defaultValue={p.frequency}>
            {["weekly", "monthly", "quarterly"].map((v) => (
              <option value={v} key={v}>
                {title(v)}
              </option>
            ))}
          </Choice>
        </label>
        <label>
          Evidence retention (days)
          <input
            required
            type="number"
            name="retention"
            min={1}
            max={3650}
            defaultValue={p.retention_days}
          />
        </label>
        <Note warning>
          Shortening retention can permanently remove older observations, messages, reports and
          imports during cleanup.
        </Note>
        <Check name="authorized" defaultChecked={p.authorized}>
          I authorize local processing and monitoring of my own identifiers under the permissions I
          select.
        </Check>
        <p>
          Withdrawing consent blocks new processing. Previously stored records remain subject to
          retention.
        </p>
        <button className="primary" disabled={busy}>
          Save profile
        </button>
      </form>
    </Modal>
  );
}

function EditIdentifier({
  profile: p,
  field,
  close,
}: {
  profile: Profile;
  field?: Identifier;
  close: () => void;
}) {
  const { data, change, busy, brokerName } = useHousehold();
  const [kind, setKind] = useState(field?.kind || "name");
  const [brokers, setBrokers] = useState(field?.brokers || []);
  const [remove, setRemove] = useState(false);
  const save = async (fields: Identifier[]) => {
    if (
      !p.vault_loaded ||
      p.id !== data.profile.id ||
      !p.owner ||
      (!data.demo && p.policy_version === undefined)
    )
      return;
    if (
      await change(
        "profile",
        { profile_id: p.id, identifiers: fields, policy_version: p.policy_version },
        { success: "Identity vault updated." },
      )
    )
      close();
  };
  const year = new Date().getFullYear();
  const type =
    (
      {
        email: "email",
        phone: "tel",
        profile_url: "url",
        birth_date: "date",
        birth_year: "number",
      } as Record<string, string>
    )[kind] || "text";
  return (
    <Modal title={field ? "Edit identifier" : "Add identifier"} subtitle={p.name} onClose={close}>
      <Note warning>
        {data.demo ? "Synthetic details only. " : ""}Never enter government IDs, payment details,
        verification answers or recovery codes.
      </Note>
      <form
        className="stack"
        autoComplete="off"
        onSubmit={(e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          const item: Identifier = {
            id: field?.id,
            kind,
            value: String(form.get("value")).trim(),
            discover: form.has("discover"),
            brokers,
            from_year: Number(form.get("from")) || null,
            to_year: Number(form.get("to")) || null,
          };
          void save(
            field
              ? p.identifiers.map((f) => (f.id === field.id ? item : f))
              : [...p.identifiers, item],
          );
        }}
      >
        <label>
          Identifier type
          <Choice
            value={kind}
            onChange={(e) => {
              setKind(e.target.value);
              setBrokers([]);
            }}
          >
            {Object.entries(kinds).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </Choice>
        </label>
        <label>
          Value
          <input
            key={kind}
            required
            type={type}
            name="value"
            spellCheck={false}
            maxLength={512}
            defaultValue={field?.kind === kind ? field.value : ""}
            min={type === "number" ? 1800 : undefined}
            max={type === "number" ? year : undefined}
          />
        </label>
        <div className="fields">
          <label>
            From year (optional)
            <input
              name="from"
              type="number"
              min={1800}
              max={year}
              defaultValue={field?.from_year || ""}
            />
          </label>
          <label>
            To year (optional)
            <input
              name="to"
              type="number"
              min={1800}
              max={year}
              defaultValue={field?.to_year || ""}
            />
          </label>
        </div>
        <Check name="discover" defaultChecked={field?.discover}>
          Allow discovery matching with this identifier
        </Check>
        <h3>Disclosure permissions</h3>
        <p>
          Choose which brokers may receive this field in an approved workflow. Adding a broker here
          sends nothing.
        </p>
        <BrokerSelect
          value=""
          onChange={(id) => {
            if (id && !brokers.includes(id)) setBrokers([...brokers, id]);
          }}
        />
        <div className="tags">
          {brokers.map((id) => (
            <button
              key={id}
              type="button"
              aria-label={"Remove permission for " + brokerName(id)}
              onClick={() => setBrokers(brokers.filter((v) => v !== id))}
            >
              {brokerName(id)}
              <X size={14} />
            </button>
          ))}
          {brokers.length === 0 && <span className="muted">Private to this profile</span>}
        </div>
        <div className="buttons end">
          {field && (
            <button type="button" className="negative" onClick={() => setRemove(true)}>
              <Trash2 size={16} />
              Remove
            </button>
          )}
          <button className="primary" disabled={busy}>
            Save identifier
          </button>
        </div>
      </form>
      {remove && (
        <Confirmation
          title="Remove this identifier?"
          button="Remove"
          destructive
          onConfirm={() => void save(p.identifiers.filter((f) => f.id !== field?.id))}
          onCancel={() => setRemove(false)}
        >
          <p>
            Future matching and workflows cannot use this value. Historical evidence follows your
            retention policy.
          </p>
        </Confirmation>
      )}
    </Modal>
  );
}

function Delegation() {
  const { data, change, busy } = useHousehold();
  const [username, setUsername] = useState("");
  const { profile } = data;
  const save = async (user: string, grant: boolean) => {
    if (
      await change(
        "delegate",
        { profile_id: profile.id, username: user, grant },
        { success: grant ? "Read-only access granted." : "Access revoked." },
      )
    ) {
      setUsername("");
    }
  };
  return (
    <Panel title="Delegated access">
      <p>
        Another adult can view broker names, case statuses and dates. Only you can view identifiers,
        change permissions and approve disclosures.
      </p>
      {profile.delegates.length > 0 && (
        <div className="rows">
          {profile.delegates.map((user) => (
            <Row
              key={user}
              title={user}
              detail="Read only"
              end={
                <button className="negative" disabled={busy} onClick={() => void save(user, false)}>
                  Revoke
                </button>
              }
            />
          ))}
        </div>
      )}
      <form
        className="toolbar"
        onSubmit={(e) => {
          e.preventDefault();
          setUsername(String(new FormData(e.currentTarget).get("user") || "").trim());
        }}
      >
        <input
          type="text"
          name="user"
          placeholder="Household username"
          aria-label="Household username"
          required
          maxLength={48}
          autoComplete="off"
        />
        <button disabled={busy}>
          <UserPlus size={17} />
          Grant access
        </button>
      </form>
      {username && (
        <Confirmation
          title="Grant read-only access?"
          button="Grant access"
          onCancel={() => setUsername("")}
          onConfirm={() => void save(username, true)}
        >
          <p>
            Confirm that <strong>{username}</strong> may see the broker names, case statuses and
            activity dates for {profile.name}. You may revoke this access at any time.
          </p>
        </Confirmation>
      )}
    </Panel>
  );
}

export function Family() {
  const { data, change, busy, refresh } = useHousehold();
  const [preferences, setPreferences] = useState(false);
  const p = data.profile;
  return (
    <>
      <PageTitle title="Family" sub="Manage the details and permissions of the active profile.">
        {p.owner && (
          <button className="primary" onClick={() => setPreferences(true)}>
            Profile controls
          </button>
        )}
      </PageTitle>
      <Panel title="Household profiles">
        <div className="rows">
          {data.profiles.map((profile) => (
            <Row
              key={profile.id}
              icon={<span className="avatar">{profile.name.slice(0, 1).toUpperCase()}</span>}
              title={profile.name + (profile.owner ? " · You" : "")}
              detail={[
                profile.synthetic ? "Synthetic" : null,
                profile.owner ? "Owner" : "Read only",
                profile.suspended
                  ? "Paused"
                  : profile.authorized
                    ? "Consent granted"
                    : "No consent",
              ]
                .filter(Boolean)
                .join(" · ")}
              end={
                profile.id === p.id ? (
                  <Pill status="active">Viewing</Pill>
                ) : (
                  <button disabled={busy} onClick={() => void refresh(profile.id)}>
                    Switch
                  </button>
                )
              }
            />
          ))}
        </div>
      </Panel>
      {p.owner && (
        <>
          <div className="split">
            <Panel title="Matching completeness" action={<strong>{p.completeness}%</strong>}>
              <progress max={100} value={p.completeness} aria-label="Matching completeness" />
              {p.suggestions.map((s) => (
                <p key={s}>{s}</p>
              ))}
              {!p.suggestions.length && (
                <p>
                  Matching has a name, contact and corroborating signal. Every listing still needs
                  independent evidence.
                </p>
              )}
            </Panel>
            <Panel
              title="Monitoring"
              action={
                <Pill status={p.suspended ? "paused" : p.authorized ? "active" : "pending"}>
                  {p.suspended ? "Paused" : p.authorized ? "Authorized" : "No consent"}
                </Pill>
              }
            >
              <p>
                {title(p.frequency)} · {quantity(p.retention_days, "day")} of retention
              </p>
              <button
                disabled={busy || !p.authorized}
                onClick={() =>
                  void change(
                    "profile",
                    { profile_id: p.id, suspended: !p.suspended },
                    { success: "Monitoring preferences updated." },
                  )
                }
              >
                {p.suspended ? <Play size={16} /> : <Pause size={16} />}
                {p.suspended ? "Resume" : "Pause"} processing
              </button>
            </Panel>
          </div>
          <OwnerVault />
          <Dependents key={p.id} />
          {!data.demo && <SendingPermissions />}
          {!data.demo && <ChecklistSharing />}
          <Delegation />
          {preferences && <Preferences close={() => setPreferences(false)} />}
        </>
      )}
    </>
  );
}

// The profile-wide state deliberately omits sensitive values in household mode.
// Keep a separate owner-only fetch scoped to this page and cancel it on navigation.
// Never build an update from the default (redacted) empty identifiers array.
export function OwnerVault() {
  const { data, refresh, busy } = useHousehold();
  const [loaded, setLoaded] = useState<{ source: State; profile: Profile }>();
  const [error, setError] = useState("");
  const [shown, setShown] = useState(false);
  const [selected, setSelected] = useState<Identifier | null>();
  useEffect(() => {
    if (data.demo || !data.profile.owner) return;
    const controller = new AbortController();
    const { signal } = controller;
    setLoaded(undefined);
    setError("");
    setSelected(undefined);
    setShown(false);
    void request<State>(
      "state?vault=true&profile_id=" + encodeURIComponent(data.profile.id),
      undefined,
      undefined,
      signal,
    )
      .then((result) => {
        if (signal.aborted) return;
        const p = result.profile;
        if (
          result.user.id !== data.user.id ||
          !p.owner ||
          p.id !== data.profile.id ||
          !p.vault_loaded ||
          p.policy_version === undefined
        ) {
          setError("Your vault could not be opened. Refresh to check access.");
          return;
        }
        setLoaded({ source: data, profile: p });
      })
      .catch((e) => {
        if (!signal.aborted) setError(problem(e));
      });
    return () => controller.abort();
  }, [data]);
  const p = data.demo
    ? { ...data.profile, vault_loaded: true }
    : loaded?.source === data
      ? loaded.profile
      : undefined;
  if (!p)
    return (
      <Panel title="Identity vault">
        {error ? (
          <>
            <Note warning>{error}</Note>
            <button disabled={busy} onClick={() => void refresh()}>
              Refresh
            </button>
          </>
        ) : (
          <p role="status">Opening your vault…</p>
        )}
      </Panel>
    );
  return (
    <>
      <Panel
        title="Identity vault"
        action={
          <div className="buttons">
            <button onClick={() => setShown(!shown)}>
              {shown ? <EyeOff size={16} /> : <Eye size={16} />}
              {shown ? "Hide values" : "Show values"}
            </button>
            <button onClick={() => setSelected(null)}>
              <CirclePlus size={16} />
              Add identifier
            </button>
          </div>
        }
      >
        {p.identifiers.length ? (
          <div className="rows">
            {p.identifiers.map((f) => (
              <Row
                key={f.id}
                icon={
                  <Tile
                    icon={f.discover ? ShieldCheck : KeyRound}
                    color={f.discover ? "green" : "blue"}
                  />
                }
                title={kinds[f.kind] || title(f.kind)}
                detail={[
                  shown ? f.value : "••••••••",
                  f.from_year || f.to_year
                    ? [f.from_year || "Unknown", f.to_year || "Present"].join("–")
                    : null,
                  f.discover ? "Discovery" : "No discovery",
                  f.brokers.length ? f.brokers.length + " sharing permissions" : "No sharing",
                ]
                  .filter(Boolean)
                  .join(" · ")}
                onClick={() => setSelected(f)}
              />
            ))}
          </div>
        ) : (
          <Empty>No identifiers stored. Add only what you need for matching.</Empty>
        )}
      </Panel>

      {selected !== undefined && (
        <EditIdentifier
          profile={p}
          field={selected || undefined}
          close={() => setSelected(undefined)}
        />
      )}
    </>
  );
}
