import { useEffect, useId, useRef, useState } from "react";
import type { ReactNode, ComponentProps } from "react";
import {
  AlertCircle,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircleCheck,
  Search,
  X,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { title, useHousehold } from "./api";

export function Brand() {
  return (
    <div className="brand">
      <img src="/shield.svg" width="36" height="40" alt="" />
      Family Privacy
    </div>
  );
}
export function PageTitle({
  title,
  sub,
  children,
}: {
  title: string;
  sub?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div className="page-title">
      <div>
        <h1 tabIndex={-1}>{title}</h1>
        {sub && <div className="subtitle">{sub}</div>}
      </div>
      {children && <div className="buttons">{children}</div>}
    </div>
  );
}
export function Panel({
  title,
  action,
  children,
  className = "",
}: {
  title?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={"panel " + className}>
      {title && (
        <div className="panel-title">
          <h2>{title}</h2>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}
export function Note({ children, warning = false }: { children: ReactNode; warning?: boolean }) {
  return <div className={warning ? "note caution" : "note"}>{children}</div>;
}
export function ErrorNotice({ text, onClose }: { text: string; onClose?: () => void }) {
  return text ? (
    <div role="alert" className="error">
      <AlertCircle />
      {text}
      {onClose && (
        <button type="button" className="icon quiet" onClick={onClose} aria-label="Dismiss error">
          <X />
        </button>
      )}
    </div>
  ) : null;
}
export function Tile({ icon: Icon, color = "blue" }: { icon: LucideIcon; color?: string }) {
  return (
    <span className={"tile " + color}>
      <Icon aria-hidden="true" />
    </span>
  );
}
export function Pill({ status, children }: { status: string; children?: ReactNode }) {
  const color = [
    "verified",
    "completed",
    "done",
    "healthy",
    "idle",
    "approved",
    "active",
    "committed",
    "online",
    "suppression_confirmed",
    "no_record",
    "resolved",
  ].includes(status)
    ? "green"
    : [
          "confirmed",
          "reappeared",
          "high",
          "dead",
          "denied",
          "broken",
          "failed",
          "stopped",
          "bounced",
        ].includes(status)
      ? "red"
      : [
            "manual",
            "review",
            "limited",
            "possible",
            "restricted",
            "medium",
            "pending",
            "suspended",
            "paused",
            "first_check",
            "unverified",
            "needs_you",
            "uncertain",
          ].includes(status)
        ? "gold"
        : [
              "verifying",
              "prepared",
              "submitted",
              "running",
              "authorized",
              "staged",
              "sent",
              "acknowledged",
            ].includes(status)
          ? "blue"
          : "gray";
  return <span className={"pill " + color}>{children ?? title(status)}</span>;
}
export function Check({ children, ...props }: Omit<ComponentProps<"input">, "type">) {
  return (
    <label className="check">
      <input type="checkbox" {...props} />
      <span>{children}</span>
    </label>
  );
}
export function Choice({ children, ...props }: ComponentProps<"select">) {
  return (
    <span className="choice">
      <select {...props}>{children}</select>
      <ChevronDown size={16} aria-hidden="true" />
    </span>
  );
}
export function SearchBox({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (v: string) => void;
  placeholder: string;
}) {
  return (
    <label className="search">
      <Search size={18} aria-hidden="true" />
      <input
        type="search"
        aria-label={placeholder}
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}
export function BrokerSelect({
  value,
  onChange,
  excludeSynthetic = false,
  required = false,
}: {
  value: string;
  onChange: (id: string) => void;
  excludeSynthetic?: boolean;
  required?: boolean;
}) {
  const { data } = useHousehold();
  return (
    <label>
      Broker
      <Choice required={required} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="" disabled>
          Select a broker
        </option>
        {data.brokers
          .filter((b) => !excludeSynthetic || b.tier !== "Synthetic")
          .map((b) => (
            <option value={b.id} key={b.id}>
              {b.name}
              {b.domains?.[0] ? " · " + b.domains[0] : ""}
              {b.tier === "Synthetic" ? " · Demo" : ""}
            </option>
          ))}
      </Choice>
    </label>
  );
}
export function Row({
  icon,
  title,
  detail,
  end,
  onClick,
}: {
  icon?: ReactNode;
  title: ReactNode;
  detail?: ReactNode;
  end?: ReactNode;
  onClick?: () => void;
}) {
  const content = (
    <>
      {icon}
      <span className="row-body">
        <strong>{title}</strong>
        {detail && <span className="muted">{detail}</span>}
      </span>
      {end}
      {onClick && (
        <span className="row-arrow">
          <ChevronRight size={17} />
        </span>
      )}
    </>
  );
  return onClick ? (
    <button type="button" className="row" onClick={onClick}>
      {content}
    </button>
  ) : (
    <div className="row">{content}</div>
  );
}
export function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="facts">
      {items.map(([key, value]) => (
        <div key={key}>
          <dt>{key}</dt>
          <dd>{value ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}
export function Tabs<T extends string>({
  values,
  current,
  onSelect,
}: {
  values: readonly T[];
  current: T;
  onSelect: (s: T) => void;
}) {
  return (
    <div className="tabs">
      {values.map((v) => (
        <button type="button" key={v} aria-pressed={v === current} onClick={() => onSelect(v)}>
          {v}
        </button>
      ))}
    </div>
  );
}
export function PageList<T>({
  items,
  render,
  limit = 15,
  empty = "No matching records.",
}: {
  items: T[];
  render: (entry: T) => ReactNode;
  limit?: number;
  empty?: string;
}) {
  const [position, setPosition] = useState(0);
  const start = Math.max(0, Math.min(position, Math.floor((items.length - 1) / limit) * limit));
  if (items.length === 0) return <Empty>{empty}</Empty>;
  return (
    <>
      <div className="rows">{items.slice(start, start + limit).map(render)}</div>
      {items.length > limit && (
        <div className="pager">
          <span>
            {start + 1}–{Math.min(start + limit, items.length)} of {items.length.toLocaleString()}
          </span>
          <button
            type="button"
            className="icon"
            disabled={!start}
            onClick={() => setPosition(start - limit)}
            aria-label="Previous page"
          >
            <ChevronLeft />
          </button>
          <button
            type="button"
            className="icon"
            disabled={start + limit >= items.length}
            onClick={() => setPosition(start + limit)}
            aria-label="Next page"
          >
            <ChevronRight />
          </button>
        </div>
      )}
    </>
  );
}
export function Modal({
  title,
  subtitle,
  onClose,
  children,
}: {
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const id = useId();
  const { error, clearError, busy } = useHousehold();
  const close = () => {
    if (!busy) {
      clearError();
      onClose();
    }
  };
  useEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={dialog}
      aria-labelledby={id}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
    >
      <header className="modal-title">
        <div>
          <h2 id={id}>{title}</h2>
          {subtitle && <p>{subtitle}</p>}
        </div>
        <button
          type="button"
          disabled={busy}
          className="icon quiet"
          aria-label="Close"
          onClick={close}
        >
          <X />
        </button>
      </header>
      <div className="modal-body stack">
        <ErrorNotice text={error} onClose={clearError} />
        {children}
      </div>
    </dialog>
  );
}
export function Confirmation({
  title,
  children,
  button = "Confirm",
  onCancel,
  onConfirm,
  destructive = false,
}: {
  title: string;
  children: ReactNode;
  button?: string;
  onCancel: () => void;
  onConfirm: () => void;
  destructive?: boolean;
}) {
  const { busy } = useHousehold();
  return (
    <Modal title={title} onClose={onCancel}>
      {children}
      <div className="buttons end">
        <button type="button" onClick={onCancel} disabled={busy}>
          Cancel
        </button>
        <button className={destructive ? "danger" : "primary"} disabled={busy} onClick={onConfirm}>
          {button}
        </button>
      </div>
    </Modal>
  );
}
export function Success({ children }: { children: ReactNode }) {
  return (
    <div role="status" className="success">
      <CircleCheck size={18} />
      {children}
    </div>
  );
}
