import { useState } from "react";
import { profileBlocked, timestamp, useHousehold } from "./api";
import { Check, Note, Panel } from "./ui";

export function Assistant() {
  const { data, change, busy } = useHousehold();
  const [grant, setGrant] = useState<{ token: string; expires: number }>();
  if (!data.profile.owner || !data.assistant_available) return null;
  const subject = { profile_id: data.profile.id };
  return (
    <Panel title="Local assistant access">
      <p>
        Issue a 15-minute MCP token for this profile only. Access ends when you sign out or revoke
        it. A new token replaces the previous one.
      </p>
      <Note warning>
        Use a trusted local client. Counts, suggested actions and generic drafts can reveal
        activity. Keep the token out of messages and command history. No sending or approval tools
        are available.
      </Note>
      {grant ? (
        <div className="stack">
          <p>
            Expires {timestamp(grant.expires)}. Store this token only in the local launcher’s secret
            settings.
          </p>
          <pre className="source">{grant.token}</pre>
          <button onClick={() => setGrant(undefined)}>Hide token</button>
        </div>
      ) : (
        <details className="operations">
          <summary>Authorize a client</summary>
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault();
              const form = e.currentTarget;
              const f = new FormData(form);
              form.reset();
              const result = await change<{ token: string; expires: number }>(
                "assistant/issue",
                {
                  ...subject,
                  password: f.get("password"),
                  otp: f.get("otp"),
                  cases: f.has("cases"),
                },
                { refresh: false },
              );
              if (result) setGrant(result);
            }}
          >
            <Check name="cases">Include case statuses with temporary references</Check>
            <label>
              Current password
              <input
                name="password"
                type="password"
                autoComplete="current-password"
                required
                maxLength={256}
              />
            </label>
            <label>
              Fresh authenticator code
              <input
                name="otp"
                autoComplete="one-time-code"
                required
                pattern="[0-9]{6}"
                inputMode="numeric"
                maxLength={6}
              />
            </label>
            <button disabled={busy || profileBlocked(data)}>Issue temporary token</button>
          </form>
        </details>
      )}
      <div className="buttons">
        <button
          className="danger"
          disabled={busy}
          onClick={async () => {
            if (await change("assistant/revoke", subject, { success: "Assistant access revoked." }))
              setGrant(undefined);
          }}
        >
          Revoke assistant access
        </button>
      </div>
    </Panel>
  );
}
