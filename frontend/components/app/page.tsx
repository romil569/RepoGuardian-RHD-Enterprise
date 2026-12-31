"use client";

import type { ReactNode } from "react";
import { Badge, Button, Card, Empty, Failure, Loading, Outside, PageHeader } from "@/components/ui";
import type { ApiError } from "@/lib/api";
import { ago, count, words } from "@/lib/format";
import type { Issue, Repo } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { JobProgress } from "./job-progress";
import { useApp } from "./provider";

export function Page({ children }: { children: ReactNode }) {
  return <div className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-6 lg:py-8"><JobProgress />{children}</div>;
}

/** Waits for a repository that has data, and explains what to do when there is none. */
export function WithRepository({ children }: { children: (repository: Repo) => ReactNode }) {
  const { repositories, repository, setConnecting, analyze, job } = useApp();
  if (!repositories) return <Loading />;
  if (!repository) return <Empty title="No repository is connected" action={<Button tone="primary" onClick={() => setConnecting(true)}>Connect a repository</Button>}>This page shows results for one repository.</Empty>;
  if (!repository.last_synced_at) {
    const busy = job?.status === "RUNNING" || job?.status === "QUEUED";
    if (busy && job.stages.some((stage) => stage.name === "SYNC_ISSUES" && stage.status === "DONE")) return <FirstResults repository={repository} read={job.stages.filter((stage) => stage.status === "DONE").length} />;
    return <Empty title={busy ? "The first analysis is running" : `${repository.full_name} has not been analyzed`} action={!busy && <Button tone="primary" onClick={() => void analyze(repository.full_name)}>Analyze it now</Button>}>{busy ? "Results appear here as soon as it finishes." : "Run an analysis to read its issues, pull requests and source."}</Empty>;
  }
  return <>{children(repository)}</>;
}

/** What the first analysis has found so far. Judgements such as release readiness wait until everything is read. */
function FirstResults({ repository, read }: { repository: Repo; read: number }) {
  const issues = useApi<Issue[]>(`/api/repositories/${repository.id}/issues`, Math.min(read, 3));
  const open = (issues.data ?? []).filter((issue) => issue.state === "OPEN").sort((a, b) => b.priority_score - a.priority_score);
  return (
    <>
      <PageHeader title="First results" description="The open issues are read and sorted. Pull requests, code and the full report follow in a moment." />
      <Card title={issues.data ? count(open.length, "open issue") : "Open issues"}>
        <Loaded from={issues} rows={8}>
          {() => open.length === 0 ? <Empty title="No open issue">The other results appear here as soon as they are ready.</Empty> : (
            <ul className="divide-y">
              {open.slice(0, 10).map((issue) => (
                <li key={issue.id} className="flex items-start gap-3 px-4 py-3 sm:px-5">
                  <span className="w-16 shrink-0 pt-0.5"><Badge code={issue.priority} /></span>
                  <span className="min-w-0 flex-1 break-words"><Outside href={issue.html_url}>{issue.title} #{issue.github_issue_number}</Outside><span className="mt-0.5 block text-[13px] text-muted">{words(issue.classification)}, opened {ago(issue.created_at)}</span></span>
                </li>
              ))}
            </ul>
          )}
        </Loaded>
      </Card>
    </>
  );
}

/** The three states every panel has: loading, failed, ready. */
export function Loaded<T>({ from, children, rows }: { from: { data?: T; error?: ApiError; reload: () => void }; children: (data: T) => ReactNode; rows?: number }) {
  if (from.data !== undefined) return <>{children(from.data)}</>;
  if (from.error) return <div className="p-4"><Failure error={from.error} retry={from.reload} /></div>;
  return <Loading rows={rows} />;
}
