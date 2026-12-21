import { useEffect, useState } from "react";
import { Brand, ErrorNotice, Note } from "./ui";

type Props = {
  error: string;
  busy: boolean;
  signOut: () => void;
  begin: (password: string) => Promise<{ secret: string } | undefined>;
  enable: (otp: string) => Promise<void>;
  stop: () => Promise<boolean>;
};

// An enrollment session is intentionally isolated from the household state provider.
export function Enrollment({ error, busy, signOut, begin, enable, stop }: Props) {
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
              In your authenticator, add a time-based account for Family Privacy. Enter this private
              setup key and use the six-digit code. Setup expires in five minutes.
            </p>
            <pre aria-label="Private setup key">{secret}</pre>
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
              Two-factor authentication protects your household records. Confirm your password to
              create a setup key.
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
              Create setup key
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
