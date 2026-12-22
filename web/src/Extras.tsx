import { useState } from "react";
import { Bot, Check as Tick, Copy, ExternalLink, ShieldCheck } from "lucide-react";
import { problem, request, timestamp, title, useHousehold } from "./api";
import type { AutopilotState, OfficialHub, State } from "./contracts";
import { Check, Choice, Modal, Note, Panel, Pill, Row } from "./ui";

type EscalationDraft = {
  recipient: string | null;
  subject: string;
  body: string;
  regulator: string;
  regulator_url: string;
  law: string;
  citation: string;
  disclaimer: string;
};

export function EscalationModal({
  draft,
  onClose,
}: {
  draft: EscalationDraft;
  onClose: () => void;
}) {
  const [copied, setCopied] = useState(false);
  const full = `${draft.recipient ? "To: " + draft.recipient + "\n" : ""}Subject: ${draft.subject}\n\n${draft.body}`;
  return (
    <Modal title="Follow-up & appeal draft" onClose={onClose}>
      <p>
        Copy and send this from your own email address if the broker declined or stopped replying.{" "}
        {draft.disclaimer}
      </p>
      <pre className="letter">{full}</pre>
      <div className="buttons end">
        <a className="button" href={draft.regulator_url} target="_blank" rel="noreferrer">
          {draft.regulator} <ExternalLink size={15} />
        </a>
        <button
          className="primary"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(full);
              setCopied(true);
              window.setTimeout(() => setCopied(false), 2500);
            } catch {
              // Clipboard may be blocked in restricted browsers; user can select the pre block.
            }
          }}
        >
          {copied ? <Tick size={16} /> : <Copy size={16} />}
          {copied ? "Copied" : "Copy email"}
        </button>
      </div>
    </Modal>
  );
}

export function QuickCopyBar() {
  const { data, go } = useHousehold();
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<{ label: string; value: string }[]>([]);

  const [copied, setCopied] = useState("");
  const [error, setError] = useState("");
  if (
    data.demo ||
    !data.profile.owner ||
    !data.profile.authorized ||
    data.profile.suspended ||
    data.stopped
  )
    return null;

  const load = async () => {
    if (open) {
      setItems([]);
      setOpen(false);
      return;
    }
    setOpen(true);
    if (items.length) return;
    try {
      const state = await request<State>(
        "state?vault=true&profile_id=" + encodeURIComponent(data.profile.id),
      );
      const ids = state.profile.identifiers || [];
      const first = ids.find((f) => f.kind === "first_name")?.value;
      const last = ids.find((f) => f.kind === "last_name")?.value;
      const fullName =
        ids.find((f) => f.kind === "name")?.value || (first && last ? `${first} ${last}` : "");
      const list: { label: string; value: string }[] = [];
      if (fullName) list.push({ label: "Full name", value: fullName });
      for (const f of ids) {
        if (["email", "phone", "address", "city", "state"].includes(f.kind)) {
          list.push({ label: title(f.kind), value: f.value });
        }
      }
      setItems(list);
      setError("");
    } catch (e) {
      setError(problem(e));
    }
  };

  return (
    <div className="stack">
      <div className="buttons">
        <button type="button" className="mini" onClick={() => void load()}>
          <Copy size={15} />
          {open ? "Hide quick-copy details" : "Quick-copy my details for web forms"}
        </button>
      </div>
      {open && (
        <div className="inset stack">
          {error ? (
            <Note warning>{error}</Note>
          ) : items.length ? (
            <div className="buttons">
              {items.map((item, idx) => (
                <button
                  type="button"
                  key={idx}
                  className="mini"
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(item.value);
                      setCopied(item.label + idx);
                      window.setTimeout(() => setCopied(""), 1800);
                    } catch {
                      // Ignore clipboard restrictions
                    }
                  }}
                >
                  {copied === item.label + idx ? <Tick size={14} /> : <Copy size={14} />}
                  {copied === item.label + idx ? `Copied ${item.label}` : `Copy ${item.label}`}
                </button>
              ))}
              <button type="button" className="mini" onClick={() => go("Action Center")}>
                Open browser tasks
              </button>
            </div>
          ) : (
            <p className="muted">Save your details in Family to use quick copy.</p>
          )}
          {!!items.length && (
            <p className="muted">
              In Action Center you can approve a short-lived package for a single form. Clear the
              clipboard after pasting.
            </p>
          )}
        </div>
      )}
    </div>
  );
}

export function OfficialHubs({
  pilot,
  reload,
}: {
  pilot: AutopilotState;
  reload: () => Promise<void>;
}) {
  const { data, change, busy } = useHousehold();
  const hubs = pilot.official_hubs || [];
  if (!hubs.length) return null;
  const nowSec = Date.now() / 1000;
  const finished = (h: OfficialHub) => !!h.done_at && (h.due_at || 0) > nowSec;
  const doneCount = hubs.filter(finished).length;
  return (
    <Panel
      title="Free official opt-out tools"
      action={
        <Pill status={doneCount === hubs.length ? "completed" : "pending"}>
          {doneCount} of {hubs.length} done
        </Pill>
      }
    >
      <p>
        High-impact free services run by Google, credit bureaus, and regulators. Knock these out
        once for broad protection alongside Autopilot.
      </p>
      <div className="rows">
        {hubs.map((h) => (
          <Row
            key={h.id}
            icon={
              <input
                type="checkbox"
                aria-label={"Done with " + h.name}
                checked={finished(h)}
                disabled={busy}
                onChange={async (e) => {
                  await change("autopilot/guided", {
                    profile_id: data.profile.id,
                    broker_id: h.id,
                    done: e.target.checked,
                  });
                  await reload();
                }}
              />
            }
            title={h.name}
            detail={
              <>
                <strong>{h.scope}.</strong>{" "}
                {finished(h) ? "Recheck " + timestamp(h.due_at) : h.note}
              </>
            }
            end={
              <a className="button mini" href={h.url} target="_blank" rel="noreferrer">
                Open <ExternalLink size={15} />
              </a>
            }
          />
        ))}
      </div>
    </Panel>
  );
}

const aiErrors: Record<string, string> = {
  auth: "Your AI provider rejected the API key. Double-check the key and save again.",
  rate_limit: "Your AI provider rate-limited the test check. Wait a moment and save again.",
  unavailable: "Could not reach the AI provider. Check the server or API settings and try again.",
  model: "Your AI provider does not offer that model. Check its name and save again.",
  restored: "Restored from backup. Re-enable AI if you want it active.",
};

export function AICard({ pilot, reload }: { pilot: AutopilotState; reload: () => Promise<void> }) {
  const { data, change, busy } = useHousehold();
  const cfg = pilot.ai;
  const [provider, setProvider] = useState(cfg?.provider || "ollama");
  const currentMeta = cfg?.providers.find((p) => p.id === provider) || cfg?.providers[0];
  const [model, setModel] = useState(cfg?.model || currentMeta?.models[0] || "llama3.2");
  const [apiKey, setApiKey] = useState("");
  const [baseUrl, setBaseUrl] = useState(cfg?.base_url || "http://host.docker.internal:11434");
  const [acked, setAcked] = useState(cfg?.cloud_acknowledged || false);

  if (!cfg || pilot.simulated) return null;

  const statusPill = !cfg.enabled
    ? { status: "gray", text: "Off" }
    : cfg.status === "ok"
      ? { status: "active", text: "Connected" }
      : cfg.status === "pending"
        ? { status: "pending", text: "Checking…" }
        : { status: "denied", text: "Check failed" };

  return (
    <Panel
      title="Optional AI reply assistant"
      action={<Pill status={statusPill.status}>{statusPill.text}</Pill>}
    >
      <p>
        Automatically reads tricky broker replies in plain English and spots deadlines. Works with a
        private local model (Ollama) or your own API key for Google Gemini, ChatGPT, or Claude.
      </p>
      {cfg.status === "failed" && cfg.error && (
        <Note warning>{aiErrors[cfg.error] || aiErrors.unavailable}</Note>
      )}
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const body: Record<string, unknown> = {
            profile_id: data.profile.id,
            enabled: true,
            provider,
            model: model.trim(),
            redact_pii: true,
            cloud_acknowledged: currentMeta?.cloud ? acked : false,
          };
          if (currentMeta?.cloud && apiKey.trim()) body.api_key = apiKey.trim();
          if (!currentMeta?.cloud) body.base_url = baseUrl.trim();
          if (await change("ai", body, { success: "AI settings saved. Checking connection…" })) {
            setApiKey("");
            await reload();
          }
        }}
      >
        <div className="fields">
          <label>
            AI service
            <Choice
              value={provider}
              onChange={(e) => {
                const next = e.target.value as typeof provider;
                setProvider(next);
                const meta = cfg.providers.find((p) => p.id === next);
                if (meta?.models[0]) setModel(meta.models[0]);
              }}
            >
              {cfg.providers.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </Choice>
          </label>
          <label>
            Model
            <input
              value={model}
              onChange={(e) => setModel(e.target.value)}
              list="ai-models"
              required
              maxLength={96}
              pattern="[A-Za-z0-9._:\/\-]+"
              autoComplete="off"
              spellCheck={false}
            />
            <datalist id="ai-models">
              {(currentMeta?.models || []).map((m) => (
                <option key={m} value={m} />
              ))}
            </datalist>
          </label>
          {currentMeta?.cloud ? (
            <label className="full">
              API key {cfg.has_key && cfg.provider === provider ? "(saved — enter to replace)" : ""}
              <input
                type="password"
                autoComplete="off"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                required={!(cfg.has_key && cfg.provider === provider)}
                placeholder="Paste your provider API key"
                maxLength={512}
              />
            </label>
          ) : (
            <label className="full">
              Local Ollama URL
              <input
                type="url"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                placeholder="http://host.docker.internal:11434"
                maxLength={256}
              />
            </label>
          )}
        </div>
        {currentMeta && <p className="muted">{currentMeta.summary}</p>}
        {currentMeta?.cloud && (
          <>
            <Note>
              <ShieldCheck size={16} aria-hidden="true" /> <strong>Privacy protection:</strong>{" "}
              Before sending any broker reply to {currentMeta.label}, Family Privacy automatically
              removes your saved name, email, phone number and address, plus links, dates and long
              numbers. This is best effort: a nickname or a relative&apos;s name can get through. AI
              can never send emails or change what you approved.
            </Note>
            <Check required checked={acked} onChange={(e) => setAcked(e.target.checked)}>
              I understand that redacted broker reply text will be sent to {currentMeta.label} using
              my own API key, and I want to enable this.
            </Check>
          </>
        )}
        <div className="buttons">
          <button className="primary" disabled={busy}>
            <Bot size={16} />
            {cfg.enabled ? "Save & re-test AI" : "Enable & test AI"}
          </button>
          {cfg.enabled && (
            <button
              type="button"
              className="negative"
              disabled={busy}
              onClick={async () => {
                if (
                  await change(
                    "ai/disable",
                    { profile_id: data.profile.id },
                    { success: "AI assistant disabled." },
                  )
                )
                  await reload();
              }}
            >
              Turn off AI
            </button>
          )}
        </div>
      </form>
    </Panel>
  );
}

export function NotificationsCard({
  pilot,
  reload,
}: {
  pilot: AutopilotState;
  reload: () => Promise<void>;
}) {
  const { data, change, busy } = useHousehold();
  const cfg = pilot.notifications;
  const [selectedProvider, setProvider] = useState(cfg?.enabled ? cfg.provider : undefined);
  const provider = selectedProvider ?? (pilot.mailbox === "ok" ? "email" : "ntfy");
  const [topic, setTopic] = useState(cfg?.topic || "");
  const emails = pilot.fields.filter((f) => f.kind === "email");
  const [picked, setEmailId] = useState(cfg?.email_id || "");
  const emailId = emails.find((f) => f.id === picked)?.id || emails[0]?.id || "";
  const [newEmail, setNewEmail] = useState("");
  const [url, setUrl] = useState("");
  const [token, setToken] = useState("");
  const [userKey, setUserKey] = useState("");
  const [onAttention, setOnAttention] = useState(cfg?.on_attention ?? true);
  const [onError, setOnError] = useState(cfg?.on_error ?? true);
  const [digest, setDigest] = useState(cfg?.digest ?? "off");
  const [urgent, setUrgent] = useState(cfg?.urgent_alerts ?? false);
  const [quiet, setQuiet] = useState(!!cfg?.quiet_start);
  const [start, setStart] = useState(cfg?.quiet_start || "22:00");
  const [end, setEnd] = useState(cfg?.quiet_end || "07:00");
  const [zone, setZone] = useState(
    cfg?.quiet_start ? cfg.quiet_zone : Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
  );
  const clearDestination = () => {
    setToken("");
    setUserKey("");
    setUrl("");
    setTopic("");
    setNewEmail("");
    setEmailId("");
  };

  if (!cfg || pilot.simulated) return null;

  const generateTopic = () => {
    const bytes = new Uint8Array(9);
    window.crypto.getRandomValues(bytes);
    const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    setTopic("fp-" + hex);
  };

  const saveEmail = async () => {
    const vault = await request<State>(
      "state?vault=true&profile_id=" + encodeURIComponent(data.profile.id),
    ).catch(() => undefined);
    // Never build an update from anything but the full, current list.
    if (
      !vault?.profile.vault_loaded ||
      !vault.profile.owner ||
      vault.user.id !== data.user.id ||
      vault.profile.id !== data.profile.id
    )
      return;
    const saved = await change(
      "profile",
      {
        profile_id: data.profile.id,
        policy_version: vault.profile.policy_version,
        identifiers: [
          ...vault.profile.identifiers,
          { kind: "email", value: newEmail.trim(), discover: false, brokers: [] },
        ],
      },
      { success: "Address saved." },
    );
    if (saved) await reload();
  };

  const pill = !cfg.enabled
    ? { status: "gray", text: "Off" }
    : cfg.status === "ok"
      ? { status: "active", text: "Connected" }
      : cfg.status === "pending"
        ? { status: "pending", text: "Sending test…" }
        : { status: "denied", text: "Failed" };

  return (
    <Panel title="Alerts" action={<Pill status={pill.status}>{pill.text}</Pill>}>
      <p>
        Choose how often you want a reminder. Only counts and generic alerts leave the app. Your
        service can see the destination and delivery time.
      </p>
      {cfg.error === "address_changed" ? (
        <Note warning>
          Confirm your alert address and send a new test. Email alerts are on hold.
        </Note>
      ) : (
        cfg.status === "failed" && (
          <Note warning>Could not send the test alert. Double-check your details below.</Note>
        )
      )}
      {cfg.status === "ok" && cfg.error && (
        <Note warning>Alert delivery is delayed. We will retry after the waiting period.</Note>
      )}
      {cfg.status === "ok" && cfg.next_digest_at && (
        <p>Next digest check {timestamp(cfg.next_digest_at)}. Quiet hours may delay it.</p>
      )}
      <form
        className="stack"
        onSubmit={async (e) => {
          e.preventDefault();
          const body: Record<string, unknown> = {
            profile_id: data.profile.id,
            enabled: true,
            provider,
            on_attention: onAttention,
            on_error: onError,
            digest,
            urgent_alerts: urgent,
            quiet_start: quiet ? start : null,
            quiet_end: quiet ? end : null,
            quiet_zone: quiet ? zone : "UTC",
          };
          if (provider === "email") {
            body.email_id = emailId;
          } else if (provider === "ntfy") {
            body.topic = topic.trim();
          } else if (provider === "pushover") {
            body.token = token.trim();
            body.user_key = userKey.trim();
          } else {
            body.url = url.trim();
          }
          if (
            await change("notifications", body, {
              success: "Saved. Sending a privacy-safe test alert…",
            })
          ) {
            setToken("");
            setUserKey("");
            setUrl("");
            await reload();
          }
        }}
      >
        <div className="fields">
          <label>
            Alert service
            <Choice
              value={provider}
              onChange={(e) => {
                clearDestination();
                setProvider(e.target.value as typeof provider);
              }}
            >
              <option value="email">My everyday email</option>
              <option value="ntfy">ntfy (free mobile app — easiest)</option>
              <option value="pushover">Pushover</option>
              <option value="discord">Discord webhook</option>
              <option value="slack">Slack webhook</option>
              <option value="webhook">Custom HTTPS webhook</option>
            </Choice>
          </label>
          {provider === "email" && emails.length > 0 && (
            <label>
              Send alerts to
              <Choice value={emailId} onChange={(e) => setEmailId(e.target.value)}>
                {emails.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.value}
                  </option>
                ))}
              </Choice>
            </label>
          )}
          {provider === "email" && !emails.length && (
            <label>
              Your everyday email address
              <div className="buttons">
                <input
                  type="email"
                  value={newEmail}
                  onChange={(e) => setNewEmail(e.target.value)}
                  maxLength={254}
                  autoComplete="email"
                />
                <button
                  type="button"
                  className="mini"
                  disabled={busy || !newEmail.trim()}
                  onClick={() => void saveEmail()}
                >
                  Save address
                </button>
              </div>
            </label>
          )}
          {provider === "ntfy" && (
            <label>
              Private topic name
              <div className="buttons">
                <input
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  required
                  minLength={8}
                  maxLength={128}
                  placeholder="fp-random-secret-topic"
                />
                <button type="button" className="mini" onClick={generateTopic}>
                  Generate
                </button>
              </div>
            </label>
          )}
          {provider === "pushover" && (
            <>
              <label>
                Application token
                <input
                  type="password"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  required
                  autoComplete="off"
                />
              </label>
              <label>
                User key
                <input
                  type="password"
                  value={userKey}
                  onChange={(e) => setUserKey(e.target.value)}
                  required
                  autoComplete="off"
                />
              </label>
            </>
          )}
          {["discord", "slack", "webhook"].includes(provider) && (
            <label className="full">
              Webhook URL (HTTPS)
              <input
                type="url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                required
                placeholder="https://..."
                autoComplete="off"
              />
            </label>
          )}
        </div>
        {provider === "email" && pilot.mailbox !== "ok" && (
          <Note>Connect a dedicated mailbox first or choose another alert service.</Note>
        )}
        {provider === "email" && (
          <p className="muted">
            {emails.length
              ? "Alerts go out through your connected mailbox. Add another address in Family."
              : "Save the address first. It is stored with your details and is not added to your letter."}
          </p>
        )}
        {provider === "ntfy" && (
          <p className="muted">
            Install the free <strong>ntfy</strong> app on iOS or Android and subscribe to the exact
            private topic above.
          </p>
        )}
        <label>
          Action Center digest
          <Choice value={digest} onChange={(e) => setDigest(e.target.value as typeof digest)}>
            <option value="off">Off</option>
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
          </Choice>
        </label>
        {digest !== "off" && (
          <p>
            Get a count of due items, including browser tasks waiting for you. We skip empty
            digests. Turn off immediate reply alerts below for fewer interruptions.
          </p>
        )}
        <Check checked={onAttention} onChange={(e) => setOnAttention(e.target.checked)}>
          Alert me when a broker reply needs my attention
        </Check>
        {provider !== "email" && (
          <Check checked={onError} onChange={(e) => setOnError(e.target.checked)}>
            Alert me if my mailbox sign-in stops working
          </Check>
        )}
        <Check checked={quiet} onChange={(e) => setQuiet(e.target.checked)}>
          Use quiet hours
        </Check>
        {quiet && (
          <div className="fields">
            <label>
              Quiet from
              <input
                required
                type="time"
                value={start}
                onChange={(e) => setStart(e.target.value)}
              />
            </label>
            <label>
              Resume at
              <input required type="time" value={end} onChange={(e) => setEnd(e.target.value)} />
            </label>
            <label className="full">
              Time zone
              <Choice value={zone} onChange={(e) => setZone(e.target.value)}>
                {Array.from(
                  new Set([zone, "UTC", ...(Intl.supportedValuesOf?.("timeZone") ?? [])]),
                ).map((name) => (
                  <option key={name} value={name}>
                    {name.replaceAll("_", " ")}
                  </option>
                ))}
              </Choice>
            </label>
            {start === end && <p role="alert">Choose different start and end times.</p>}
          </div>
        )}
        <Check checked={urgent} onChange={(e) => setUrgent(e.target.checked)}>
          Send urgent alerts for expiring confirmations, even during quiet hours
        </Check>
        <p>
          Saving sends a test alert now, including during quiet hours. A test contains no account
          details.
        </p>
        <div className="buttons">
          <button
            className="primary"
            disabled={
              busy ||
              (quiet && start === end) ||
              (provider === "email" && (!emailId || pilot.mailbox !== "ok"))
            }
          >
            Save & send test alert
          </button>
          {cfg.enabled && (
            <button
              type="button"
              className="negative"
              disabled={busy}
              onClick={async () => {
                if (
                  await change(
                    "notifications/remove",
                    { profile_id: data.profile.id },
                    { success: "Alerts turned off." },
                  )
                ) {
                  clearDestination();
                  setDigest("off");
                  setQuiet(false);
                  setUrgent(false);
                  await reload();
                }
              }}
            >
              Turn off alerts
            </button>
          )}
        </div>
      </form>
    </Panel>
  );
}
