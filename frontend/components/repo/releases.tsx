"use client";

import { Loaded, Page, WithRepository } from "@/components/app/page";
import { useApp } from "@/components/app/provider";
import { Badge, Card, Empty, Outside, PageHeader, RefLink, StateIcon } from "@/components/ui";
import { count, day } from "@/lib/format";
import type { Readiness, Release, Repo } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export function ReleasesView() {
  return <Page><WithRepository>{(repository) => <Releases key={repository.id} repository={repository} />}</WithRepository></Page>;
}

const ORDER = ["BLOCKER", "ATTENTION", "UNKNOWN", "OK"];

function Releases({ repository }: { repository: Repo }) {
  const { version } = useApp();
  const readiness = useApi<Readiness>(`/api/repositories/${repository.id}/readiness`, version);
  const releases = useApi<Release[]>(`/api/repositories/${repository.id}/releases`, version);
  return (
    <>
      <PageHeader title="Releases" description="What stands between the current code and a release you can stand behind." />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Card title="Release checklist" action={readiness.data && <Badge code={readiness.data.state} />}>
          <Loaded from={readiness} rows={7}>
            {(data) => (
              <>
                <p className="px-4 pb-3 text-muted sm:px-5">{data.summary}</p>
                <ul className="divide-y border-t">
                  {[...data.checks].sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status)).map((check) => (
                    <li key={check.name} className="flex gap-3 px-4 py-3 sm:px-5"><StateIcon state={check.status} /><div className="min-w-0"><p className="font-medium">{check.name}</p><p className="text-muted">{check.summary}</p>
                      {check.status !== "OK" && check.evidence.length > 0 && <ul className="mt-1.5 space-y-1 text-[13px]">{check.evidence.slice(0, 5).map((item, index) => <li key={index}><RefLink item={item} /></li>)}{check.evidence.length > 5 && <li className="text-muted">and {check.evidence.length - 5} more</li>}</ul>}</div></li>
                  ))}
                </ul>
                <p className="border-t px-4 py-3 text-[13px] text-muted sm:px-5">{data.limitations.join(" ")}</p>
              </>
            )}
          </Loaded>
        </Card>
        <div className="space-y-5">
          {readiness.data?.since_last_release && <Card title="Since the last release"><p className="px-4 pb-4 sm:px-5">{readiness.data.since_last_release.commits_capped && "At least "}{count(readiness.data.since_last_release.commits, "commit")} and {readiness.data.since_last_release.merged_capped && "at least "}{count(readiness.data.since_last_release.merged_pull_requests, "merged pull request")}.{readiness.data.since_last_release.merged_capped && " Only part of the history was read."}</p>{readiness.data.since_last_release.items.length > 0 && <ul className="space-y-1 px-4 pb-4 sm:px-5">{readiness.data.since_last_release.items.slice(0, 8).map((item, index) => <li key={index}><RefLink item={item} /></li>)}</ul>}</Card>}
          <Card title="Published">
            <Loaded from={releases}>
              {(data) => data.length === 0 ? <Empty title="No releases yet" /> : <ul className="divide-y">{data.slice(0, 15).map((item) => <li key={item.id} className="px-4 py-3 sm:px-5"><div className="flex justify-between gap-3"><Outside href={item.html_url} className="font-medium">{item.tag}</Outside><span className="shrink-0 text-[13px] text-muted">{day(item.published_at)}</span></div>{item.body && <p className="line-clamp-3 whitespace-pre-line text-[13px] text-muted">{item.body}</p>}</li>)}</ul>}
            </Loaded>
          </Card>
        </div>
      </div>
    </>
  );
}
