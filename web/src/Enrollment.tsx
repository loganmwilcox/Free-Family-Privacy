import { useEffect, useState } from "react";
import { QrCode, setupLink } from "./QrCode";
import { Brand, ErrorNotice, Note } from "./ui";

type Props = {
  username: string;
  error: string;
  busy: boolean;
  signOut: () => void;
  begin: (password: string) => Promise<{ secret: string } | undefined>;
  enable: (otp: string) => Promise<void>;
  stop: () => Promise<boolean>;
};

export function FirstRunHelp() {
  return (
    <details>
      <summary>New household or account?</summary>
      <div className="stack">
        <p>
          Each installation is a private household. On the computer that runs Family Privacy, the
          person setting it up runs <code>./setup.sh</code> in the project folder. Choose a username
          and enter your own private passphrase when prompted.
        </p>
        <p>
          An administrator can create an invitation in Settings. They can also run
          <code> docker compose exec api python -m app.cli create-user NAME</code> with your new
          username. Enter your own passphrase at the computer. Each adult has a separate profile.
        </p>
        <p>
          Leave the code blank on your first sign-in. You will pair an authenticator app before
          opening your profile.
        </p>
      </div>
    </details>
  );
}

// An enrollment session is intentionally isolated from the household state provider.
export function Enrollment({ username, error, busy, signOut, begin, enable, stop }: Props) {
  const [secret, setSecret] = useState("");
  const [stopped, setStopped] = useState(false);
  useEffect(() => {
    if (!secret) return;
    const expires = window.setTimeout(() => setSecret(""), 5 * 60 * 1000);
    return () => window.clearTimeout(expires);
  }, [secret]);
  return (
    <main className="sign-in">
      <section className="panel stack">
        <Brand />
        <h1>Set up your authenticator</h1>
        <ErrorNotice text={error} />
        {secret ? (
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault();
              const values = new FormData(e.currentTarget);
              await enable(String(values.get("otp")));
            }}
          >
            <p>
              Scan this with an authenticator app, then enter its current six-digit code. Keep the
              setup key private. This pairing screen expires after five minutes.
            </p>
            <QrCode text={setupLink(secret, username)} />
            <details>
              <summary>Can't scan it? Type this key instead</summary>
              <pre aria-label="Private setup key">{secret}</pre>
            </details>
            <label>
              Authenticator code
              <input
                required
                name="otp"
                maxLength={6}
                pattern="[0-9]{6}"
                inputMode="numeric"
                autoComplete="one-time-code"
              />
            </label>
            <button className="primary" disabled={busy}>
              Verify and enable
            </button>
            <button type="button" onClick={() => setSecret("")} disabled={busy}>
              Start over
            </button>
          </form>
        ) : (
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault();
              const form = e.currentTarget;
              const values = new FormData(form);
              form.reset();
              const setup = await begin(String(values.get("password")));
              if (setup) setSecret(setup.secret);
            }}
          >
            <p>
              Your household account is ready. Confirm your password to pair an authenticator app.
              This extra sign-in step protects your profile. If you leave now, sign in again to
              restart pairing.
            </p>
            <label>
              Current password
              <input
                type="password"
                autoComplete="current-password"
                required
                name="password"
                maxLength={256}
              />
            </label>
            <button className="primary" disabled={busy}>
              Continue
            </button>
          </form>
        )}
        {stopped && <Note warning>Household processing stopped.</Note>}
        <div className="buttons">
          <button type="button" onClick={signOut} disabled={busy}>
            Sign out
          </button>
          {!stopped && (
            <button
              className="negative"
              type="button"
              disabled={busy}
              onClick={async () => setStopped(await stop())}
            >
              Emergency stop
            </button>
          )}
        </div>
      </section>
    </main>
  );
}
