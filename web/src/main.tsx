import { Join } from "./Invitations";
import { StopCode } from "./Mandates";
import { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter";
import "./style.css";
import { AppContext, pages, problem, request, RequestError } from "./api";
import type { ChangeOptions, Page } from "./api";
import type { State, User } from "./contracts";
import { Enrollment, FirstRunHelp } from "./Enrollment";
import { Shell } from "./Shell";
import { Brand, ErrorNotice } from "./ui";

type Session = { demo: boolean; user: User | null };
function pageFromHash(): Page {
  if (/^#action-center\/visit\/[a-f0-9-]{36}$/.test(location.hash)) return "Action Center";
  return (
    pages.find((p) => p.toLowerCase().replaceAll(" ", "-") === location.hash.slice(1)) || "Overview"
  );
}

function App() {
  const [data, setData] = useState<State>();
  const [enrolling, setEnrolling] = useState<User>();
  const [busy, setBusy] = useState(true);
  const [demo, setDemo] = useState(false);
  const [page, setPage] = useState<Page>(pageFromHash);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const active = useRef(false);
  const generation = useRef(0);
  const clearError = () => setError("");
  const go = (next: Page) => {
    clearError();
    setNotice("");
    location.hash = next.toLowerCase().replaceAll(" ", "-");
  };
  const forget = () => {
    generation.current++;
    setData(undefined);
    setEnrolling(undefined);
    setNotice("");
    setBusy(false);
    window.history.replaceState(null, "", "/");
    setPage("Overview");
  };

  async function readState(id?: string) {
    const current = generation.current;
    const result = await request<State>(
      "state" + (id ? "?profile_id=" + encodeURIComponent(id) : ""),
    );
    if (current === generation.current) {
      // Never retain vault values in the shared application store. Only the Family
      // component requests them for an owner, within its own lifecycle.
      if (!result.demo)
        result.profile = { ...result.profile, identifiers: [], vault_loaded: false };
      setData(result);
    }
  }
  // Serialize mutations. Never retry a state-changing request after an uncertain response.
  async function run<T>(task: () => Promise<T>, sessionRequired = true): Promise<T | undefined> {
    if (active.current) return;
    active.current = true;
    clearError();
    setBusy(true);
    setNotice("");
    try {
      return await task();
    } catch (e) {
      if (sessionRequired && e instanceof RequestError && e.status === 401) forget();
      setError(problem(e));
    } finally {
      active.current = false;
      setBusy(false);
    }
  }
  async function refresh(id = data?.profile.id) {
    await run(async () => {
      try {
        await readState(id);
      } catch (e) {
        if (e instanceof RequestError && [403, 404].includes(e.status)) await readState();
        throw e;
      }
    });
  }
  async function change<T = object>(path: string, body: object, options: ChangeOptions = {}) {
    if (!data) return;
    return run(async () => {
      const response = await request<T>(path, body, data.user.csrf);
      if (options.refresh !== false) {
        // A profile deletion creates a new profile under the same account.
        await readState(path === "profile/delete" ? undefined : data.profile.id);
      }
      if (options.success) setNotice(options.success);
      return response ?? ({} as T);
    });
  }
  function signOut() {
    const user = data?.user ?? enrolling;
    if (!user) return;
    void run(async () => {
      await request("logout", {}, user.csrf);
      forget();
    });
  }
  async function enter(user: User) {
    if (user.mfa_required) {
      setEnrolling(user);
      return;
    }
    setEnrolling(undefined);
    await readState();
  }
  function login(body?: object) {
    void run(async () => {
      await enter(await request<User>(body ? "login" : "demo", body || {}));
    }, false);
  }
  useEffect(() => {
    void run(async () => {
      const session = await request<Session>("session");
      setDemo(session.demo);
      if (!session.user && !session.demo) return;
      await enter(session.user ?? (await request<User>("demo", {})));
    }, false);
    const onHash = () => {
      setError("");
      setPage(pageFromHash());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  useEffect(() => {
    document.title = (data ? page : "Sign in") + " · Family Privacy";
  }, [page, !!data]);
  useEffect(() => {
    if (!notice) return;
    const id = setTimeout(() => setNotice(""), 4800);
    return () => clearTimeout(id);
  }, [notice]);
  // A locked, signed-out or revoked profile must not persist in a background tab.
  const userId = data?.user.id;
  const profileId = data?.profile.id;
  useEffect(() => {
    if (!userId || !profileId) return;
    const validate = async () => {
      if (active.current || document.hidden) return;
      const version = generation.current;
      try {
        const s = await request<Session>("session");
        if (version !== generation.current || active.current) return;
        if (s.user?.id !== userId || s.user.csrf !== data?.user.csrf) {
          forget();
          setError("Session changed. Please sign in again.");
          return;
        }
        if (!data?.profile.owner) {
          await refresh(profileId);
        } else {
          const summary =
            await request<Pick<State, "profiles" | "household" | "mandates">>("household");
          if (version !== generation.current || active.current) return;
          if (!summary.profiles.some((p) => p.id === profileId && p.owner)) {
            forget();
            return;
          }
          setData((current) =>
            current?.profile.id === profileId ? { ...current, ...summary } : current,
          );
        }
      } catch {
        if (version === generation.current && !active.current) {
          forget();
          setError("Could not verify your session. Please sign in again.");
        }
      }
    };
    const timer = setInterval(validate, 60000);
    document.addEventListener("visibilitychange", validate);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", validate);
    };
  }, [userId, profileId, data?.user.csrf]);
  const brokerById = useMemo(() => new Map(data?.brokers.map((b) => [b.id, b])), [data?.brokers]);
  const brokerName = (id: string | null) => (id ? brokerById.get(id)?.name || id : "Household");
  if (enrolling)
    return (
      <Enrollment
        username={enrolling.username}
        busy={busy}
        error={error}
        signOut={signOut}
        begin={(password) =>
          run(() => request<{ secret: string }>("mfa/start", { password }, enrolling.csrf))
        }
        enable={async (otp) => {
          await run(async () => enter(await request<User>("mfa/enable", { otp }, enrolling.csrf)));
        }}
        stop={async () =>
          !!(
            await run(() =>
              request<{ stopped: boolean }>("stop", { stopped: true }, enrolling.csrf),
            )
          )?.stopped
        }
      />
    );
  if (!data && !busy && !demo && location.pathname === "/invite") return <Join />;
  if (!data)
    return (
      <main className="sign-in">
        <section className="panel stack">
          <Brand />
          {busy ? (
            <p role="status">Opening Family Privacy…</p>
          ) : (
            <>
              <h1>Sign in</h1>
              <ErrorNotice text={error} />
              <form
                className="stack"
                onSubmit={(e) => {
                  e.preventDefault();
                  const body = Object.fromEntries(new FormData(e.currentTarget));
                  if (!body.otp) delete body.otp;
                  login(body);
                }}
              >
                <label>
                  Username
                  <input name="username" autoComplete="username" required maxLength={48} />
                </label>
                <label>
                  Password
                  <input
                    type="password"
                    name="password"
                    autoComplete="current-password"
                    required
                    maxLength={256}
                  />
                </label>
                <label>
                  Authenticator code (if enabled)
                  <input
                    name="otp"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    pattern="[0-9]{6}"
                  />
                </label>
                <button className="primary">Sign in</button>
              </form>
              {!demo && (
                <>
                  <a href="/invite">Join with an invitation</a>
                  <StopCode />
                  <FirstRunHelp />
                </>
              )}
              {demo && <button onClick={() => login()}>Open synthetic demo</button>}
            </>
          )}
        </section>
      </main>
    );
  return (
    <AppContext.Provider
      value={{
        data,
        brokerById,
        brokerName,
        go,
        busy,
        change,
        refresh,
        error,
        clearError,
        signOut,
      }}
    >
      <Shell key={data.profile.id} page={page} notice={notice} />
    </AppContext.Provider>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
