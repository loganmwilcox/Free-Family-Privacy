import { useEffect, useState } from "react";
import { problem, request, timestamp, useHousehold } from "./api";
import { Brand, ErrorNotice, Modal, Note, Panel, Row } from "./ui";
import { QrCode, setupLink } from "./QrCode";

type Pending = { id: string; expires_at: number };

export function VerifyAccount() {
  return (
    <div className="fields">
      <label>
        Current password
        <input
          type="password"
          name="password"
          autoComplete="current-password"
          maxLength={256}
          required
        />
      </label>
      <label>
        Fresh authenticator code
        <input
          name="otp"
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="[0-9]{6}"
          maxLength={6}
          required
        />
      </label>
    </div>
  );
}

export function Invitations() {
  const { change, busy } = useHousehold();
  const [open, setOpen] = useState(false);
  const [issued, setIssued] = useState<Pending & { token: string }>();
  const [pending, setPending] = useState<Pending[]>([]);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    void request<Pending[]>("auth/invites", undefined, undefined, controller.signal)
      .then((rows) => {
        setPending(rows);
        setError("");
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(problem(e));
      });
    return () => controller.abort();
  }, [version]);
  const close = () => {
    setIssued(undefined);
    setOpen(false);
    setVersion((n) => n + 1);
  };
  return (
    <Panel
      title="Independent adult accounts"
      action={<button onClick={() => setOpen(true)}>Invite an adult</button>}
    >
      <p>
        Each adult sets their own password and authenticator. An invitation gives neither of you
        access to the other’s profile.
      </p>
      <ErrorNotice text={error} />
      {pending.map((item) => (
        <Row
          key={item.id}
          title={"Invitation " + item.id.slice(0, 8)}
          detail={"Expires " + timestamp(item.expires_at)}
          end={
            <button
              disabled={busy}
              onClick={async () => {
                await change("auth/invites/revoke", { id: item.id }, { refresh: false });
                setVersion((n) => n + 1);
              }}
            >
              Revoke invitation
            </button>
          }
        />
      ))}
      {open && (
        <Modal title="Invite an adult" onClose={close}>
          {issued ? (
            <div className="stack">
              <p>
                Give the code below to one adult privately. They can use{" "}
                <strong>Join with an invitation</strong> from this household’s sign-in page.
              </p>
              <QrCode text={issued.token} label="One-time invitation code" />
              <pre className="private-code">{issued.token}</pre>
              <Note>
                Invitation {issued.id.slice(0, 8)} expires {timestamp(issued.expires_at)}. You
                cannot view this code again after closing.
              </Note>
              <button onClick={close}>Done</button>
            </div>
          ) : (
            <form
              className="stack"
              onSubmit={async (event) => {
                event.preventDefault();
                const form = event.currentTarget;
                const body = Object.fromEntries(new FormData(form));
                form.reset();
                const result = await change<Pending & { token: string }>("auth/invites", body, {
                  refresh: false,
                });
                if (result) setIssued(result);
              }}
            >
              <p>
                Anyone with this code can create one non-administrator account in the next 24 hours.
                No message will be sent.
              </p>
              <VerifyAccount />
              <button className="primary" disabled={busy}>
                Create invitation
              </button>
            </form>
          )}
        </Modal>
      )}
    </Panel>
  );
}

type Setup = { username: string; token: string; secret: string; enrollment: string };

export function Join() {
  const [setup, setSetup] = useState<Setup>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!setup) return;
    const timer = setTimeout(() => {
      setSetup(undefined);
      setError("Pairing expired. Start again with your invitation.");
    }, 300000);
    return () => clearTimeout(timer);
  }, [setup]);
  return (
    <main className="sign-in">
      <section className="panel stack">
        <Brand />
        <h1>Join this household</h1>
        <ErrorNotice text={error} />
        {setup ? (
          <form
            key="verify"
            className="stack"
            onSubmit={async (event) => {
              event.preventDefault();
              const form = event.currentTarget;
              const { username, token, enrollment } = setup;
              const body = {
                ...Object.fromEntries(new FormData(form)),
                username,
                token,
                enrollment,
              };
              form.reset();
              setBusy(true);
              setError("");
              try {
                await request("auth/invites/redeem", body);
                location.replace("/");
              } catch (e) {
                setError(problem(e));
                setBusy(false);
              }
            }}
          >
            <p>
              Pair your own authenticator for <strong>{setup.username}</strong> within five minutes.
              Scan this QR code or enter the setup key. Keep both private.
            </p>
            <QrCode text={setupLink(setup.secret, setup.username)} />
            <pre className="private-code">{setup.secret}</pre>
            <label>
              New password (12 characters minimum)
              <input
                type="password"
                name="password"
                autoComplete="new-password"
                minLength={12}
                maxLength={256}
                required
              />
            </label>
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
            <button className="primary" disabled={busy}>
              Verify and create account
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setSetup(undefined);
                setError("");
              }}
            >
              Start over
            </button>
          </form>
        ) : (
          <form
            key="start"
            className="stack"
            onSubmit={async (event) => {
              event.preventDefault();
              const form = event.currentTarget;
              const values = new FormData(form);
              const body = {
                username: String(values.get("username")),
                token: String(values.get("token")).trim(),
              };
              setBusy(true);
              setError("");
              try {
                const result = await request<Pick<Setup, "secret" | "enrollment">>(
                  "auth/invites/start",
                  body,
                );
                setSetup({ ...body, ...result });
              } catch (e) {
                setError(problem(e));
              } finally {
                setBusy(false);
              }
            }}
          >
            <p>
              Use a private device. You’ll set up an independent profile with an authenticator.
              Sharing is off by default.
            </p>
            <label>
              Invitation code
              <input name="token" autoComplete="off" spellCheck={false} required maxLength={45} />
            </label>
            <label>
              New username
              <input
                name="username"
                autoComplete="username"
                required
                minLength={3}
                maxLength={48}
                pattern="[a-z0-9][a-z0-9_.\-]{2,47}"
              />
            </label>
            <p>
              Use 3–48 lowercase letters, numbers, dots, underscores or dashes. Start with a letter
              or number.
            </p>
            <button disabled={busy} className="primary">
              Set up authenticator
            </button>
          </form>
        )}
        <a href="/">Back to sign in</a>
      </section>
    </main>
  );
}
