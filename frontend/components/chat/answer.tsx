"use client";

import { Check, Copy, Download } from "lucide-react";
import { useState } from "react";
import { Diagram } from "@/components/repo/diagram";
import { Badge, Button, cx, Outside } from "@/components/ui";
import { saveFile } from "@/lib/api";
import { count, words } from "@/lib/format";
import type { Answer, Source, Statement } from "@/lib/types";

export function sourceName(source: Source): string {
  if (source.file_path) return `${source.file_path}${source.start_line ? `:${source.start_line}` : ""}`;
  if (source.github_number) return `${source.source_type === "PULL_REQUEST" ? "PR " : ""}#${source.github_number} ${source.title}`;
  return source.title;
}

export function answerMarkdown(question: string, answer: Answer): string {
  const cite = (item: Statement) => `- ${item.text}${item.sources.map((id) => ` [${id}]`).join("")}`;
  const part = (title: string, rows: string[]) => (rows.length ? ["", `## ${title}`, ...rows] : []);
  return [
    `# ${question}`, "", answer.answer,
    ...(answer.narrative ? ["", `${answer.narrative.text}`, "", `(Summary by ${answer.narrative.provider}/${answer.narrative.model})`] : []),
    ...part("Facts", answer.verified_facts.map(cite)), ...part("Interpretation. Check this yourself", answer.interpretations.map(cite)), ...part("Possible explanations. Check this yourself", answer.hypotheses.map(cite)),
    ...part("Suggested next steps", answer.recommended_actions.map((item) => `- ${item}`)), ...part("Not known", answer.unknowns.map((item) => `- ${item}`)),
    ...part("Sources", answer.sources.map((item) => `${item.id}. ${sourceName(item)}${item.source_url ? ` ${item.source_url}` : ""}`)),
    "", `Confidence: ${answer.confidence}. ${answer.confidence_reason}`
  ].join("\n");
}

type Props = { question: string; answer: Answer; onSource: (id: number) => void; onAsk: (question: string) => void; last: boolean; busy: boolean };

export function AnswerView({ question, answer, onSource, onAsk, last, busy }: Props) {
  const [copied, setCopied] = useState(false);
  const statements = (title: string, note: string, rows: Statement[]) => rows.length > 0 && (
    <section>
      <h3 className="text-[13px]">{title} <span className="font-normal text-muted">{note}</span></h3>
      <ul className="mt-1.5 space-y-1.5">
        {rows.map((item, index) => (
          <li key={index} className="break-words">{item.text}{item.sources.map((id) => <button key={id} type="button" aria-label={`Show source ${id}`} onClick={() => onSource(id)} className="ml-1 inline-flex h-5 min-w-5 items-center justify-center rounded bg-accent-soft px-1 align-[1px] text-xs font-medium tabular-nums text-accent hover:bg-accent hover:text-accent-on">{id}</button>)}</li>
        ))}
      </ul>
    </section>
  );
  return (
    <article className="space-y-5">
      <p className="text-base leading-relaxed">{answer.answer}</p>
      {answer.narrative && <div className="rounded-lg bg-sunken p-4"><p>{answer.narrative.text}</p><p className="mt-2 text-[13px] text-muted">Summary written by {answer.narrative.provider} ({answer.narrative.model}). Its citations and numbers were checked against the sources.</p></div>}
      {statements("Facts", "read directly from the repository", answer.verified_facts)}
      {statements("Interpretation", "worked out by rules. Check this yourself", answer.interpretations)}
      {statements("Possible explanations", "not confirmed. Check this yourself", answer.hypotheses)}
      {answer.artifacts.filter((artifact) => artifact.graph).map((artifact) => <div key={artifact.id} className="overflow-hidden rounded-xl border"><Diagram artifact={artifact} /></div>)}
      {answer.recommended_actions.length > 0 && <section><h3 className="text-[13px]">Suggested next steps</h3><ul className="mt-1.5 list-disc space-y-1 pl-5">{answer.recommended_actions.map((item) => <li key={item}>{item}</li>)}</ul></section>}
      {answer.unknowns.length > 0 && <section className="border-l-2 pl-4 text-muted"><h3 className="text-[13px] text-ink">What is not known</h3><ul className="mt-1 space-y-1">{answer.unknowns.map((item) => <li key={item}>{item}</li>)}</ul></section>}
      <div className="flex flex-wrap items-center gap-x-1 gap-y-2 text-[13px] text-muted">
        <span className="mr-2 flex items-center gap-1.5" title={answer.confidence_reason}><Badge tone={answer.confidence === "High" ? "good" : answer.confidence === "Medium" ? "info" : "high"}>{answer.confidence} confidence</Badge></span>
        <Button small tone="ghost" icon={copied ? Check : Copy} onClick={() => void navigator.clipboard.writeText(answerMarkdown(question, answer)).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); })}><span aria-live="polite">{copied ? "Copied" : "Copy"}</span></Button>
        <Button small tone="ghost" icon={Download} onClick={() => saveFile("repoguardian-answer.md", answerMarkdown(question, answer))}>Download</Button>
        <details className="w-full"><summary className="cursor-pointer hover:text-ink">How this was answered</summary><p className="mt-2">{answer.confidence_reason} Written by: {answer.generated_by}.</p><ol className="mt-1 list-decimal pl-5">{answer.trace.map((step, index) => <li key={index} className={cx(step.status === "FAILED" && "text-critical")}>{step.step}: {step.summary}</li>)}</ol></details>
      </div>
      {last && answer.follow_ups.length > 0 && <div className="flex flex-wrap gap-2">{answer.follow_ups.map((item) => <button key={item} type="button" disabled={busy} onClick={() => onAsk(item)} className="rounded-lg border bg-surface px-3 py-1.5 text-left text-[13px] hover:border-accent hover:text-accent disabled:opacity-50">{item}</button>)}</div>}
    </article>
  );
}

export function Sources({ answer, active }: { answer: Answer | null; active: number | null }) {
  if (!answer) return <p className="p-5 text-muted">Sources for each answer appear here.</p>;
  if (answer.sources.length === 0) return <p className="p-5 text-muted">This answer has no sources.</p>;
  return (
    <div className="p-3">
      <p className="px-2 pb-2 text-[13px] text-muted">{count(answer.sources.length, "source")} for “{answer.answer.slice(0, 60)}{answer.answer.length > 60 ? "…" : ""}”</p>
      <SourceList sources={answer.sources} active={active} />
    </div>
  );
}

export function SourceList({ sources, active = null }: { sources: Source[]; active?: number | null }) {
  return (
    <ol className="space-y-1">
      {sources.map((source) => (
        <li key={source.id} data-source={source.id} aria-current={active === source.id ? "true" : undefined} className={cx("flex gap-2.5 rounded-lg p-2", active === source.id && "bg-accent-soft")}>
          <span className="mt-0.5 flex h-5 min-w-5 items-center justify-center rounded bg-sunken text-xs font-medium tabular-nums text-muted">{source.id}</span>
          <div className="min-w-0"><Outside href={source.source_url} className={cx("break-words", source.file_path && "path")}>{sourceName(source)}</Outside><p className="text-xs text-muted">{words(source.source_type)}{source.start_line && source.end_line ? `, lines ${source.start_line} to ${source.end_line}` : ""}</p>{source.snippet && <p className={cx("mt-1 line-clamp-4 break-words text-[12.5px] text-muted", source.file_path && "font-mono")}>{source.snippet}</p>}</div>
        </li>
      ))}
    </ol>
  );
}
