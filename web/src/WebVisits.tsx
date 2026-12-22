import { useEffect, useState } from "react";
import { problem, request, title, useHousehold } from "./api";
import { Note } from "./ui";

type Visit = {
  site: string;
  start: string;
  hosts: string[];
  needed: string[];
  terms: string;
  digest: string;
  goal: string;
  qualified: boolean;
  links: string[];
  mode?: string;
  confirmation?: { sender: string };
  model?: { revision: string; provider: string };
  details: Record<string, string>;
  state: string;
  step: number;
  attempt: string;
  screen: { image?: string; reason?: string; choices?: Record<string, string>[] };
};

function LiveVisit({ visit: v, refresh }: { visit: Visit; refresh: () => void }) {
  const { data, brokerName, change, busy } = useHousehold();
  const [interval, setInterval] = useState(90);
  const [text, setText] = useState("");
  const [assist, setAssist] = useState(false);
  const [agree, setAgree] = useState(false);
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const subject = { profile_id: data.profile.id, site: v.site };
  const waiting = v.state === "waiting";
  async function send(action: string, fields: object = {}) {
    const response = await change(
      "visits/" + action,
      { ...subject, ...fields },
      { refresh: false },
    );
    if (response) refresh();
  }
  function input(fields: object) {
    void send("input", { attempt: v.attempt, ...fields });
  }
  const partial = v.goal === "verification_email";
  const ready = [
    "idle",
    "stopped",
    "interrupted",
    "changed",
    "failed",
    "blocked",
    "broken",
  ].includes(v.state);
  return (
    <section className="stack">
      <h3>
        {brokerName(v.site)} · {title(v.state)} {v.step > 0 && "· Step " + v.step}
      </h3>
      {["broken", "blocked", "changed", "failed"].includes(v.state) && (
        <Note warning>
          The site refused the visit or changed its form.{" "}
          <a href={v.start} target="_blank" rel="noreferrer">
            Continue on the approved site
          </a>
        </Note>
      )}
      {partial && (
        <Note>
          PeopleConnect covers Intelius and related brands. This visit requests a verification email
          only. Open the email privately to continue. Suppression still needs you.
        </Note>
      )}
      {v.state === "mail_review" && (
        <Note warning>
          Needs you. Check the original sender before opening any link.{" "}
          {v.links.map((link) => (
            <p key={link}>
              <a referrerPolicy="no-referrer" href={link} target="_blank" rel="noreferrer">
                {link}
              </a>
            </p>
          ))}
        </Note>
      )}
      {ready && (
        <>
          <p>
            Scripts on the page can read what you enter. Approved hosts include {v.hosts.join(", ")}
            .
          </p>
          {v.needed.length !== Object.keys(v.details).length ? (
            <Note warning>
              Save one value for each of {v.needed.join(", ")} in Family and check processing is
              enabled.
            </Note>
          ) : (
            <>
              {v.model && (
                <label>
                  <input
                    type="checkbox"
                    checked={assist}
                    onChange={(e) => setAssist(e.target.checked)}
                  />{" "}
                  Send only the challenge image to {v.model.provider} for up to three attempts.
                </label>
              )}
              {v.qualified && (
                <>
                  <label>
                    Days between checks
                    <input
                      type="number"
                      min="7"
                      max="365"
                      value={interval}
                      onChange={(e) => setInterval(Number(e.target.value))}
                    />
                  </label>
                  <p>
                    Run for one year while signed out. Remove a matching record again only after it
                    disappears and returns.{" "}
                    {v.confirmation &&
                      "Open verified confirmation links from " + v.confirmation.sender + "."}
                  </p>
                </>
              )}
              <ul>
                {Object.entries(v.details).map(([field, value]) => (
                  <li key={field}>
                    {title(field)} · {value}
                  </li>
                ))}
              </ul>
              <label>
                <input
                  type="checkbox"
                  checked={agree}
                  onChange={(e) => setAgree(e.target.checked)}
                />{" "}
                {v.terms || "I approve these exact disclosures."}
              </label>
              <label>
                Password
                <input
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </label>
              <label>
                Browser visit authenticator code
                <input
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  value={otp}
                  onChange={(e) => setOtp(e.target.value)}
                />
              </label>
              <button
                disabled={!agree || !password || !otp || busy}
                onClick={() => {
                  void send("approve", {
                    digest: v.digest,
                    standing: v.qualified,
                    interval,
                    model: assist ? v.model?.revision : null,
                    details: v.details,
                    agree,
                    verification: { password, otp },
                  });
                  setPassword("");
                  setOtp("");
                }}
              >
                {v.qualified ? "Approve and start" : "Approve one owner test for 24 hours"}
              </button>
            </>
          )}
        </>
      )}
      {v.state === "armed" && (
        <p>
          On this installation run <code>./tools/qualify.sh {v.site}</code>. Leave this panel open
          to watch.
        </p>
      )}
      {v.state === "uncertain" && (
        <Note warning>
          The request may have been sent. Check the site and your inbox before retrying.
        </Note>
      )}
      {v.screen.image && (
        <>
          {waiting && (
            <p role="status">
              Needs you · {title(v.screen.reason || "Verification")}. Continue on this page. The
              browser resumes automatically.
            </p>
          )}
          <button
            type="button"
            disabled={!waiting || !!v.screen.choices}
            className="visit-frame"
            aria-label="Interact with the live page"
            onClick={(e) => {
              const r = e.currentTarget.getBoundingClientRect();
              input({
                x: Math.floor(((e.clientX - r.left) * 1000) / r.width),
                y: Math.floor(((e.clientY - r.top) * 720) / r.height),
              });
            }}
          >
            <img alt="Your isolated browser" src={"data:image/jpeg;base64," + v.screen.image} />
          </button>
          {waiting &&
            (v.screen.choices ? (
              v.screen.choices.map((c, i) => (
                <button key={i} onClick={() => input({ choice: i })}>
                  {Object.values(c).join(" · ")}
                </button>
              ))
            ) : (
              <>
                <label>
                  Type in the selected control
                  <input
                    autoComplete="off"
                    type="password"
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                  />
                </label>
                <div className="actions">
                  <button
                    onClick={() => {
                      input({ text });
                      setText("");
                    }}
                  >
                    Type
                  </button>
                  {["Tab", "Backspace", "Enter"].map((k) => (
                    <button key={k} onClick={() => input({ key: k })}>
                      {k}
                    </button>
                  ))}
                </div>
              </>
            ))}
        </>
      )}
      {!ready && v.state !== "uncertain" && (
        <button onClick={() => void send("stop")}>Stop and revoke</button>
      )}
    </section>
  );
}
export function WebVisits() {
  const { data } = useHousehold();
  const [rows, setRows] = useState<Visit[]>([]);
  const [error, setError] = useState("");
  const [tick, setTick] = useState(0);
  const pid = data.profile.id;
  useEffect(() => {
    let active = true;
    let timer: number;
    async function load() {
      try {
        const result = await request<Visit[]>("visits?profile_id=" + encodeURIComponent(pid));
        if (!active) return;
        setRows(result);
        setError("");
        timer = window.setTimeout(
          load,
          result.some((v) =>
            ["armed", "queued", "running", "waiting", "admitted"].includes(v.state),
          )
            ? 900
            : 10000,
        );
      } catch (e) {
        if (active) {
          setRows([]);
          setError(problem(e));
        }
      }
    }
    void load();
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [pid, tick]);
  return (
    <>
      {error && <Note warning>{error}</Note>}
      {rows.map((v) => (
        <LiveVisit
          key={pid + v.site + v.digest + JSON.stringify(v.details)}
          visit={v}
          refresh={() => setTick((t) => t + 1)}
        />
      ))}
    </>
  );
}
