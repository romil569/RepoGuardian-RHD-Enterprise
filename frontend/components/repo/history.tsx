"use client";

import { ArrowLeft, ArrowRight, Download, FileText, Trash2, Upload } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useRef, useState } from "react";
import { CHECK, EvidencePanel, isPossible, LabelBadge } from "@/components/app/evidence-panel";
import { Loaded, Page, WithRepository } from "@/components/app/page";
import { useApp } from "@/components/app/provider";
import { Badge, Button, Card, Dialog, Empty, Failure, Outside, PageHeader, Segments } from "@/components/ui";
import { api, downloadFrom } from "@/lib/api";
import { count, dateTime } from "@/lib/format";
import type { Report, ReportStatement, SavedReport } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const SIZE = 25;
const MAX_FILE = 5_000_000;

export function HistoryView() {
  const id = useSearchParams().get("report");
  if (id === "current") return <Page><WithRepository>{(repository) => <CurrentReport key={repository.id} id={repository.id} />}</WithRepository></Page>;
  return <Page>{id ? <OpenReport key={id} id={id} /> : <ReportList />}</Page>;
}

const totals = (counts: Report["counts"]) => [count(counts.fact, "fact"), `${count(counts.possible, "possible statement")}`, `${counts.left_out.toLocaleString("en")} left out`].join(", ");

function ReportList() {
  const { version } = useApp();
  const router = useRouter();
  const [page, setPage] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const reports = useApi<{ total: number; items: SavedReport[] }>(`/api/reports?limit=${SIZE}&offset=${page * SIZE}`, version);

  async function importFile(file: File) {
    setError(null);
    if (file.size > MAX_FILE) return setError("This file is larger than 5 MB, so it is not a RepoGuardian report.");
    setBusy(true);
    try {
      let data: unknown;
      try {
        data = JSON.parse(await file.text());
      } catch {
        throw new Error("This file cannot be read. Choose a .json file that was exported from this page.");
      }
      const saved = await api<SavedReport>("/api/reports/import", { method: "POST", body: data });
      router.push(`/history?report=${saved.id}`);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "The report could not be imported.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="History"
        description="Every finished analysis is saved here as it was. You can open, export or import a report."
        actions={
          <>
            <input ref={input} type="file" accept="application/json,.json" aria-label="Report file" className="hidden" onChange={(event) => { const file = event.target.files?.[0]; event.target.value = ""; if (file) void importFile(file); }} />
            <Button icon={Upload} busy={busy} onClick={() => input.current?.click()}>Import report</Button>
          </>
        }
      />
      {error && <div className="mb-5"><Failure error={error} /></div>}
      <Card>
        <Loaded from={reports} rows={6}>
          {(data) => data.items.length === 0 ? <Empty title="No saved reports yet">A report is saved each time an analysis finishes. Refresh a repository to make the first one.</Empty> : (
            <>
              <ul className="divide-y">
                {data.items.map((item) => (
                  <li key={item.id}>
                    <Link href={`/history?report=${item.id}`} className="row-link flex items-start gap-3 px-4 py-3 sm:px-5">
                      <FileText aria-hidden className="mt-0.5 h-4 w-4 shrink-0 text-muted" />
                      <span className="min-w-0 flex-1">
                        <span className="block break-words font-medium">{item.full_name} {item.origin === "import" && <Badge tone="neutral">Imported</Badge>}</span>
                        <span className="block text-[13px] text-muted">{dateTime(item.created_at)}. {totals(item.counts)}.</span>
                        {item.first && <span className="line-clamp-1 text-[13px] text-muted">First: {item.first}</span>}
                      </span>
                      <ArrowRight aria-hidden className="mt-1 h-4 w-4 shrink-0 text-muted" />
                    </Link>
                  </li>
                ))}
              </ul>
              {data.total > SIZE && <div className="flex items-center justify-between border-t px-4 py-2.5 text-[13px] text-muted sm:px-5"><span>{page * SIZE + 1} to {page * SIZE + data.items.length} of {data.total}</span><span className="flex gap-2"><Button small disabled={page === 0} onClick={() => setPage(page - 1)}>Newer</Button><Button small disabled={(page + 1) * SIZE >= data.total} onClick={() => setPage(page + 1)}>Older</Button></span></div>}
            </>
          )}
        </Loaded>
      </Card>
    </>
  );
}

const Back = () => <Link href="/history" className="mb-3 inline-flex items-center gap-1.5 text-[13px] text-muted hover:text-ink"><ArrowLeft aria-hidden className="h-4 w-4" />All reports</Link>;

function CurrentReport({ id }: { id: number }) {
  const { version } = useApp();
  const report = useApi<Report>(`/api/repositories/${id}/report`, version);
  return <><Back /><Loaded from={report} rows={8}>{(data) => <ReportBody report={data} note="Made just now from the last analysis." />}</Loaded></>;
}

function OpenReport({ id }: { id: string }) {
  const router = useRouter();
  const saved = useApi<SavedReport & { report: Report }>(`/api/reports/${encodeURIComponent(id)}`);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const attempt = (work: Promise<unknown>) => { setError(null); return work.catch((problem: Error) => { setAsking(false); setError(problem.message); }); };
  return (
    <>
      <Back />
      {error && <div className="mb-5"><Failure error={error} /></div>}
      <Loaded from={saved} rows={8}>
        {(data) => (
          <ReportBody
            report={data.report}
            note={data.origin === "import" ? "Imported from a file. This copy of RepoGuardian did not check its statements." : "Saved when the analysis finished. GitHub may have changed since then."}
            actions={
              <>
                <Button icon={Download} onClick={() => void attempt(downloadFrom(`/api/reports/${data.id}/export`, "report.json"))}>Export</Button>
                <Button icon={Download} onClick={() => void attempt(downloadFrom(`/api/reports/${data.id}/export?format=md`, "report.md"))}>Markdown</Button>
                <Button tone="danger" icon={Trash2} onClick={() => setAsking(true)}>Delete</Button>
              </>
            }
          />
        )}
      </Loaded>
      <Dialog title="Delete this report?" open={asking} onClose={() => setAsking(false)}>
        <div className="space-y-4 p-5">
          <p>The saved report will be removed from this computer. This cannot be undone. GitHub is not changed.</p>
          <div className="flex justify-end gap-2"><Button onClick={() => setAsking(false)}>Keep it</Button><Button tone="danger" onClick={() => void attempt(api(`/api/reports/${encodeURIComponent(id)}`, { method: "DELETE" }).then(() => router.push("/history")))}>Delete</Button></div>
        </div>
      </Dialog>
    </>
  );
}

const FILTERS = [{ value: "all", label: "All" }, { value: "fact", label: "Facts" }, { value: "possible", label: "Possible" }, { value: "unknown", label: "Not known" }] as const;
type Filter = (typeof FILTERS)[number]["value"];
const matches = (row: ReportStatement, filter: Filter) => filter === "all" || (filter === "possible" ? isPossible(row.label) : row.label === filter);

function ReportBody({ report, note, actions }: { report: Report; note: string; actions?: React.ReactNode }) {
  const [filter, setFilter] = useState<Filter>("all");
  const [shown, setShown] = useState<ReportStatement | null>(null);
  const sections = report.sections.map((part) => ({ ...part, statements: part.statements.filter((row) => matches(row, filter)) })).filter((part) => part.statements.length > 0 || (filter === "all" && part.note));
  return (
    <>
      <PageHeader title={report.repository.full_name} description={<><span className="block">Report of {dateTime(report.created_at)}. {note}</span><span className="text-[13px]"><Outside href={report.repository.url}>Open on GitHub</Outside></span></>} actions={actions} />
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <Segments label="Show" value={filter} options={[...FILTERS]} onChange={setFilter} />
        <p className="text-[13px] text-muted">{totals(report.counts)}</p>
      </div>
      {report.left_out.length > 0 && <p className="mb-5 rounded-xl bg-info-soft px-4 py-2.5 text-info">Left out because too little supports them: {report.left_out.map((item) => `${item.count} × ${item.reason}`).join("; ")}.</p>}
      <div className="space-y-5">
        {sections.length === 0 && <Card><Empty title="Nothing here">This report has no statement of this kind.</Empty></Card>}
        {sections.map((part) => (
          <Card key={part.key} title={part.title}>
            {part.note && <p className="px-4 pb-4 pt-1 text-muted sm:px-5">{part.note}</p>}
            {[part.statements.filter((row) => !isPossible(row.label)), part.statements.filter((row) => isPossible(row.label))].map((rows, group) => rows.length > 0 && (
              <div key={group} className={group && rows.length < part.statements.length ? "border-t" : undefined}>
              {group === 1 && <p className="bg-high-soft px-4 py-1.5 text-[13px] font-medium text-high sm:px-5">Possible, not certain. {CHECK}.</p>}
              <ul className="divide-y pt-1">
                {rows.map((row) => {
                  const content = <><span className="w-28 shrink-0"><LabelBadge label={row.label} /></span><span className="min-w-0 flex-1 basis-60 break-words">{row.text}{isPossible(row.label) && <span className="block text-[13px] text-high">{CHECK}</span>}</span></>;
                  return <li key={row.id}>{row.sources.length > 0 ? <button type="button" onClick={() => setShown(row)} className="row-link flex w-full flex-wrap items-baseline gap-x-3 gap-y-1 px-4 py-2.5 text-left sm:px-5">{content}<span className="text-[13px] text-accent">Evidence</span></button> : <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 px-4 py-2.5 sm:px-5">{content}</div>}</li>;
                })}
              </ul>
              </div>
            ))}
            {part.not_listed > 0 && filter === "all" && <p className="border-t px-4 py-2.5 text-[13px] text-muted sm:px-5">{part.not_listed} more {part.not_listed === 1 ? "is" : "are"} not listed in this report.</p>}
            {part.key === "priorities" && filter === "all" && report.recommendations.length > 0 && <div className="border-t px-4 py-3 sm:px-5"><h3 className="text-[13px]">Recommended next steps</h3><ol className="mt-1.5 list-decimal space-y-1 pl-5">{report.recommendations.map((item) => <li key={item.because}>{item.text}</li>)}</ol></div>}
          </Card>
        ))}
      </div>
      <EvidencePanel statement={shown} sources={report.sources} onClose={() => setShown(null)} />
    </>
  );
}
