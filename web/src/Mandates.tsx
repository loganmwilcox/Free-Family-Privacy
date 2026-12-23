import { useEffect, useState } from "react";
import { problem, request, timestamp, useHousehold } from "./api";
import { Guided } from "./Autopilot";
import type { GuidedSite, Mandate } from "./contracts";
import { VerifyAccount } from "./Invitations";
import { Check, ErrorNotice, Modal, Note, Panel, Row } from "./ui";

export function StopCode() {
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  return (
    <details>
      <summary>Stop checklist sharing with a code or revoke sending</summary>
      <form
        className="stack"
        onSubmit={async (event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const code = String(new FormData(form).get("code")).trim();
          form.reset();
          setError("");
          setDone(false);
          setBusy(true);
          try {
            await request("mandates/revoke-by-code", { code });
            setDone(true);
          } catch (e) {
            setError(problem(e));
          } finally {
            setBusy(false);
          }
        }}
      >
        <p>
          This ends the sending or checklist permission linked to this code. Other permissions stay
          unchanged. Delivery that has already happened cannot be recalled.
        </p>
        <label>
          Private stop code
          <input
            name="code"
            spellCheck={false}
            autoComplete="off"
            required
            minLength={43}
            maxLength={45}
          />
        </label>
        <button disabled={busy}>Stop sharing</button>
        <ErrorNotice text={error} />
        {done && (
          <p role="status">
            Any matching permission has ended. Sign in to check your sharing settings.
          </p>
        )}
      </form>
    </details>
  );
}

export function ChecklistSharing() {
  const { data, change, busy } = useHousehold();
  const [open, setOpen] = useState(false);
  const [code, setCode] = useState("");
  const pid = data.profile.id;
  const close = () => {
    setOpen(false);
    setCode("");
  };
  return (
    <Panel
      title="Checklist managers"
      action={
        <button
          disabled={busy || data.stopped || !data.profile.authorized || data.profile.suspended}
          onClick={() => setOpen(true)}
        >
          Share checklist
        </button>
      }
    >
      <p>
        Another adult can track quick opt-outs with you for one year. They can see site names and
        check dates and mark items done or open. Your vault, cases, mail and approvals stay private.
      </p>
      {data.mandates?.given.map((m) => (
        <Row
          key={m.id}
          title={m.username}
          detail={"Expires " + timestamp(m.expires_at)}
          end={
            <button
              disabled={busy}
              className="negative"
              onClick={() =>
                void change(
                  "mandates/revoke",
                  { profile_id: pid, mandate_id: m.id },
                  { success: "Checklist access revoked." },
                )
              }
            >
              Revoke checklist access
            </button>
          }
        />
      ))}
      {open && (
        <Modal
          title={code ? "Save your private stop code" : "Share your checklist"}
          onClose={close}
        >
          {code ? (
            <div className="stack">
              <p>
                Keep this code somewhere private. You can use it on the sign-in page without logging
                in or revoke access here in Family. This code is shown once.
              </p>
              <pre className="private-code">{code}</pre>
              <button onClick={close}>Done</button>
            </div>
          ) : (
            <form
              className="stack"
              onSubmit={async (event) => {
                event.preventDefault();
                const form = event.currentTarget;
                const { username, password, otp } = Object.fromEntries(new FormData(form));
                form.reset();
                const result = await change<{ code: string }>("mandates", {
                  profile_id: pid,
                  username,
                  scope: "guided_checks",
                  verification: { password, otp },
                });
                if (result) setCode(result.code);
              }}
            >
              <label>
                Manager’s household username
                <input name="username" required minLength={3} maxLength={48} autoComplete="off" />
              </label>
              <Check required>
                I give this adult permission to read and update my quick opt-out checklist for one
                year. This does not authorize them to file requests for me.
              </Check>
              <VerifyAccount />
              <button className="primary" disabled={busy}>
                Grant checklist access
              </button>
            </form>
          )}
        </Modal>
      )}
    </Panel>
  );
}

export function ManagedChecklist({ mandate, onClose }: { mandate: Mandate; onClose: () => void }) {
  const [sites, setSites] = useState<GuidedSite[]>();
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    void request<GuidedSite[]>(
      "mandates/guided?profile_id=" + encodeURIComponent(mandate.profile_id),
      undefined,
      undefined,
      controller.signal,
    )
      .then((next) => {
        setSites(next);
        setError("");
      })
      .catch((e) => {
        if (!controller.signal.aborted) {
          setSites(undefined);
          setError(problem(e));
        }
      });
    return () => controller.abort();
  }, [mandate.id, version]);
  return (
    <Modal title={"Checklist · " + mandate.username} onClose={onClose}>
      <Note>
        Track progress with {mandate.username}. Only they can approve requests. Checking a box never
        verifies removal.
      </Note>
      <ErrorNotice text={error} />
      {sites ? (
        <Guided sites={sites} mandate={mandate} reload={() => setVersion((n) => n + 1)} />
      ) : (
        !error && <p role="status">Loading checklist…</p>
      )}
    </Modal>
  );
}
