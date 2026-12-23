import { useState } from "react";
import type { SendPermission } from "./contracts";
import type { Preview } from "./Onboarding";
import { timestamp, useHousehold } from "./api";
import { VerifyAccount } from "./Invitations";
import { Check, Modal, Note, PageList, Panel, Row } from "./ui";

type Details = Preview & {
  accepted: boolean;
  daily: number;
  repeat_days: number | null;
  skip_drop_filed: boolean;
  name: string;
  permission: string;
};

export function PermissionSlip({ text }: { text: string }) {
  return (
    <>
      <pre className="letter permission-slip" tabIndex={0}>
        {text}
      </pre>
      <button type="button" onClick={() => window.print()}>
        Print permission
      </button>
    </>
  );
}

export function SendingPermissions() {
  const { data, change, busy, go } = useHousehold();
  const [opened, setOpened] = useState<{ id: string; incoming: boolean; details: Details }>();
  const outgoing = data.mandates?.outgoing || [];
  const incoming = data.mandates?.incoming || [];
  const selected = (opened?.incoming ? incoming : outgoing).find((m) => m.id === opened?.id);
  const target = (m: SendPermission) => ({ profile_id: m.profile_id, mandate_id: m.id });
  const render = (m: SendPermission, received: boolean) => (
    <Row
      key={m.id}
      title={received ? "For " + m.username : "Agent · " + m.username}
      detail={
        (m.accepted ? "Accepted" : "Awaiting acceptance") + " · Expires " + timestamp(m.expires_at)
      }
      end={
        <div className="buttons">
          <button
            disabled={busy || data.stopped}
            onClick={async () => {
              const details = await change<Details>("mandates/mail/review", target(m), {
                refresh: false,
              });
              if (details) setOpened({ id: m.id, incoming: received, details });
            }}
          >
            Review sending plan
          </button>
          {!received && (
            <button
              className="negative"
              disabled={busy}
              onClick={() =>
                void change("mandates/revoke", target(m), {
                  success: "Sending permission revoked.",
                })
              }
            >
              Revoke sending
            </button>
          )}
        </div>
      }
    />
  );
  return (
    <Panel
      title="Authorized agents"
      action={<button onClick={() => go("Autopilot")}>Choose a mail plan</button>}
    >
      <p>
        You can authorize another adult to start one exact plan in Autopilot. This permission is
        separate from checklist sharing. Each person needs an active profile and their own
        authenticator.
      </p>
      {outgoing.map((m) => render(m, false))}
      {incoming.map((m) => render(m, true))}
      {selected && opened && (
        <Review
          key={selected.id}
          permission={selected}
          details={opened.details}
          incoming={opened.incoming}
          close={() => setOpened(undefined)}
        />
      )}
    </Panel>
  );
}

function Review({
  permission,
  details,
  incoming,
  close,
}: {
  permission: SendPermission;
  details: Details;
  incoming: boolean;
  close: () => void;
}) {
  const { busy, change } = useHousehold();
  return (
    <Modal title={"Sending plan · " + permission.username} onClose={close}>
      <div className="stack">
        <p>
          Send through {details.sender} to {details.recipients} contacts.{" "}
          {details.repeat_days
            ? "Up to " +
              details.daily +
              " per day. Repeat after " +
              details.repeat_days +
              " days, with one reminder after " +
              details.reminder_days +
              " days without an answer."
            : "One request per contact. No repeats or reminders."}
        </p>
        {details.skip_drop_filed && (
          <Note>Registered contacts are excluded through California DROP.</Note>
        )}
        <PageList
          items={details.destinations}
          limit={5}
          render={(item) => (
            <div key={item.mailbox}>
              <Row title={item.names.join(", ")} detail={item.mailbox} />
              {item.letter && (
                <pre className="letter" tabIndex={0}>
                  {details.subject}
                  {"\n\n"}
                  {item.letter}
                </pre>
              )}
            </div>
          )}
        />
        {details.repeat_days && (
          <pre className="letter" tabIndex={0}>
            {details.subject}
            {"\n\n"}
            {details.letter}
          </pre>
        )}
        {Object.entries(details.web).map(([site, w]) => (
          <section key={site}>
            <h3>{site}</h3>
            <p>{w.terms}</p>
            <p>Sites and scripts include {w.hosts.join(", ")}.</p>
            {Object.entries(w.details).map(([k, v]) => (
              <p key={k}>
                {k} · {v}
              </p>
            ))}
            {w.disclosures.map((d, index) => (
              <p key={index}>
                {d.host} · {d.fields.join(", ") || "Confirmation link"}
              </p>
            ))}
            {w.sender && <p>Use verified links from {w.sender}.</p>}
            {w.fallback && (
              <p>
                Fallback email to {w.fallback.mailbox} for {w.fallback.names.join(", ")}.
              </p>
            )}
          </section>
        ))}
        <PermissionSlip text={details.permission} />
        {incoming && !details.accepted && (
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault();
              const form = e.currentTarget;
              const { password, otp } = Object.fromEntries(new FormData(form));
              form.reset();
              const result = await change(
                "mandates/mail/accept",
                {
                  profile_id: permission.profile_id,
                  mandate_id: permission.id,
                  token: details.token,
                  confirm_identity: true,
                  verification: { password, otp },
                },
                { success: "The approved plan is active." },
              );
              if (result) close();
            }}
          >
            <Note>
              Approval starts delivery, including while signed out. The owner can pause or revoke
              this plan. Delivered email cannot be recalled.
            </Note>
            <Check required>
              I am {details.name}. I agree to act as the authorized agent for this exact plan.
            </Check>
            <VerifyAccount />
            <button className="primary" disabled={busy}>
              Accept and start sending
            </button>
          </form>
        )}
      </div>
    </Modal>
  );
}
