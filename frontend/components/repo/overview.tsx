"use client";

import { ArrowRight, Download, FileText, GitCommitHorizontal, GitMerge, GitPullRequest, CircleDot, Rocket, RefreshCw, Send, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ConnectForm, ReadOnlyNote } from "@/components/app/connect";
import { CHECK, LabelBadge } from "@/components/app/evidence-panel";
import { Loaded, Page, WithRepository } from "@/components/app/page";
import { useApp } from "@/components/app/provider";
import { WeeklyActivity } from "@/components/charts/weekly-activity";
import { HdrCard } from "@/components/repo/fixes";
import { Badge, Button, buttonClass, Card, cx, Failure, Loading, Outside, PageHeader } from "@/components/ui";
import { downloadFrom } from "@/lib/api";
import { ago, words } from "@/lib/format";
import type { Health, Repo, Review } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export function OverviewView() {
  const { repositories } = useApp();
  if (!repositories) return <Loading />;
  if (repositories.length === 0) return <Welcome />;
  return <Page><WithRepository>{(repository) => <Overview key={repository.id} repository={repository} />}</WithRepository></Page>;
}

const PREVIEW = [
  ["Triage", "Every open issue gets a category, a priority and the signals behind it."],
  ["Risk", "Open pull requests are rated by the files they touch and what imports those files."],
  ["Readiness", "A release checklist lists what blocks you and what could not be checked."],
  ["Answers", "Ask in plain English. Each fact links to an issue, a pull request or a line of code."]
];

function Welcome() {
  return (
    <div className="mx-auto grid w-full max-w-5xl gap-10 px-4 py-10 sm:px-6 lg:grid-cols-[1.1fr_1fr] lg:py-20">
      <div>
        <h1 className="text-3xl sm:text-4xl">Know what your repository needs next</h1>
        <p className="mt-3 max-w-lg text-base text-muted">RepoGuardian reads the issues, pull requests, releases and source of a GitHub repository, then tells you what matters and where it found it.</p>
        <div className="card mt-8 p-5"><ConnectForm /></div>
        <div className="mt-5"><ReadOnlyNote /></div>
      </div>
      <dl className="self-center border-l pl-6 sm:pl-8">
        {PREVIEW.map(([title, text]) => <div key={title} className="py-3"><dt className="font-medium">{title}</dt><dd className="text-muted">{text}</dd></div>)}
      </dl>
    </div>
  );
}

function Overview({ repository }: { repository: Repo }) {
  const { analyze, job, version } = useApp();
  const review = useApi<Review>(`/api/rhd/repositories/${repository.id}/review`, version);
  const [error, setError] = useState<string | null>(null);
  const running = job?.status === "RUNNING" || job?.status === "QUEUED";
  const attempt = (work: Promise<void>) => { setError(null); work.catch((problem: Error) => setError(problem.message)); };
  const limited = Object.entries(repository.coverage).filter(([, item]) => item.limit_reached).map(([name, item]) => `${words(name).toLowerCase()} (newest ${item.limit})`);
  const openMissing = Object.values(repository.coverage).some((item) => item.open_limit_reached);

  return (
    <>
      <PageHeader
        title={repository.name}
        description={<>{repository.description && <span className="block">{repository.description}</span>}<span className="text-[13px]"><Outside href={repository.html_url}>{repository.full_name}</Outside>, {words(repository.access_mode).toLowerCase()}, analyzed {ago(repository.last_synced_at)}</span></>}
        actions={<><Link href="/history?report=current" className={buttonClass()}><FileText aria-hidden className="h-4 w-4" />Full report</Link><Button icon={Download} onClick={() => attempt(downloadFrom(`/api/repositories/${repository.id}/report.md`, "report.md"))}>Download report</Button><Button icon={RefreshCw} busy={running} onClick={() => attempt(analyze(repository.full_name))}>Refresh</Button></>}
      />
      {error && <div className="mb-6"><Failure error={error} /></div>}
      {limited.length > 0 && <p className="mb-6 rounded-xl bg-info-soft px-4 py-2.5 text-info">{openMissing ? "Not everything that is open was read, so the numbers below are too low." : "Everything that is open was read."} The history is cut to stay within the sync limits: {limited.join(", ")}.</p>}
      <AskBox />
      <Loaded from={review} rows={8}>
        {(data) => (
          <div className="grid gap-5 lg:grid-cols-[minmax(0,1.65fr)_minmax(0,1fr)]">
            <div className="min-w-0 space-y-5">
              <Priorities review={data} />
              <Card title="Issues per week" action={data.health.history.partial && <span className="text-xs text-muted">Older weeks may be incomplete</span>}><WeeklyActivity weeks={data.health.history.weekly} /></Card>
            </div>
            <div className="min-w-0 space-y-5">
              <HealthCard health={data.health} />
              <Signals health={data.health} />
              <HdrCard repository={repository} />
              <Activity repository={repository} />
            </div>
          </div>
        )}
      </Loaded>
    </>
  );
}

function AskBox() {
  const router = useRouter();
  const [question, setQuestion] = useState("");
  const ask = (text: string) => text.trim() && router.push(`/chat?q=${encodeURIComponent(text.trim())}`);
  return (
    <form className="mb-6" onSubmit={(event) => { event.preventDefault(); ask(question); }}>
      <div className="card flex items-center gap-2 p-1.5 pl-4 focus-within:border-accent">
        <input value={question} onChange={(event) => setQuestion(event.target.value)} aria-label="Ask about this repository" placeholder="Ask about the code, issues, pull requests or releases" className="h-10 min-w-0 flex-1 bg-transparent placeholder:text-muted focus-visible:outline-none" />
        <Button type="submit" tone="primary" icon={Send} disabled={!question.trim()}>Ask</Button>
      </div>
      <div className="mt-2 flex flex-wrap gap-x-1">
        {["What does this repository do?", "Is it ready for a release?", "Which issues are security-related?", "What technical debt is there?"].map((text) => <button key={text} type="button" onClick={() => ask(text)} className="rounded-md px-2 py-1 text-[13px] text-muted hover:bg-sunken hover:text-ink">{text}</button>)}
      </div>
    </form>
  );
}

function Priorities({ review }: { review: Review }) {
  const plan = review.recommended_action_plan;
  return (
    <Card title={<>Do this first <LabelBadge label="interpretation" /> <span className="text-[13px] font-normal text-high">{CHECK}</span></>} action={<Link href="/issues" className="text-[13px] text-accent hover:underline">All issues</Link>}>
      {plan.length === 0 && <p className="px-5 pb-5 pt-1 text-muted">Nothing in the synced issues and pull requests stands out as urgent.</p>}
      <ol className="divide-y">
        {plan.slice(0, 5).map((item) => {
          const pull = item.affected.type === "pull_request";
          return (
            <li key={`${item.affected.type}-${item.affected.number}`}>
              <Link href={pull ? `/pull-requests?pr=${item.affected.number}` : `/issues?issue=${item.affected.id}`} className="row-link flex items-start gap-3 px-4 py-3 sm:px-5">
                <span className="w-16 shrink-0 pt-0.5"><Badge code={item.priority} /></span>
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">{item.affected.title} <span className="whitespace-nowrap font-normal text-muted">{pull ? "PR " : ""}#{item.affected.number}</span></span>
                  <span className="block text-[13px] text-muted">Why: {item.reason}</span>
                  <span className="block text-[13px] text-muted">{item.recommended_human_action}</span>
                </span>
                <ArrowRight aria-hidden className="mt-1 h-4 w-4 shrink-0 text-muted" />
              </Link>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

function HealthCard({ health }: { health: Health }) {
  const rows = Object.entries(health.dimension_scores).sort((a, b) => a[1] - b[1]);
  return (
    <Card title="Health" action={<Badge code={health.health_state} />}>
      <div className="px-4 pb-4 sm:px-5">
        {health.overall_score === null ? <p className="text-muted">There is not enough data yet for an honest score.</p> : <p><span className="text-4xl font-semibold tabular-nums tracking-tight">{health.overall_score}</span><span className="text-muted"> out of 100</span></p>}
        <ul className="mt-3 space-y-2.5">
          {rows.map(([name, value]) => (
            <li key={name} title={health.dimension_info[name]}>
              <div className="flex justify-between text-[13px]"><span>{words(name)}</span><span className="tabular-nums text-muted">{value}</span></div>
              <div role="meter" aria-label={`${words(name)}. ${health.dimension_info[name]}`} aria-valuenow={value} aria-valuemin={0} aria-valuemax={100} className="mt-1 h-1.5 overflow-hidden rounded-full bg-sunken"><div className="h-full rounded-full bg-accent" style={{ width: `${value}%` }} /></div>
            </li>
          ))}
        </ul>
        <details className="mt-3 text-[13px] text-muted">
          <summary className="cursor-pointer hover:text-ink">How this is calculated</summary>
          <p className="mt-2">{health.method}</p>
          <ul className="mt-1 list-disc pl-4">{rows.map(([name]) => <li key={name}>{words(name)}: {health.dimension_info[name]}.</li>)}</ul>
          {health.not_measured.length > 0 && <p className="mt-1">Not measured for lack of data: {health.not_measured.map((item) => words(item).toLowerCase()).join(", ")}.</p>}
        </details>
      </div>
    </Card>
  );
}

function Signals({ health }: { health: Health }) {
  const { notices, repository } = useApp();
  const signal = (name: string) => health.signals[name] ?? 0;
  const waiting = notices.filter((item) => item.kind === "decision" && item.repository === repository?.full_name).length;
  const rows: [string, number, string, boolean?][] = [
    ["Open issues", signal("open_issue_count"), "/issues"],
    ["Critical or high priority", signal("high_priority_count") + signal("critical_count"), "/issues?view=urgent", true],
    ["Mention security", signal("security_signal_count"), "/issues?view=security", true],
    ["Need more information", signal("needs_information_count"), "/issues?view=incomplete"],
    ["Open pull requests", signal("open_pr_count"), "/pull-requests"],
    ["Waiting for your decision", waiting, "/review-queue", true]
  ];
  return (
    <Card title="Right now">
      <dl className="divide-y pb-1">
        {rows.map(([label, value, href, warn]) => (
          <div key={label}><Link href={href} className="row-link flex items-center justify-between px-4 py-2 sm:px-5"><dt className="text-muted">{label}</dt><dd className={cx("text-base font-semibold tabular-nums", warn && value > 0 && "text-high")}>{value}</dd></Link></div>
        ))}
      </dl>
    </Card>
  );
}

const EVENT: Record<string, [LucideIcon, string]> = { commit: [GitCommitHorizontal, "Commit"], issue_opened: [CircleDot, "Issue opened"], issue_closed: [CircleDot, "Issue closed"], pull_request_opened: [GitPullRequest, "Pull request opened"], pull_request_merged: [GitMerge, "Pull request merged"], release: [Rocket, "Release"] };

function Activity({ repository }: { repository: Repo }) {
  const { version } = useApp();
  const activity = useApi<{ items: { type: string; at: string | null; url: string; title: string; number: number | null; author: string | null }[] }>(`/api/repositories/${repository.id}/activity?limit=8`, version);
  return (
    <Card title="Recent activity">
      <Loaded from={activity}>
        {({ items }) => items.length === 0 ? <p className="px-5 pb-5 text-muted">No activity was found.</p> : (
          <ul className="space-y-3 px-4 pb-4 pt-1 sm:px-5">
            {items.map((item) => {
              const [Icon, label] = EVENT[item.type] ?? [CircleDot, words(item.type)];
              return <li key={item.url + item.type} className="flex gap-2.5"><Icon role="img" aria-label={label} className="mt-1 h-4 w-4 shrink-0 text-muted" /><div className="min-w-0"><Outside href={item.url} className="!text-ink">{item.number ? `#${item.number} ` : ""}{item.title}</Outside><p className="text-xs text-muted">{label} {ago(item.at)}{item.author && ` by ${item.author}`}</p></div></li>;
            })}
          </ul>
        )}
      </Loaded>
    </Card>
  );
}
