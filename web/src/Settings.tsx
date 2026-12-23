import { Invitations } from "./Invitations";
import { useState } from "react";
import { Lock, OctagonPause, ShieldCheck } from "lucide-react";
import { quantity, title, useHousehold } from "./api";
import { Assistant } from "./Assistant";
import { Preferences } from "./Family";
import { QrCode, setupLink } from "./QrCode";
import { Imports } from "./Migration";
import { Check, Confirmation, Facts, Modal, Note, PageTitle, Panel, Pill, Row, Tile } from "./ui";

const actions = {
  "mfa/start": "Enable authenticator",
  "mfa/disable": "Disable authenticator",
  password: "Change password",
  "sessions/revoke": "Sign out other sessions",
  "profile/delete": "Erase profile data",
};
type SecurityAction = keyof typeof actions;
function SecurityModal({ action, close }: { action: SecurityAction; close: () => void }) {
  const { data, change, busy } = useHousehold();
  const [secret, setSecret] = useState("");
  const erase = action === "profile/delete";
  const otp = (
    <label>
      Authenticator code
      <input
        name="otp"
        inputMode="numeric"
        autoComplete="one-time-code"
        required
        pattern="[0-9]{6}"
        maxLength={6}
      />
    </label>
  );
  return (
    <Modal title={actions[action]} onClose={close}>
      {erase && (
        <Note warning>
          Erasing {data.profile.name} permanently deletes current identity fields, cases, tasks and
          imported records. The account remains with a blank profile. Existing backups may retain
          earlier records.
        </Note>
      )}
      <form
        className="stack"
        key={secret ? "code" : "password"}
        onSubmit={async (e) => {
          e.preventDefault();
          const body = Object.fromEntries(new FormData(e.currentTarget));
          if (action === "mfa/start" && !secret) {
            const result = await change<{ secret: string }>("mfa/start", body, { refresh: false });
            if (result) setSecret(result.secret);
          } else if (
            await change(
              secret ? "mfa/enable" : action,
              erase ? { ...body, profile_id: data.profile.id } : body,
              { success: erase ? "Profile erased." : "Security settings updated." },
            )
          )
            close();
        }}
      >
        {secret ? (
          <>
            <p>
              Scan this with your authenticator app, or type the key below it. Never share either.
            </p>
            <QrCode text={setupLink(secret, data.user.username)} />
            <pre>{secret}</pre>
            {otp}
          </>
        ) : (
          <>
            <label>
              Current password
              <input
                type="password"
                autoComplete="current-password"
                name="password"
                maxLength={256}
                required
              />
            </label>
            {action === "password" && (
              <label>
                New password (12 characters minimum)
                <input
                  type="password"
                  autoComplete="new-password"
                  minLength={12}
                  maxLength={256}
                  required
                  name="new_password"
                />
              </label>
            )}
            {data.user.mfa_enabled && otp}
            {erase && <Check required>I understand this cannot be undone.</Check>}
          </>
        )}
        <button disabled={busy} className={erase ? "danger" : "primary"}>
          {secret ? "Verify and enable" : actions[action]}
        </button>
      </form>
    </Modal>
  );
}

export function Settings() {
  const { data, change, busy, signOut } = useHousehold();
  const [security, setSecurity] = useState<SecurityAction>();
  const [resume, setResume] = useState(false);
  const [preferences, setPreferences] = useState(false);
  const demoAccount = data.demo && data.user.username === "demo";
  const button = (action: SecurityAction) => (
    <button
      className={action === "profile/delete" ? "negative" : ""}
      onClick={() => setSecurity(action)}
    >
      {actions[action]}
    </button>
  );
  return (
    <>
      <PageTitle title="Settings" sub="Account security and installation controls.">
        <button onClick={signOut} disabled={busy}>
          Sign out
        </button>
      </PageTitle>
      <Panel title="Security">
        <div className="rows">
          <Row
            icon={<Tile icon={Lock} />}
            title={data.user.username}
            detail={data.user.admin ? "Administrator" : "Household account"}
          />
          <Row
            icon={<Tile icon={ShieldCheck} color="green" />}
            title="Authenticator app"
            detail={data.user.mfa_enabled ? "Enabled" : "Disabled"}
          />
        </div>
        {demoAccount ? (
          <Note>
            The shared demo account uses synthetic data. Password and authenticator changes are
            unavailable.
          </Note>
        ) : (
          <div className="buttons">
            {data.demo && button(data.user.mfa_enabled ? "mfa/disable" : "mfa/start")}
            {button("password")}
            {button("sessions/revoke")}
          </div>
        )}
      </Panel>
      <Panel
        title="Emergency stop"
        action={
          <Pill status={data.stopped ? "stopped" : "active"}>
            {data.stopped ? "Processing stopped" : "Processing allowed"}
          </Pill>
        }
      >
        <p>
          Stop processing across all household profiles and brokers. Only an administrator can
          resume.
        </p>
        {data.stopped ? (
          data.user.admin && (
            <button disabled={busy} onClick={() => setResume(true)}>
              Resume processing
            </button>
          )
        ) : (
          <button
            disabled={busy}
            className="danger"
            onClick={() => void change("stop", { stopped: true })}
          >
            <OctagonPause />
            Stop all processing
          </button>
        )}
      </Panel>
      {!data.demo && data.profile.owner && data.user.admin && <Invitations />}
      {data.profile.owner && (
        <Panel title="Data retention">
          <p>
            Retain evidence for {quantity(data.profile.retention_days, "day")}. Older records are
            subject to scheduled cleanup.
          </p>
          <div className="buttons">
            <button onClick={() => setPreferences(true)}>Profile controls</button>
            {!demoAccount && button("profile/delete")}
          </div>
        </Panel>
      )}
      <Panel title="Installation controls">
        <p>
          These are set in the .env file on the server. Autopilot email is the only feature that
          contacts anyone outside this installation.
        </p>
        <Facts
          items={Object.entries(data.controls).map(([name, enabled]) => [
            name === "ai" ? "AI inference" : title(name),
            <Pill status={enabled ? "active" : "gray"}>{enabled ? "Enabled" : "Disabled"}</Pill>,
          ])}
        />
      </Panel>
      <Assistant />
      <Panel title="Mailboxes and backups">
        <p>
          Connect your own mailbox in Autopilot. You can also review a saved .eml file from a case
          under Correspondence.
        </p>
        <p>
          Encrypted backups and restores are operator-only commands. Keep the backup key separate
          and test restoration on an isolated installation.
        </p>
      </Panel>
      {data.profile.owner && <Imports />}
      {security && <SecurityModal action={security} close={() => setSecurity(undefined)} />}
      {preferences && <Preferences close={() => setPreferences(false)} />}
      {resume && (
        <Confirmation
          title="Resume household processing?"
          button="Resume"
          onCancel={() => setResume(false)}
          onConfirm={async () => {
            if (await change("stop", { stopped: false })) setResume(false);
          }}
        >
          <p>Previously authorized profiles and eligible brokers may resume scheduled work.</p>
        </Confirmation>
      )}
    </>
  );
}
