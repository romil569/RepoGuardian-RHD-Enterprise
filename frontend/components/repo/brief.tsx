"use client";

import { Copy } from "lucide-react";
import { useState } from "react";
import { Loaded, Page, WithRepository } from "@/components/app/page";
import { useApp } from "@/components/app/provider";
import { Badge, Button, Card, PageHeader, RefLink } from "@/components/ui";
import { ago, day } from "@/lib/format";
import type { Brief, Repo } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export function BriefView() {
  return <Page><WithRepository>{(repository) => <WeeklyBrief key={repository.id} repository={repository} />}</WithRepository></Page>;
}

const PARTS = [["releases", "Released"], ["pull_requests_merged", "Merged"], ["issues_closed", "Issues closed"], ["issues_opened", "Issues opened"], ["pull_requests_opened", "Pull requests opened"], ["commits", "Commits"]] as const;

function asMarkdown(repository: Repo, brief: Brief): string {
  const lines = [`# ${repository.full_name}: ${day(brief.period.start)} to ${day(brief.period.end)}`, "", brief.summary];
  const list = (title: string, rows: { title: string; source_url: string | null; github_number: number | null }[]) => rows.length && lines.push("", `## ${title}`, ...rows.map((row) => `- ${row.github_number ? `#${row.github_number} ` : ""}${row.title}${row.source_url ? ` (${row.source_url})` : ""}`));
  list("Needs attention", brief.needs_attention);
  for (const [key, title] of PARTS) list(title, brief[key]);
  return lines.join("\n");
}

function WeeklyBrief({ repository }: { repository: Repo }) {
  const { version } = useApp();
  const brief = useApi<Brief>(`/api/repositories/${repository.id}/brief/weekly`, version);
  const [copied, setCopied] = useState<string | null>(null);
  const copy = (data: Brief) => navigator.clipboard.writeText(asMarkdown(repository, data)).then(() => setCopied("Copied"), () => setCopied("Could not copy"));
  return (
    <>
    <PageHeader title="Weekly brief" description={brief.data ? `${day(brief.data.period.start)} to ${day(brief.data.period.end)}, based on data from ${ago(repository.last_synced_at)}` : "What happened in the last seven days"} actions={<Button icon={Copy} disabled={!brief.data} onClick={() => brief.data && void copy(brief.data)}><span aria-live="polite">{copied ?? "Copy as Markdown"}</span></Button>} />
    <Loaded from={brief} rows={8}>
      {(data) => (
        <>
          <p className="mb-6 max-w-3xl text-lg leading-relaxed">{data.summary}</p>
          <div className="grid gap-5 lg:grid-cols-2">
            {data.needs_attention.length > 0 && <Card title="Needs attention" className="lg:col-span-2"><ul className="divide-y">{data.needs_attention.map((item) => <li key={item.source_id} className="flex gap-3 px-4 py-3 sm:px-5"><span className="w-16 shrink-0"><Badge code={item.priority} /></span><div className="min-w-0"><RefLink item={item} /><p className="text-muted">{item.why}</p></div></li>)}</ul></Card>}
            {PARTS.filter(([key]) => data[key].length > 0).map(([key, title]) => <Card key={key} title={title}><ul className="space-y-2 px-4 pb-4 pt-1 sm:px-5">{data[key].map((item, index) => <li key={index} className="flex justify-between gap-4"><RefLink item={item} /><span className="shrink-0 text-[13px] text-muted">{ago(item.at)}</span></li>)}</ul></Card>)}
          </div>
        </>
      )}
    </Loaded>
    </>
  );
}
