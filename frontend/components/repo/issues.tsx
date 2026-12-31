"use client";

import { Search } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import { Loaded, Page, WithRepository } from "@/components/app/page";
import { useApp } from "@/components/app/provider";
import { Badge, Button, buttonClass, Card, cx, Dialog, Empty, Failure, Outside, PageHeader, RefLink, Segments } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { ago, count, words } from "@/lib/format";
import type { Investigation, Issue, Repo } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const VIEWS = {
  open: ["Open", (issue: Issue) => issue.state === "OPEN"],
  urgent: ["Urgent", (issue: Issue) => issue.state === "OPEN" && ["CRITICAL", "HIGH"].includes(issue.priority)],
  security: ["Security", (issue: Issue) => issue.state === "OPEN" && issue.security_state !== "LOW_SECURITY_SIGNAL"],
  duplicates: ["Duplicates", (issue: Issue) => issue.state === "OPEN" && issue.duplicate_state !== "UNLIKELY_DUPLICATE"],
  incomplete: ["Needs info", (issue: Issue) => issue.state === "OPEN" && issue.escalation === "NEEDS_INFORMATION"],
  closed: ["Closed", (issue: Issue) => issue.state !== "OPEN"]
} as const;
type View = keyof typeof VIEWS;

export function IssuesView() {
  return <Page><WithRepository>{(repository) => <Issues key={repository.id} repository={repository} />}</WithRepository></Page>;
}

function Issues({ repository }: { repository: Repo }) {
  const { version } = useApp();
  const router = useRouter();
  const params = useSearchParams();
  const issues = useApi<Issue[]>(`/api/repositories/${repository.id}/issues`, version);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<"priority" | "newest" | "discussed">("priority");
  const view = (params.get("view") ?? "open") in VIEWS ? ((params.get("view") ?? "open") as View) : "open";
  const selected = issues.data?.find((issue) => String(issue.id) === params.get("issue"));
  const show = (change: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [name, value] of Object.entries(change)) if (value) next.set(name, value); else next.delete(name);
    router.replace(`/issues${next.size ? `?${next}` : ""}`, { scroll: false });
  };

  const rows = useMemo(() => {
    const text = query.trim().toLowerCase();
    const found = (issues.data ?? []).filter((issue) => VIEWS[view][1](issue) && `#${issue.github_issue_number} ${issue.title} ${issue.author} ${issue.labels.join(" ")} ${words(issue.classification)}`.toLowerCase().includes(text));
    return found.sort((a, b) => (sort === "priority" ? b.priority_score - a.priority_score : sort === "discussed" ? b.comment_count - a.comment_count : 0) || b.github_issue_number - a.github_issue_number);
  }, [issues.data, query, sort, view]);

  return (
    <>
      <PageHeader title="Issues" description="Sorted by rules you can inspect. Open an issue to see its signals or to investigate it." />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Segments label="Filter issues" value={view} onChange={(value) => show({ view: value === "open" ? null : value })} options={(Object.keys(VIEWS) as View[]).map((value) => ({ value, label: `${VIEWS[value][0]}${issues.data ? ` ${issues.data.filter(VIEWS[value][1]).length}` : ""}` }))} />
        <div className="relative min-w-40 flex-1"><Search aria-hidden className="absolute left-3 top-2.5 h-4 w-4 text-muted" /><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} aria-label="Search issues" placeholder="Search title, number, label or author" className="field !h-9 !pl-9" /></div>
        <label className="flex items-center gap-2 text-[13px] text-muted">Sort by<select value={sort} onChange={(event) => setSort(event.target.value as typeof sort)} className="field !h-9 !w-auto"><option value="priority">Priority</option><option value="newest">Newest</option><option value="discussed">Most comments</option></select></label>
      </div>
      {(view === "duplicates" || view === "security") && rows.length > 0 && <p className="mb-3 rounded-lg bg-high-soft px-3 py-2 text-high">{view === "duplicates" ? "Possible duplicates, found by similar wording. They are often different problems. Check this yourself." : "Possible security issues, found by their wording. Check this yourself."}</p>}
      <Card>
        <Loaded from={issues} rows={8}>
          {() => rows.length === 0 ? <Empty title="No issue matches">{query ? "Try other words or another filter." : "There is nothing in this list."}</Empty> : (
            <ul className="divide-y">
              {rows.map((issue) => (
                <li key={issue.id}>
                  <button type="button" onClick={() => show({ issue: String(issue.id) })} className="row-link flex w-full items-start gap-3 px-4 py-3 text-left first:rounded-t-xl last:rounded-b-xl sm:px-5">
                    <span className="w-16 shrink-0 pt-0.5"><Badge code={issue.priority} /></span>
                    <span className="min-w-0 flex-1">
                      <span className="block break-words font-medium">{issue.title} <span className="font-normal text-muted">#{issue.github_issue_number}</span></span>
                      <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-muted">{words(issue.classification)}<span>opened {ago(issue.created_at)}</span>{issue.comment_count > 0 && <span>{count(issue.comment_count, "comment")}</span>}{issue.escalation !== "NORMAL_QUEUE" && <Badge code={issue.escalation} />}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Loaded>
      </Card>
      <Dialog side="right" title={selected ? `Issue #${selected.github_issue_number}` : "Issue"} open={Boolean(selected)} onClose={() => show({ issue: null })}>{selected && <IssueDetail key={selected.id} issue={selected} />}</Dialog>
    </>
  );
}

function IssueDetail({ issue }: { issue: Issue }) {
  const { refresh } = useApp();
  const [result, setResult] = useState<Investigation | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function investigate() {
    setBusy(true);
    setError(null);
    try {
      setResult(await api<Investigation>(`/api/issues/${issue.id}/investigate`, { method: "POST" }));
      refresh();
    } catch (problem) {
      setError(problem instanceof ApiError ? problem : new ApiError("The investigation failed.", 0));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6 p-5">
      <div>
        <h3 className="text-lg leading-snug">{issue.title}</h3>
        <p className="mt-1 text-[13px] text-muted">Opened {ago(issue.created_at)} by {issue.author ?? "an unknown user"}. <Outside href={issue.html_url}>View on GitHub</Outside></p>
        <div className="mt-3 flex flex-wrap gap-1.5"><Badge code={issue.state} /><Badge code={issue.priority}>{words(issue.priority)} priority</Badge><Badge>{words(issue.classification)}</Badge>{issue.labels.map((label) => <Badge key={label}>{label}</Badge>)}</div>
      </div>
      {issue.body && <p className="max-h-60 overflow-y-auto whitespace-pre-wrap break-words rounded-lg bg-sunken p-3 text-[13px]">{issue.body}</p>}
      {error && <Failure error={error} retry={() => void investigate()} />}
      {!result && (
        <div>
          <Button tone="primary" busy={busy} onClick={() => void investigate()}>{issue.last_investigation_id ? "Investigate again" : "Investigate"}</Button>
          <p className="mt-2 text-[13px] text-muted">Looks for duplicates, related changes and missing details. It may suggest a label or comment, which waits for your approval.</p>
        </div>
      )}
      {result && <InvestigationResult result={result} />}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return <section><h4 className="mb-1.5 text-[13px] font-semibold">{title}</h4>{children}</section>;
}

function InvestigationResult({ result }: { result: Investigation }) {
  const similar = result.similar_issues.filter((item) => item.duplicate_state !== "UNLIKELY_DUPLICATE");
  const actions = result.action_recommendations.filter((item) => item.action_type !== "NO_ACTION");
  const release = result.release_regression_analysis;
  const security = result.security_analysis;
  return (
    <div className="space-y-5" aria-live="polite">
      <div className="rounded-lg bg-accent-soft p-4"><p className="font-medium">Next step</p><p>{result.recommended_action}</p></div>
      {actions.length > 0 && <div className="rounded-lg border p-4"><p className="font-medium">{count(actions.length, "suggestion")} waiting for your decision</p><p className="text-muted">Nothing is posted to GitHub until you approve it.</p><Link href={`/review-queue?item=${actions[0].id}`} className={cx(buttonClass("secondary", true), "mt-3")}>Review</Link></div>}
      <Section title={`Why ${result.priority.priority.toLowerCase()} priority`}>
        <ul>{result.priority.contributions.map((item) => <li key={item.signal} className="flex justify-between gap-4 text-muted"><span>{words(item.signal)}</span><span className="tabular-nums">{item.weight > 0 ? "+" : ""}{item.weight.toFixed(2)}</span></li>)}</ul>
        <p className="mt-1 text-[13px] text-muted">{result.priority.explanation}</p>
      </Section>
      {security.security_state !== "LOW_SECURITY_SIGNAL" && <Section title="Security wording. Check this yourself"><p>Matched {security.matched_text.length ? security.matched_text.map((text) => `“${text}”`).join(", ") : "a security label"}. {security.recommended_handling}</p><p className="mt-1 text-[13px] text-muted">{security.limitation}</p></Section>}
      <Section title={similar.length ? "Similar issues. Check this yourself" : "Similar issues"}>{similar.length === 0 ? <p className="text-muted">No likely duplicate was found.</p> : <ul className="space-y-2">{similar.map((item) => <li key={item.github_issue_number}><Outside href={item.url}>#{item.github_issue_number} {item.title}</Outside><p className="text-[13px] text-muted">{words(item.duplicate_state)}: {item.why_similar}</p></li>)}</ul>}</Section>
      {result.completeness.missing_information.length > 0 && <Section title="Not mentioned in the report"><p>{result.completeness.missing_information.join(", ")}</p></Section>}
      {release.regression_state !== "NO_RELEASE_CORRELATION" && <Section title="Possible link to a release. Check this yourself"><ul>{release.matching_releases.map((item) => <li key={item.tag}><Outside href={item.url}>{item.tag}</Outside> <span className="text-muted">({item.basis})</span></li>)}</ul><p className="mt-1 text-[13px] text-muted">{release.explanation}</p></Section>}
      {result.related_pull_requests.length > 0 && <Section title="Related pull requests"><ul className="space-y-2">{result.related_pull_requests.map((item) => <li key={item.number}><Outside href={item.url}>PR #{item.number} {item.title}</Outside><p className="text-[13px] text-muted">{item.why_relevant}</p></li>)}</ul></Section>}
      <details><summary className="cursor-pointer text-[13px] text-muted hover:text-ink">Evidence and steps</summary>
        <ul className="mt-2 space-y-1">{result.evidence.map((item, index) => <li key={index}><RefLink item={item} /><span className="block text-[13px] text-muted">{item.why_relevant}</span></li>)}</ul>
        <ol className="mt-3 list-decimal space-y-0.5 pl-5 text-[13px] text-muted">{result.investigation_trace.map((step) => <li key={step.step_number}>{step.summary}</li>)}</ol>
      </details>
    </div>
  );
}
