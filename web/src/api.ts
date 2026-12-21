import { createContext, useContext } from "react";
import type { State, Broker } from "./contracts";

export const pages = [
  "Overview",
  "Autopilot",
  "Family",
  "Exposures",
  "Brokers",
  "Removals",
  "Action Center",
  "Monitoring",
  "Reports",
  "Settings",
] as const;
export type Page = (typeof pages)[number];

export class RequestError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function request<T>(
  path: string,
  body?: object,
  csrf?: string,
  signal?: AbortSignal,
): Promise<T> {
  const headers = new Headers({ Accept: "application/json" });
  if (csrf) headers.set("X-CSRF-Token", csrf);
  if (body && !(body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch("/api/" + path, {
    credentials: "same-origin",
    mode: "same-origin",
    signal,
    redirect: "error",
    cache: "no-store",
    method: body ? "POST" : "GET",
    headers,
    body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
  });
  const data = response.status === 204 ? {} : await response.json();
  if (!response.ok) {
    const fallback =
      response.status === 422
        ? "Check the required fields and try again."
        : "The request could not be completed.";
    throw new RequestError(
      response.status,
      typeof data?.detail === "string" ? data.detail : fallback,
    );
  }
  return data;
}

export function problem(e: unknown) {
  return e instanceof RequestError
    ? e.message
    : "Unable to reach Family Privacy. Check the server and refresh before retrying.";
}

export type ChangeOptions = { refresh?: boolean; success?: string };
type Workspace = {
  data: State;
  brokerById: Map<string, Broker>;
  brokerName: (id: string | null) => string;
  go: (page: Page) => void;
  busy: boolean;
  change: <T = object>(
    path: string,
    body: object,
    options?: ChangeOptions,
  ) => Promise<T | undefined>;
  refresh: (id?: string) => Promise<void>;
  error: string;
  clearError: () => void;
  signOut: () => void;
};
export const AppContext = createContext<Workspace | null>(null);
export function useHousehold() {
  const app = useContext(AppContext);
  if (!app) throw new Error("Workspace not loaded");
  return app;
}
export function quantity(value: number | undefined, unit: string) {
  if (value == null) return "—";
  return `${value.toLocaleString()} ${unit}${value === 1 ? "" : "s"}`;
}
export function duration(seconds?: number) {
  if (!seconds || seconds % 60) return quantity(seconds, "second");
  return seconds % 3600 ? quantity(seconds / 60, "minute") : quantity(seconds / 3600, "hour");
}
export function title(text?: string | null) {
  if (!text) return "—";
  return text
    .replaceAll("_", " ")
    .replace(/\burl\b/gi, "URL")
    .replaceAll(".", " · ")
    .replace(/^[a-z]/, (s) => s.toUpperCase());
}
export function timestamp(at?: number | null) {
  return at
    ? new Date(at * 1000).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        year: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })
    : "—";
}
export function profileBlocked(data: State, broker?: string | null) {
  return (
    data.stopped ||
    !data.profile.owner ||
    data.profile.suspended ||
    !data.profile.authorized ||
    (!!broker && data.paused_brokers.includes(broker))
  );
}
