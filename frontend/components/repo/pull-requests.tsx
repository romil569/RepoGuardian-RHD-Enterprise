"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { Loaded, Page, WithRepository } from "@/components/app/page";
import { useApp } from "@/components/app/provider";
import { Badge, Card, Dialog, Empty, Outside, PageHeader, Segments } from "@/components/ui";
import { ago, count, words } from "@/lib/format";
import type { PrRisk, PullRequest, Repo } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export function PullRequestsView() {
  return <Page><WithRepository>{(repository) => <PullRequests key={repository.id} repository={repository} />}</WithRepository></Page>;
}

function PullRequests({ repository }: { repository: Repo }) {
  const { version } = useApp();
  const router = useRouter();
  const number = useSearchParams().get("pr");
  const pulls = useApi<PullRequest[]>(`/api/repositories/${repository.id}/pull-requests`, version);
  const [state, setState] = useState<"OPEN" | "MERGED" | "CLOSED">("OPEN");
  const rows = (pulls.data ?? []).filter((item) => item.state === state).sort((a, b) => (b.risk_score ?? 0) - (a.risk_score ?? 0));
  const total = (value: string) => pulls.data?.filter((item) => item.state === value).length;
  const selected = pulls.data?.find((item) => String(item.github_pr_number) === number);
  return (
    <>
      <PageHeader title="Pull requests" description="Open pull requests, riskiest first. Risk comes from the files that changed and the code that depends on them." />
      <div className="mb-3"><Segments label="Pull request state" value={state} onChange={setState} options={[{ value: "OPEN", label: `Open ${total("OPEN") ?? ""}` }, { value: "MERGED", label: `Merged ${total("MERGED") ?? ""}` }, { value: "CLOSED", label: `Closed ${total("CLOSED") ?? ""}` }]} /></div>
      <Card>
        <Loaded from={pulls}>
          {() => rows.length === 0 ? <Empty title={`No ${state.toLowerCase()} pull requests`} /> : (
            <ul className="divide-y">
              {rows.map((item) => (
                <li key={item.id}>
                  <button type="button" onClick={() => router.replace(`/pull-requests?pr=${item.github_pr_number}`, { scroll: false })} className="row-link flex w-full items-start gap-3 px-4 py-3 text-left sm:px-5">
                    <span className="w-20 shrink-0 pt-0.5"><Badge code={item.risk_level ?? item.state}>{item.risk_level ? `${words(item.risk_level)} risk` : words(item.state)}</Badge></span>
                    <span className="min-w-0 flex-1"><span className="block break-words font-medium">{item.title} <span className="font-normal text-muted">#{item.github_pr_number}</span></span><span className="text-[13px] text-muted">{item.author && `By ${item.author}, `}updated {ago(item.updated_at)}{item.changed_files !== null && `, ${count(item.changed_files, "file")}`}{item.is_draft && ", draft"}</span></span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Loaded>
      </Card>
      <Dialog side="right" title={`Pull request #${number}`} open={Boolean(selected)} onClose={() => router.replace("/pull-requests", { scroll: false })}>{selected && <Detail key={selected.id} repository={repository} pull={selected} />}</Dialog>
    </>
  );
}

function Detail({ repository, pull }: { repository: Repo; pull: PullRequest }) {
  const risk = useApi<PrRisk>(`/api/v4/pr/${repository.id}/${pull.github_pr_number}/risk`);
  return (
    <div className="space-y-6 p-5">
      <div><h3 className="text-lg leading-snug">{pull.title}</h3><p className="mt-1 text-[13px] text-muted">{words(pull.state)}, by {pull.author ?? "an unknown user"}. <Outside href={pull.html_url}>View on GitHub</Outside></p></div>
      {pull.body && <p className="max-h-48 overflow-y-auto whitespace-pre-wrap break-words rounded-lg bg-sunken p-3 text-[13px]">{pull.body}</p>}
      <Loaded from={risk}>
        {(data) => (
          <>
            <section><h4 className="mb-2 flex items-center gap-2 font-semibold">Risk <Badge code={data.risk_level} /></h4>
              {data.factors.length === 0 ? <p className="text-muted">No risk factor was found.</p> : <ul className="space-y-2">{data.factors.map((factor) => <li key={factor.reason}><span>{factor.reason.charAt(0).toUpperCase() + factor.reason.slice(1)}</span>{factor.files?.map((file) => <span key={file} className="path block text-muted">{file}</span>)}</li>)}</ul>}
            </section>
            {data.test_recommendations.length > 0 && <section><h4 className="mb-1.5 font-semibold">Check before merging</h4><ul className="list-disc space-y-1 pl-5">{data.test_recommendations.map((item) => <li key={item}>{item}</li>)}</ul></section>}
            {data.recommended_reviewers.length > 0 && <section><h4 className="mb-1.5 font-semibold">People who changed this code before</h4><p>{data.recommended_reviewers.join(", ")}</p></section>}
            <section><h4 className="mb-1.5 font-semibold">{count(data.changed_files.length, "changed file")}</h4><ul className="space-y-1">{data.changed_files.map((file) => <li key={file.path} className="flex justify-between gap-3"><span className="path">{file.path}</span><span className="shrink-0 text-[13px] tabular-nums"><span className="text-good">+{file.additions}</span> <span className="text-critical">−{file.deletions}</span></span></li>)}</ul></section>
            {data.dependent_files.length > 0 && <section><h4 className="mb-1.5 font-semibold">Files that import the changed code</h4><ul>{data.dependent_files.map((file) => <li key={file} className="path">{file}</li>)}</ul></section>}
            <ul className="list-disc pl-5 text-[13px] text-muted">{data.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
          </>
        )}
      </Loaded>
    </div>
  );
}
