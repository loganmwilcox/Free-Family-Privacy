import { useState } from "react";
import { profileBlocked, timestamp, title, useHousehold } from "./api";
import type { Case } from "./contracts";
import { Choice, Note } from "./ui";

const results = [
  "observed",
  "not_observed",
  "restricted",
  "account_required",
  "payment_required",
  "human_required",
  "claimed_suppressed",
  "claimed_processing",
  "unknown",
];
const methods = ["owner_check", "broker_statement", "disclosure_report"];

export function Visibility({ finding }: { finding: Case }) {
  const { data, change, busy } = useHousehold();
  const [saved, setSaved] = useState(false);
  if (!finding.visibility?.length || !data.profile.owner) return null;
  return (
    <details>
      <summary>Visibility by channel</summary>
      <div className="stack">
        <Note>
          These observations remain separate from independent checks. Never pay for access or bypass
          an account requirement.
        </Note>
        <div className="rows">
          {finding.visibility.map((item) => (
            <div className="row" key={item.surface}>
              <div className="row-body">
                <strong>
                  {title(item.surface)} · {title(item.result)}
                </strong>
                {item.at && (
                  <span className="muted">
                    {timestamp(item.at)} · {title(item.method)}
                  </span>
                )}
                <span className="muted">{item.limitation}</span>
              </div>
            </div>
          ))}
        </div>
        <form
          className="stack"
          onChange={() => setSaved(false)}
          onSubmit={async (e) => {
            e.preventDefault();
            const options = Object.fromEntries(new FormData(e.currentTarget));
            if (
              await change("cases/" + finding.id + "/visibility", {
                profile_id: data.profile.id,
                options,
              })
            )
              setSaved(true);
          }}
        >
          <label>
            Channel
            <Choice name="surface">
              {finding.visibility.map((item) => (
                <option key={item.surface} value={item.surface}>
                  {title(item.surface)}
                </option>
              ))}
            </Choice>
          </label>
          <label>
            Result
            <Choice required name="result" defaultValue="">
              <option value="" disabled>
                Select a result
              </option>
              {results.map((v) => (
                <option value={v} key={v}>
                  {title(v)}
                </option>
              ))}
            </Choice>
          </label>
          <label>
            Source
            <Choice name="method">
              {methods.map((v) => (
                <option value={v} key={v}>
                  {title(v)}
                </option>
              ))}
            </Choice>
          </label>
          <button disabled={busy || saved || profileBlocked(data, finding.broker_id)}>
            {saved ? "Observation saved" : "Save visibility report"}
          </button>
        </form>
      </div>
    </details>
  );
}
