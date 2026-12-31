"use client";

import { SourceList } from "@/components/chat/answer";
import { Badge, Dialog, type Tone } from "@/components/ui";
import { words } from "@/lib/format";
import type { ReportLabel, ReportStatement, Source } from "@/lib/types";

const LABELS: Record<ReportLabel, [Tone, string]> = {
  fact: ["good", "Read directly from GitHub or from a file. Open the source to check it."],
  interpretation: ["info", "Worked out by fixed rules. It can be wrong, so read the source before you act."],
  hypothesis: ["high", "A possible explanation that nobody has confirmed yet."],
  unknown: ["neutral", "This was not checked."]
};

export const isPossible = (label: ReportLabel) => label === "interpretation" || label === "hypothesis";
export const CHECK = "Check this yourself";

export function LabelBadge({ label }: { label: ReportLabel }) {
  return <Badge tone={LABELS[label][0]}>{words(label)}</Badge>;
}

/** Shows what a statement is based on, beside the page that it was opened from. */
export function EvidencePanel({ statement, sources, onClose }: { statement: ReportStatement | null; sources: Source[]; onClose: () => void }) {
  return (
    <Dialog title="Evidence" side="right" open={statement !== null} onClose={onClose}>
      {statement && (
        <div className="space-y-4 p-5">
          <div className="flex items-center gap-2"><LabelBadge label={statement.label} />{isPossible(statement.label) && <span className="text-[13px] font-medium text-high">{CHECK}</span>}</div>
          <p className="break-words text-base leading-relaxed">{statement.text}</p>
          <p className="text-[13px] text-muted">{LABELS[statement.label][1]}</p>
          <section>
            <h3 className="mb-1 text-[13px]">Sources</h3>
            <div className="-mx-2"><SourceList sources={sources.filter((source) => statement.sources.includes(source.id))} /></div>
          </section>
        </div>
      )}
    </Dialog>
  );
}
