"use client";

import type { ReactNode } from "react";
import { Button, Empty, Failure, Loading } from "@/components/ui";
import type { ApiError } from "@/lib/api";
import type { Repo } from "@/lib/types";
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
    return <Empty title={busy ? "The first analysis is running" : `${repository.full_name} has not been analyzed`} action={!busy && <Button tone="primary" onClick={() => void analyze(repository.full_name)}>Analyze it now</Button>}>{busy ? "Results appear here as soon as it finishes." : "Run an analysis to read its issues, pull requests and source."}</Empty>;
  }
  return <>{children(repository)}</>;
}

/** The three states every panel has: loading, failed, ready. */
export function Loaded<T>({ from, children, rows }: { from: { data?: T; error?: ApiError; reload: () => void }; children: (data: T) => ReactNode; rows?: number }) {
  if (from.data !== undefined) return <>{children(from.data)}</>;
  if (from.error) return <div className="p-4"><Failure error={from.error} retry={from.reload} /></div>;
  return <Loading rows={rows} />;
}
