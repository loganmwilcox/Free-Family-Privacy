import {
  BadgeCheck,
  Clock,
  FileQuestion,
  Fingerprint,
  Mail,
  Radio,
  ScanSearch,
  ShieldCheck,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { title } from "./api";
import type { Case, State, Task } from "./contracts";

export function exposed(c: Case) {
  return ["confirmed", "reappeared"].includes(c.exposure);
}

export const actionNames: Record<string, string> = {
  approve: "Approve removal",
  submit: "Simulate submission",
  confirm: "Process confirmation",
  verify: "Check for absence",
  relist: "Simulate reappearance",
  revoke: "Revoke approval",
  dispute: "Report false positive",
  dismiss: "Dismiss task",
  report: "Report missed exposure",
  marked_drafted: "Record draft",
  marked_acknowledged: "Record delivery receipt",
  marked_no_record: "Record no-record claim",
  marked_submitted: "Record manual submission",
  marked_confirmed: "Record broker reply",
  marked_unanswered: "No answer. Ask again",
};
type WorkItem = { label: string; icon: LucideIcon; color: string; rank: number };
export function caseWork(c: Case): WorkItem | null {
  if (c.exposure === "reappeared" && c.progress === "manual")
    return { label: "Review returned listing", icon: Radio, color: "red", rank: 0 };
  if (c.progress === "drafted")
    return { label: "Review draft", icon: Mail, color: "blue", rank: 2 };
  if (c.actions.includes("approve"))
    return { label: "Approve removal", icon: ShieldCheck, color: "green", rank: 1 };
  if (c.actions.includes("submit"))
    return { label: "Simulate submission", icon: BadgeCheck, color: "blue", rank: 1 };
  if (c.actions.includes("confirm"))
    return { label: "Process confirmation", icon: Mail, color: "blue", rank: 1 };
  if (c.actions.includes("verify"))
    return {
      label: c.verification === "first_check" ? "Repeat absence check" : "Check for absence",
      icon: ScanSearch,
      color: "violet",
      rank: 2,
    };
  if (["dismissed", "completed"].includes(c.progress)) return null;
  if (c.progress === "review" || c.exposure === "possible")
    return { label: "Review potential match", icon: Radio, color: "red", rank: 3 };
  if (c.progress === "manual" || c.progress === "suspended" || c.progress === "prepared")
    return { label: "Review manually", icon: Fingerprint, color: "violet", rank: 4 };
  return null;
}
export type Work = WorkItem & {
  id: string;
  broker: string | null;
  task?: Task;
  finding?: Case;
  mail?: boolean;
};
export function queue(data: State): Work[] {
  const output: Work[] = [];
  // A reviewed multi-brand disclosure produces one approval. Observation and
  // verification tasks remain independent for each brand after dispatch.
  const mail = data.profile.owner && data.autopilot;
  const mailIssue =
    mail && (mail.mailbox === "failed" || mail.review || mail.held_routes || mail.counts.review);
  if (mail && mailIssue) {
    output.push({
      id: "autopilot-review",
      mail: true,
      broker: null,
      icon: Mail,
      color: "gold",
      rank: 0,
      label:
        mail.mailbox === "failed"
          ? "Reconnect privacy mailbox"
          : mail.review || mail.held_routes
            ? "Review mail authorization"
            : "Review mail responses and delivery (" + mail.counts.review + ")",
    });
  }
  const assigned = new Set(
    data.tasks.filter((t) => t.status === "open" && t.browser && t.case_id).map((t) => t.case_id),
  );
  const proposed = new Set<string>();
  for (const c of data.cases) {
    if (assigned.has(c.id)) continue;
    if (
      c.preview?.token &&
      c.preview.scope.length > 1 &&
      ["prepared", "authorized"].includes(c.progress)
    ) {
      if (proposed.has(c.preview.token)) continue;
      proposed.add(c.preview.token);
    }
    const item = caseWork(c);
    if (item) output.push({ ...item, id: c.id, broker: c.broker_id, finding: c });
  }
  for (const task of data.tasks) {
    if (task.status !== "open" || (mailIssue && task.kind === "autopilot_reply")) continue;
    if (task.browser && !["attention", "uncertain", "waiting"].includes(task.browser.state))
      continue;
    if (
      ["recheck", "drop_check_45", "drop_verify_90"].includes(task.kind) &&
      task.due_at &&
      task.due_at > Date.now() / 1000
    )
      continue;
    output.push({
      label: task.browser
        ? task.browser.state === "waiting"
          ? "Approve agent request"
          : "Browser · " + title(task.browser.result || task.browser.state)
        : task.kind === "confirm"
          ? "Open the emailed confirmation link"
          : task.kind === "drop_check_45"
            ? "Check DROP status at 45 days"
            : task.kind === "drop_verify_90"
              ? "Recheck DROP listings at 90 days"
              : title(task.kind),
      icon: task.due_at ? Clock : FileQuestion,
      color: task.due_at ? "gold" : "blue",
      rank:
        ["uncertain", "waiting"].includes(task.browser?.state || "") ||
        (task.due_at && task.due_at <= Date.now() / 1000)
          ? 0
          : ["check_review", "additional_exposure"].includes(task.kind)
            ? 1
            : 4,
      id: task.id,
      broker: task.broker_id,
      task,
    });
  }
  return output.sort((a, b) => a.rank - b.rank);
}
