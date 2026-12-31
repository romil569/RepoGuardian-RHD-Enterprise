"use client";

import { useState } from "react";
import { Loaded, Page, WithRepository } from "@/components/app/page";
import { useApp } from "@/components/app/provider";
import { Badge, Card, Empty, PageHeader, RefLink, Segments } from "@/components/ui";
import { ago, count } from "@/lib/format";
import type { Architecture, Maintenance, Repo } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { Diagram } from "./diagram";

export function CodeView() {
  return <Page><WithRepository>{(repository) => <Code key={repository.id} repository={repository} />}</WithRepository></Page>;
}

function Code({ repository }: { repository: Repo }) {
  const { version } = useApp();
  const [tab, setTab] = useState<"architecture" | "maintenance">("architecture");
  return (
    <>
      <PageHeader title="Code" description={tab === "architecture" ? "How the source is divided, drawn from the import statements that were found." : "Debt and gaps found in the source tree and the backlog."} actions={<Segments label="Code view" value={tab} onChange={setTab} options={[{ value: "architecture", label: "Architecture" }, { value: "maintenance", label: "Maintenance" }]} />} />
      {tab === "architecture" ? <ArchitecturePanel path={`/api/v5/repositories/${repository.id}/architecture`} version={version} /> : <MaintenancePanel path={`/api/repositories/${repository.id}/maintenance`} version={version} />}
    </>
  );
}

function ArchitecturePanel({ path, version }: { path: string; version: number }) {
  const architecture = useApi<Architecture>(path, version);
  const [index, setIndex] = useState("0");
  return (
    <Loaded from={architecture} rows={8}>
      {(data) => {
        const artifact = data.artifacts[Number(index)] ?? data.artifacts[0];
        if (!artifact) return <Card><Empty title="No diagram yet">The source has not been read, or it uses languages RepoGuardian cannot follow.</Empty></Card>;
        return (
          <div className="space-y-5">
            <Card title={artifact.title} action={data.artifacts.length > 1 && <Segments label="Diagram" value={index} onChange={setIndex} options={data.artifacts.map((item, position) => ({ value: String(position), label: item.title }))} />}>
              <div className="mt-2 border-t"><Diagram key={artifact.id} artifact={artifact} /></div>
              <p className="border-t px-4 py-3 text-[13px] text-muted sm:px-5">{artifact.grounding} Drawn {ago(artifact.generated_at)}{artifact.commit_sha && ` from commit ${artifact.commit_sha.slice(0, 7)}`}.</p>
            </Card>
            {data.cycles.length > 0 && <Card title="Import cycles"><ul className="space-y-1 px-4 pb-4 sm:px-5">{data.cycles.map((cycle) => <li key={cycle.join()} className="path">{cycle.join(" → ")}</li>)}</ul></Card>}
            <div className="grid gap-5 md:grid-cols-2">
              <FileList title="Imported most" rows={data.most_imported.map((item) => [item.path, count(item.imported_by, "file")])} />
              <FileList title="Largest files" rows={data.largest_files.map((item) => [item.path, count(item.lines, "line")])} />
            </div>
          </div>
        );
      }}
    </Loaded>
  );
}

function FileList({ title, rows }: { title: string; rows: [string, string][] }) {
  return <Card title={title}>{rows.length === 0 ? <p className="px-5 pb-5 text-muted">Nothing found.</p> : <ul className="space-y-1.5 px-4 pb-4 pt-1 sm:px-5">{rows.slice(0, 8).map(([path, value]) => <li key={path} className="flex justify-between gap-4"><span className="path">{path}</span><span className="shrink-0 text-[13px] tabular-nums text-muted">{value}</span></li>)}</ul>}</Card>;
}

function MaintenancePanel({ path, version }: { path: string; version: number }) {
  const maintenance = useApi<Maintenance>(path, version);
  return (
    <Loaded from={maintenance} rows={8}>
      {(data) => (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
          <Card title={count(data.findings.length, "finding")}>
            {data.findings.length === 0 ? <p className="px-5 pb-5 text-muted">Nothing needs maintenance based on the checks below.</p> : (
              <ul className="divide-y">{data.findings.map((item) => (
                <li key={item.title} className="flex gap-3 px-4 py-3 sm:px-5"><span className="w-16 shrink-0 pt-0.5"><Badge code={item.severity} /></span><div className="min-w-0"><p className="font-medium">{item.title}</p><p className="break-words text-muted">{item.detail}</p><p className="mt-1">{item.recommended_action}</p>{item.evidence.length > 0 && <ul className="mt-1.5 space-y-0.5 text-[13px]">{item.evidence.slice(0, 5).map((ref, index) => <li key={index}><RefLink item={ref} /></li>)}</ul>}</div></li>
              ))}</ul>
            )}
            <p className="border-t px-4 py-3 text-[13px] text-muted sm:px-5">{data.limitations.join(" ")}</p>
          </Card>
          <div className="space-y-5">
            <FileList title="Dependency files" rows={data.dependencies.map((item) => [item.path, `${item.count} ${item.ecosystem}`])} />
            <Card title={`TODO notes in the code (${data.todos.count})`}>{data.todos.count === 0 ? <p className="px-5 pb-5 text-muted">None found.</p> : <ul className="space-y-2 px-4 pb-4 pt-1 sm:px-5">{data.todos.examples.slice(0, 8).map((item) => <li key={`${item.path}${item.line}`}><span className="path text-muted">{item.path}:{item.line}</span><span className="block break-words">{item.text}</span></li>)}</ul>}</Card>
          </div>
        </div>
      )}
    </Loaded>
  );
}
