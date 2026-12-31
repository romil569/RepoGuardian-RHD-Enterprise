"use client";

import { Check, Copy, Download, RefreshCw, Wrench } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Loaded, Page, WithRepository } from "@/components/app/page";
import { useApp } from "@/components/app/provider";
import { Badge, Button, Card, Empty, Failure, Outside, PageHeader, Segments, type Tone } from "@/components/ui";
import { api, ApiError, downloadFrom } from "@/lib/api";
import { ago, count, words } from "@/lib/format";
import type { Hdr, HdrFinding, Repo } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { HdrConnection } from "./hdr-connection";

const MODES: { value: Hdr["mode"]; label: string }[] = [{ value: "REPORT_ONLY", label: "Report only" }, { value: "REPORT_AND_FIX", label: "Report + Fix" }];

/** The mode choice and the Send to HDR button. Used on the overview and on the Fixes page. */
function useHdr(repository: Repo) {
  const { version, refresh } = useApp();
  const from = useApi<Hdr>(`/api/repositories/${repository.id}/hdr`, version);
  const [busy, setBusy] = useState<"mode" | "send" | null>(null);
  const [error, setError] = useState<string | null>(null);
  async function act(kind: "mode" | "send", work: () => Promise<unknown>) {
    setBusy(kind);
    setError(null);
    try { await work(); return true; } catch (problem) { setError(problem instanceof ApiError ? problem.message : "That did not work."); return false; } finally { setBusy(null); refresh(); }
  }
  const base = `/api/repositories/${repository.id}/hdr`;
  return {
    from, busy, error,
    setMode: (mode: Hdr["mode"]) => act("mode", () => api(`${base}/mode`, { method: "PATCH", body: { mode } })),
    send: () => act("send", () => api(`${base}/handoff`, { method: "POST" }))
  };
}

type Control = ReturnType<typeof useHdr>;

function ModeChoice({ hdr, data }: { hdr: Control; data: Hdr }) {
  return (
    <div>
      <Segments label="After an analysis" value={data.mode} options={MODES} onChange={(mode) => { if (mode !== data.mode && !hdr.busy) void hdr.setMode(mode); }} />
      <p className="mt-2 text-[13px] text-muted">{data.mode === "REPORT_ONLY" ? "An analysis ends with the report. Nothing is sent to HDR unless you do it." : "After each analysis, the findings are prepared for HDR automatically. HDR still starts only when you connect it."}</p>
    </div>
  );
}

export function HdrCard({ repository }: { repository: Repo }) {
  const hdr = useHdr(repository);
  const data = hdr.from.data;
  if (data && !data.available) return null;
  return (
    <Card title="Fix findings with HDR" action={data?.handoff && <Link href="/fixes" className="text-[13px] text-accent hover:underline">Open fixes</Link>}>
      <Loaded from={hdr.from} rows={2}>
        {(view) => (
          <div className="space-y-3 px-4 pb-4 pt-1 sm:px-5">
            <ModeChoice hdr={hdr} data={view} />
            {hdr.error && <Failure error={hdr.error} />}
            <Button icon={Wrench} busy={hdr.busy === "send"} onClick={() => void hdr.send()}>Send to HDR</Button>
            {view.handoff && <p className="text-[13px] text-muted">Last sent {ago(view.handoff.created_at)}, {count(view.handoff.findings, "finding")}.</p>}
          </div>
        )}
      </Loaded>
    </Card>
  );
}

export function FixesView() {
  return <Page><WithRepository>{(repository) => <Fixes key={repository.id} repository={repository} />}</WithRepository></Page>;
}

function Fixes({ repository }: { repository: Repo }) {
  const hdr = useHdr(repository);
  const available = hdr.from.data?.available;
  return (
    <>
      <PageHeader
        title="Fixes"
        description="HDR fixes the findings you choose, in a copy of the repository on your computer. It never pushes to GitHub."
        actions={available && <><Button icon={RefreshCw} onClick={hdr.from.reload}>Update status</Button><Button icon={Wrench} busy={hdr.busy === "send"} onClick={() => void hdr.send()}>Send to HDR</Button></>}
      />
      {hdr.error && <div className="mb-5"><Failure error={hdr.error} /></div>}
      <Loaded from={hdr.from} rows={6}>
        {(data) => !data.available ? <Card><Empty title="HDR is not available here">It works with RepoGuardian on your own computer only.</Empty></Card> : (
          <div className="space-y-5">
            {data.analyzed && <HdrConnection repository={repository} />}
            {data.problem && <Failure error={data.problem} />}
            {data.handoff ? <Findings data={data} repository={repository} /> : !data.problem && <Card><Empty title="Nothing has been sent to HDR">Press Connect HDR to use the finished report. RHD does not run again.</Empty></Card>}
            <Card title="After an analysis"><div className="px-4 pb-4 pt-1 sm:px-5"><ModeChoice hdr={hdr} data={data} /></div></Card>
            {data.handoff && data.command && hdr.busy !== "send" && <Start data={data} repository={repository} />}
          </div>
        )}
      </Loaded>
    </>
  );
}

function CopyLine({ label, text }: { label: string; text: string }) {
  const [copied, setCopied] = useState(false);
  useEffect(() => { if (!copied) return; const timer = setTimeout(() => setCopied(false), 2500); return () => clearTimeout(timer); }, [copied]);
  return (
    <div className="mt-2 flex items-start gap-2 rounded-lg bg-sunken p-2 pl-3">
      <code className="min-w-0 flex-1 self-center break-all text-[13px]">{text}</code>
      <Button small icon={copied ? Check : Copy} aria-label={copied ? "Copied" : `Copy ${label}`} onClick={() => void navigator.clipboard.writeText(text).then(() => setCopied(true), () => setCopied(false))}>{copied ? "Copied" : "Copy"}</Button>
    </div>
  );
}

function Start({ data, repository }: { data: Hdr; repository: Repo }) {
  return (
    <Card title="Use Claude Code instead">
      <div className="px-4 pb-4 sm:px-5">
        <p className="text-muted">Optional. HDR can also run in Claude Code on this computer, with your own Claude account. RepoGuardian cannot start that itself.</p>
        {data.handoff?.older_than_report && <p className="mt-3 rounded-lg bg-info-soft px-3 py-2 text-info">There is a newer report than the one sent. Press Send to HDR to use it.</p>}
        <details className="mt-3"><summary className="cursor-pointer font-medium">Show the steps</summary>
        <ol className="mt-3 list-decimal space-y-3 pl-5">
          <li>Open a terminal in your clone of {repository.full_name}. On Windows, use PowerShell. No clone yet? Run this, then open the new folder:<CopyLine label="the clone command" text={data.clone_command ?? ""} /></li>
          <li>Run this command:<CopyLine label="the HDR command" text={data.command ?? ""} /><p className="mt-2 text-[13px] text-muted">If the terminal does not know <code>claude</code>, <a href="https://code.claude.com/docs/en/setup" target="_blank" rel="noreferrer" className="text-accent hover:underline">install Claude Code for the terminal</a>, then run <code>claude</code> once to sign in. It needs a paid Claude plan or a Console account, and the desktop app alone is not enough.</p></li>
          <li>HDR shows a plan and stops. Nothing changes until you choose what to fix.</li>
        </ol></details>
      </div>
    </Card>
  );
}

const DECISION: Record<string, string> = { FIXABLE: "Can be fixed here", NEEDS_INFO: "Needs information", DUPLICATE: "Duplicate", ALREADY_IN_PR: "Already in a pull request", NEEDS_DECISION: "Needs your decision", NOT_IN_CODE: "Not in this code", NOT_READ: "Not read yet" };
const STATUS: Record<string, [string, Tone]> = { SENT: ["Waiting for HDR", "neutral"], PLANNED: ["Not started", "neutral"], IN_PROGRESS: ["Not finished", "info"], FIXED: ["Changed locally, tests pass", "good"], DOCS_FIXED: ["Docs changed locally", "good"], NOT_REPRODUCED: ["Could not be reproduced", "high"], STOPPED: ["Stopped without a fix", "high"], UNDONE: ["Undone, the change is kept", "neutral"], NOT_PROVEN: ["Claimed, but not proven", "critical"] };

function Findings({ data, repository }: { data: Hdr; repository: Repo }) {
  const result = data.result;
  return (
    <Card title={count(data.findings.length, "finding")} action={<span className="text-[13px] text-muted">{result ? `HDR wrote this ${ago(result.updated_at)}` : `Sent ${ago(data.handoff?.created_at)}`}</span>}>
      {!result && !data.problem && <p className="px-4 pb-3 text-muted sm:px-5">HDR has not made a plan for these yet.</p>}
      {result && result.warnings.length > 0 && <ul className="mx-4 mb-3 space-y-1 rounded-lg bg-high-soft px-3 py-2 text-high sm:mx-5">{result.warnings.map((text) => <li key={text}>{text}</li>)}</ul>}
      {data.report_path && <div className="space-y-2 px-4 pb-3 sm:px-5"><Button small icon={Download} onClick={() => void downloadFrom(`/api/repositories/${repository.id}/hdr/report.md`, "hdr-report.md")}>Download the fix report</Button><p className="break-all text-[13px] text-muted">With draft pull request texts. The file is <code>{data.report_path}</code></p></div>}
      <ul className="divide-y border-t">{data.findings.map((item) => <Finding key={item.id} item={item} />)}</ul>
    </Card>
  );
}

function Finding({ item }: { item: HdrFinding }) {
  const [label, tone] = STATUS[item.status] ?? [words(item.status), "neutral" as Tone];
  const planned = item.status === "PLANNED" && item.category !== "FIXABLE";
  return (
    <li className="px-4 py-3 sm:px-5">
      <div className="flex flex-wrap items-center gap-2">
        {!planned && <Badge tone={tone}>{label}</Badge>}
        {item.category && <Badge tone="neutral">{DECISION[item.category] ?? words(item.category)}</Badge>}
        {item.possible && <Badge tone="info">Possible, check this yourself</Badge>}
        {item.priority && <span className="text-[13px] text-muted">{words(item.priority)} priority</span>}
        <span className="text-[13px] text-muted">{item.id}{item.source === "HDR" && ", found by HDR"}</span>
      </div>
      <p className="mt-1 break-words font-medium">{item.url ? <Outside href={item.url}>{item.title}</Outside> : item.title}</p>
      {item.reason && <p className="break-words text-[13px] text-muted">{item.reason}</p>}
      {item.file && <p className="break-all text-[13px] text-muted"><code>{item.file}{item.line ? `:${item.line}` : ""}</code></p>}
      {item.proof && <p className="break-words text-[13px] text-muted">Proof: {item.proof}</p>}
      {item.test && item.status === "FIXED" && <p className="break-words text-[13px] text-muted">New test: {item.test.before_summary || "failed"} before, {item.test.after_summary || "passed"} after. All tests: {item.test.suite_after_summary || "passed"}.</p>}
      {item.branch && <p className="break-all text-[13px] text-muted">Branch <code>{item.branch}</code>{item.commit && <>, commit <code>{item.commit.slice(0, 7)}</code></>}</p>}
      {item.note && <p className="break-words text-[13px]">{item.note}</p>}
      {item.diff && <details className="mt-1 text-[13px]"><summary className="cursor-pointer text-muted hover:text-ink">Show the change</summary><pre className="mt-2 overflow-x-auto rounded-lg bg-sunken p-3">{item.diff}</pre></details>}
    </li>
  );
}
