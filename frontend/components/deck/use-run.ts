"use client";

import { useMemo, useState } from "react";
import type { HdrItem, HdrLog, HdrSession } from "@/lib/types";

export type Stage = 0 | 1 | 2 | 3 | 4;
export type Entry = HdrLog;
export type Beamed = "idle" | "working" | "failed" | "proven" | "stopped" | "lost";
export const STAGES = ["Plan", "Failing test", "Fix", "Tests pass", "Commit"] as const;
export const isDone = (item: HdrItem) => item.status === "FIXED" || item.status === "DOCS_FIXED";
/** "42 passed in 1.31s" gives 42. */
export const passed = (summary?: string | null) => Number(/(\d+) passed/.exec(summary ?? "")?.[1] ?? 0);

export type Send = (action: string, body?: unknown) => Promise<boolean>;

/** What the deck shows for a session, and what its buttons do. */
export function useRun(session: HdrSession, send: Send, busy: boolean, gone: boolean) {
  const { phase, plan_only: plan, findings, log } = session;
  const lost = gone || !!session.lost;
  const [picked, setPicked] = useState<string[] | null>(null);
  const [tests, setTests] = useState(false);
  const [view, setView] = useState<Stage | null>(null);
  const [seen, setSeen] = useState({ key: "", surge: 0, phase });

  const fixable = useMemo(() => findings.filter((item) => item.category === "FIXABLE"), [findings]);
  const open = useMemo(() => fixable.filter((item) => !isDone(item)), [fixable]);
  const current = phase === "working" || phase === "commit" || phase === "stopped" || phase === "gaveup";
  const item = current ? findings.find((entry) => entry.id === session.chosen[session.at]) : undefined;
  const docs = !!item?.docs, stage = session.stage as Stage;
  const proven = !!item && !docs && phase === "commit";

  // A new step always shows itself. The surge of the beam runs once, when tests prove a fix.
  const key = `${phase}-${item?.id}-${stage}-${session.attempt}`;
  if (seen.key !== key) { setSeen({ key, phase, surge: seen.surge + (proven && seen.key && seen.phase !== "commit" ? 1 : 0) }); if (view !== null) setView(null); if (phase !== "choose" && picked) setPicked(null); }

  return useMemo(() => {
    const suggested = open.slice(0, 2).map((entry) => entry.id);
    const chosen = phase === "choose" ? (picked ?? suggested).filter((id) => open.some((entry) => entry.id === id)) : session.chosen;
    const needsTests = !plan && chosen.some((id) => !fixable.find((entry) => entry.id === id)?.docs);
    const shown: Stage = view ?? stage;
    /** The stage whose test fails right now: the new test, or all tests after a fix that did not work. */
    const failing: Stage | null = phase === "gaveup" ? (item?.tries.length ? 3 : 1) : phase === "working" && session.failing && (stage === 1 || stage === 3) ? stage : null;
    const beam: Beamed = lost ? "lost" : failing !== null ? "failed" : proven ? "proven" : phase === "working" || phase === "sorting" ? "working" : phase === "stopped" ? "stopped" : "idle";
    const follows = session.at + 1 < session.chosen.length ? `Go on with ${session.chosen[session.at + 1]}` : "Show the report";
    const count = chosen.length, things = plan ? (count === 1 ? "plan" : "plans") : count === 1 ? "fix" : "fixes";
    const approve = lost ? null : phase === "choose" ? (plan ? `Show ${count} ${things}` : `Approve ${count} ${things}`) : phase === "commit" ? "Approve commit" : phase === "gaveup" || phase === "stopped" ? follows : phase === "undone" ? "Show the report" : null;
    const minutes = session.seconds !== null && session.seconds >= 60 ? `, ${Math.floor(session.seconds / 60)} min` : "";
    const step = docs && stage === 2 ? "Writing the change" : ["Running all tests before the fix", "Proving the bug", session.attempt > 1 ? `Writing try ${session.attempt} of ${session.max_attempts}` : "Writing the smallest fix", "Running all tests", "Committing locally"][stage];
    const status = lost ? "Connection lost" : { connecting: "Connecting", refused: "Not connected", sorting: `Reading findings${session.sorting ? `, ${session.sorting.done + 1} of ${session.sorting.total}` : ""}${minutes}`, choose: "Waiting for your choice", commit: "Waiting for your approval", stopped: "Stopped by you", gaveup: item?.tries.length ? `Stopped after ${item.tries.length} ${item.tries.length === 1 ? "try" : "tries"}` : "Stopped without a fix", undone: "Undone", plans: "Plans are ready", report: "Finished", working: step + minutes }[phase];
    const hasCode = !!item && (docs ? shown === 2 && !!(item.whole || item.diff) : (phase === "gaveup" && item.tries.length > 0) || (phase !== "stopped" && phase !== "gaveup" && shown >= 1 && shown <= 3));
    const done = findings.filter(isDone), waits = phase === "choose" && (count === 0 || (needsTests && !tests));
    return {
      session, phase, plan, item, docs, stage, shown, stageName: STAGES[shown], proven, failing, beam, approve, status, hasCode, chosen, fixable, open, done, log, lost, surge: seen.surge, attempt: session.attempt, at: session.at, busy,
      rest: findings.filter((entry) => entry.category !== "FIXABLE" && entry.category !== "NOT_READ"), unread: findings.filter((entry) => entry.category === "NOT_READ"), needsTests, tests, setTests,
      canApprove: !!approve && !waits && !busy, canStop: (phase === "working" || phase === "commit" || phase === "sorting") && !lost && !busy, canUndo: done.length > 0 && !lost && !busy && ["choose", "stopped", "gaveup", "report", "undone"].includes(phase), canRedo: phase === "undone" && !lost && !busy,
      toggle: (id: string) => { if (phase === "choose") setPicked(open.map((entry) => entry.id).filter((entry) => (entry === id ? !chosen.includes(id) : chosen.includes(entry)))); },
      look: (to: Stage) => setView(to === stage ? null : to),
      act: (action: "approve" | "stop" | "undo" | "redo" | "again" | "read-more" | "careful") => {
        if (action !== "approve") return void send(action);
        if (phase === "choose") return void send("approve", { ids: chosen, run_tests: needsTests && tests });
        if (phase === "commit" && item) return void send("commit", { id: item.id, print: item.print });
        void send("next");
      }
    };
  }, [session, phase, plan, item, docs, stage, view, proven, lost, picked, tests, fixable, open, findings, log, seen.surge, busy, send]);
}
export type Run = ReturnType<typeof useRun>;
