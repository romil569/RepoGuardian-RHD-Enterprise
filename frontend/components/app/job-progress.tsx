"use client";

import { Check, Circle, Loader2, Minus, X } from "lucide-react";
import { Button, cx, IconButton } from "@/components/ui";
import type { JobStage } from "@/lib/types";
import { useApp } from "./provider";

function detail(stage: JobStage): string {
  const result = stage.result ?? {};
  const number = (key: string) => (typeof result[key] === "number" ? (result[key] as number) : 0);
  if (typeof result.reason === "string") return result.reason;
  switch (stage.name) {
    case "SYNC_ISSUES": return `${number("issues_added")} new, ${number("issues_updated")} updated`;
    case "SYNC_PULL_REQUESTS": return `${number("pull_requests_added")} new, ${number("pull_requests_updated")} updated`;
    case "SYNC_RELEASES": return `${number("releases_added") + number("releases_updated")} read`;
    case "SYNC_COMMITS": return `${number("commits_added")} new`;
    case "READ_SOURCE": return `${number("files_analyzed")} files, ${number("symbols_indexed")} symbols`;
    case "BUILD_INDEX": return `${number("documents_indexed")} passages`;
    case "ANALYZE": return `${number("open_issues_triaged")} open issues triaged`;
    case "VALIDATE_EVIDENCE": return `${number("checked")} sources checked`;
    default: return "";
  }
}

const ICONS = { DONE: Check, RUNNING: Loader2, WAITING: Circle, FAILED: X, SKIPPED: Minus };
const STATE = { DONE: "done", RUNNING: "in progress", WAITING: "waiting", FAILED: "failed", SKIPPED: "skipped" };

export function JobProgress() {
  const { job, dismissJob, analyze } = useApp();
  if (!job) return null;
  const active = job.status === "QUEUED" || job.status === "RUNNING";
  const failed = job.status === "FAILED";
  const current = job.stages.find((stage) => stage.status === "RUNNING");
  return (
    <section aria-label="Analysis progress" className={cx("card mb-6 overflow-hidden", failed && "border-critical/40")}>
      <div className="flex flex-wrap items-center gap-3 px-4 py-3 sm:px-5">
        <div className="min-w-0 flex-1 basis-56">
          <p role="status" className="font-medium">{active ? `Analyzing ${job.name}` : failed ? `The analysis of ${job.name} stopped` : `Finished analyzing ${job.name}`}</p>
          <p className={cx("text-[13px]", failed ? "text-critical" : "text-muted")}>{failed ? job.error : active ? `${current?.label ?? "Starting"}. You can keep using the app.` : "The pages now show the new results."}</p>
        </div>
        {active && <span className="tabular-nums text-muted">{job.progress}%</span>}
        {failed && <Button small onClick={() => void analyze(job.name).catch(() => undefined)}>Try again</Button>}
        {!active && <IconButton icon={X} label="Dismiss" onClick={dismissJob} />}
      </div>
      {active && <div role="progressbar" aria-label="Analysis" aria-valuenow={job.progress} aria-valuemin={0} aria-valuemax={100} className="h-1 bg-sunken"><div className="h-full bg-accent transition-[width] duration-500" style={{ width: `${job.progress}%` }} /></div>}
      {job.stages.length > 0 && (
        <details className="border-t px-4 py-2 sm:px-5" open={failed}>
          <summary className="cursor-pointer py-1 text-[13px] text-muted hover:text-ink">Steps</summary>
          <ol className="grid gap-x-8 gap-y-1.5 py-2 md:grid-cols-2">
            {job.stages.map((stage) => {
              const Icon = ICONS[stage.status];
              return (
                <li key={stage.name} className="flex items-baseline gap-2 text-[13px]">
                  <Icon role="img" aria-label={STATE[stage.status]} className={cx("h-3.5 w-3.5 shrink-0 self-center", stage.status === "DONE" ? "text-good" : stage.status === "FAILED" ? "text-critical" : stage.status === "RUNNING" && active ? "animate-spin text-accent" : "text-muted")} />
                  <span className={stage.status === "WAITING" ? "text-muted" : undefined}>{stage.label}</span>
                  {stage.result && <span className="text-muted">{detail(stage)}</span>}
                </li>
              );
            })}
          </ol>
        </details>
      )}
    </section>
  );
}
