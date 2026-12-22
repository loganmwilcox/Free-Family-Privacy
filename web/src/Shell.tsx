import { useEffect, useRef, useState } from "react";
import {
  Activity,
  Bell,
  Building2,
  ChartNoAxesColumn,
  Check,
  ChevronDown,
  FlaskConical,
  House,
  LogOut,
  Menu,
  Moon,
  OctagonPause,
  Radio,
  Rocket,
  Settings as Cog,
  Sun,
  Trash2,
  Users,
  X,
  Zap,
} from "lucide-react";
import { pages, useHousehold } from "./api";
import type { Page } from "./api";
import { Brand, ErrorNotice, Note, Success } from "./ui";
import { queue } from "./work";
import { Autopilot } from "./Autopilot";
import { Overview } from "./Overview";
import { Actions, Cases } from "./Cases";
import { Brokers } from "./Brokers";
import { ManagedChecklist } from "./Mandates";
import { Family } from "./Family";
import { Monitoring, Reports } from "./Activity";
import { Settings } from "./Settings";

const sections = {
  Overview,
  Autopilot,
  Family,
  Exposures: Cases,
  Brokers,
  Removals: Cases,
  "Action Center": Actions,
  Monitoring,
  Reports,
  Settings,
};
const icons = {
  Overview: House,
  Autopilot: Rocket,
  Family: Users,
  Exposures: Radio,
  Brokers: Building2,
  Removals: Trash2,
  "Action Center": Zap,
  Monitoring: Activity,
  Reports: ChartNoAxesColumn,
  Settings: Cog,
};
function Sidebar({ current, count, close }: { current: Page; count: number; close?: () => void }) {
  const { data, go } = useHousehold();
  const item = (page: Page) => {
    const Icon = icons[page];
    return (
      <button
        type="button"
        aria-current={current === page ? "page" : undefined}
        key={page}
        onClick={() => {
          go(page);
          close?.();
        }}
      >
        <Icon size={22} />
        {page}
        {page === "Action Center" && !!count && <span className="count">{count}</span>}
      </button>
    );
  };
  return (
    <nav aria-label="Primary">
      <div className="brand-line">
        <Brand />
        {close && (
          <button className="icon quiet" aria-label="Close menu" onClick={close}>
            <X />
          </button>
        )}
      </div>
      {pages.slice(0, -1).map(item)}
      <div className="nav-end">
        {item("Settings")}
        <button
          className="worker-state"
          onClick={() => {
            go("Monitoring");
            close?.();
          }}
        >
          <span
            className={"light " + (data.stopped ? "off" : data.worker.healthy ? "on" : "waiting")}
          />
          {data.stopped
            ? "System stopped"
            : data.worker.healthy
              ? "System online"
              : "Worker offline"}
        </button>
      </div>
    </nav>
  );
}

function Header({ count, openMenu }: { count: number; openMenu: () => void }) {
  const { data, go, refresh, busy, signOut, change } = useHousehold();
  const [managedId, setManagedId] = useState("");
  const managed = data.mandates?.received.find((m) => m.id === managedId);
  const [dropdown, setDropdown] = useState("");
  const [dark, setDark] = useState(() => localStorage.getItem("family-privacy-theme") === "dark");
  const header = useRef<HTMLElement>(null);
  const { profile } = data;
  const initials = profile.name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part.charAt(0))
    .join("")
    .toLocaleUpperCase();
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("family-privacy-theme", dark ? "dark" : "light");
  }, [dark]);
  useEffect(() => {
    const closeOutside = (e: PointerEvent) => {
      if (!header.current?.contains(e.target as Node)) setDropdown("");
    };
    window.addEventListener("pointerdown", closeOutside);
    return () => window.removeEventListener("pointerdown", closeOutside);
  }, []);
  const toggle = (name: string) => setDropdown(dropdown === name ? "" : name);
  return (
    <>
      {managed && <ManagedChecklist mandate={managed} onClose={() => setManagedId("")} />}
      <header
        className="top"
        ref={header}
        onKeyDown={(e) => {
          if (e.key === "Escape") setDropdown("");
        }}
      >
        <button className="menu icon quiet" onClick={openMenu} aria-label="Open menu">
          <Menu />
        </button>
        <div className="switcher">
          <button
            type="button"
            className="quiet"
            aria-expanded={dropdown === "profile"}
            onClick={() => toggle("profile")}
          >
            <House className="home-icon" size={22} />
            <span>{profile.owner ? "My household" : profile.name}</span>
            <ChevronDown size={17} />
          </button>
          {dropdown === "profile" && (
            <div className="dropdown">
              <strong>Viewing profile</strong>
              {data.profiles.map((p) => (
                <button
                  key={p.id}
                  disabled={busy}
                  onClick={() => {
                    setDropdown("");
                    if (p.id !== profile.id) {
                      go("Overview");
                      void refresh(p.id);
                    }
                  }}
                >
                  {p.name}
                  {p.owner ? " · You" : " · Read only"}
                  {profile.id === p.id && <Check />}
                </button>
              ))}
              {data.mandates?.received.map((m) => (
                <button
                  key={m.id}
                  disabled={busy}
                  onClick={() => {
                    setDropdown("");
                    setManagedId(m.id);
                  }}
                >
                  {m.username} · Manage checklist
                </button>
              ))}
              <button
                onClick={() => {
                  setDropdown("");
                  go("Family");
                }}
              >
                <Users />
                Manage profiles
              </button>
            </div>
          )}
        </div>
        <div className="tools">
          {data.demo && (
            <div className="demo">
              <FlaskConical size={17} />
              <span>
                Demo<span className="demo-household"> household</span>
              </span>
            </div>
          )}
          <button
            type="button"
            className="icon"
            aria-label={dark ? "Use light mode" : "Use dark mode"}
            onClick={() => {
              setDropdown("");
              setDark(!dark);
            }}
          >
            {dark ? <Sun /> : <Moon />}
          </button>
          <button
            type="button"
            className="icon bell"
            aria-label={"Action Center, " + count + " pending"}
            onClick={() => {
              setDropdown("");
              go("Action Center");
            }}
          >
            <Bell />
            {!!count && <i />}
          </button>
          <div className="account">
            <button
              className="quiet"
              aria-label={"Account options · " + initials}
              aria-expanded={dropdown === "account"}
              onClick={() => toggle("account")}
            >
              <span className="avatar">{initials}</span>
              <ChevronDown size={17} />
            </button>
            {dropdown === "account" && (
              <div className="dropdown">
                <strong>{data.user.username}</strong>
                <button
                  onClick={() => {
                    go("Settings");
                    setDropdown("");
                  }}
                >
                  <Cog />
                  Settings
                </button>
                {!data.stopped && (
                  <button
                    className="negative"
                    disabled={busy}
                    onClick={() => {
                      setDropdown("");
                      void change("stop", { stopped: true });
                    }}
                  >
                    <OctagonPause />
                    Emergency stop
                  </button>
                )}
                <button disabled={busy} onClick={signOut}>
                  <LogOut />
                  Sign out
                </button>
              </div>
            )}
          </div>
        </div>
      </header>
    </>
  );
}
export function Shell({ page, notice }: { page: Page; notice: string }) {
  const { data, error, clearError, go, busy } = useHousehold();
  const count = queue(data).length;
  const menu = useRef<HTMLDialogElement>(null);
  const PageComponent = sections[page];
  return (
    <>
      <a
        href="#main"
        className="skip"
        onClick={(e) => {
          e.preventDefault();
          document.querySelector("h1")?.focus();
        }}
      >
        Skip to content
      </a>
      <aside>
        <Sidebar current={page} count={count} />
      </aside>
      <dialog
        ref={menu}
        aria-label="Navigation"
        className="mobile-menu"
        onClick={(e) => {
          if (e.target === menu.current) menu.current.close();
        }}
      >
        <Sidebar current={page} count={count} close={() => menu.current?.close()} />
      </dialog>
      <div className="workspace">
        <Header count={count} openMenu={() => menu.current?.showModal()} />
        <main id="main" aria-busy={busy}>
          <ErrorNotice text={error} onClose={clearError} />
          {data.stopped && (
            <Note warning>
              Emergency stop is active.{" "}
              {data.user.admin ? (
                <button className="link" onClick={() => go("Settings")}>
                  Review settings
                </button>
              ) : (
                "An administrator must resume processing."
              )}
            </Note>
          )}
          {!data.profile.owner && (
            <Note>
              Viewing {data.profile.name} with read-only access. Identity fields and approvals are
              private.
            </Note>
          )}
          {data.profile.owner &&
            (data.profile.suspended || (!data.profile.authorized && page !== "Autopilot")) && (
              <Note warning>
                Monitoring is {data.profile.suspended ? "paused" : "awaiting your consent"}.{" "}
                <button className="link" onClick={() => go("Family")}>
                  Profile controls
                </button>
              </Note>
            )}
          <PageComponent key={page} removals={page === "Removals"} />
        </main>
        {notice && <Success>{notice}</Success>}
      </div>
    </>
  );
}
