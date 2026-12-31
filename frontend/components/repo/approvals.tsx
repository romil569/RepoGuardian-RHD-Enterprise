"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Loaded, Page } from "@/components/app/page";
import { useApp } from "@/components/app/provider";
import { Badge, Button, Card, cx, Empty, Failure, Outside, PageHeader, Segments } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { ago, words } from "@/lib/format";
import type { Recommendation } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const GROUPS = { waiting: ["Waiting", ["PENDING", "APPROVED", "EXECUTING", "FAILED"]], done: ["Decided", ["EXECUTED", "REJECTED", "CANCELLED"]] } as const;

function consequence(item: Recommendation): string {
  if (item.recommended_payload.comment_body) return `Posts this comment on issue #${item.issue_number}:`;
  if (item.recommended_payload.label) return `Adds the label “${item.recommended_payload.label}” to issue #${item.issue_number}.`;
  return "Marks this issue for a person to review. Nothing is posted to GitHub.";
}

export function ApprovalsView() {
  const { version, status } = useApp();
  const wanted = useSearchParams().get("item");
  const queue = useApi<Recommendation[]>(`/api/review-queue?limit=100`, version);
  const [group, setGroup] = useState<keyof typeof GROUPS>("waiting");
  const within = (name: keyof typeof GROUPS) => (queue.data ?? []).filter((item) => (GROUPS[name][1] as readonly string[]).includes(item.status));
  const rows = within(group);
  return (
    <Page>
      <PageHeader title="Approvals" description={status?.github_writes === "enabled_with_approval" ? `Suggested GitHub changes. Approving one posts it to ${status.write_repository}. Suggestions for other repositories cannot be posted.` : "Suggested GitHub changes. Posting is turned off on this server, so you can review them but nothing can be sent."} />
      <div className="mb-3"><Segments label="Approval state" value={group} onChange={setGroup} options={(Object.keys(GROUPS) as (keyof typeof GROUPS)[]).map((value) => ({ value, label: `${GROUPS[value][0]}${queue.data ? ` ${within(value).length}` : ""}` }))} /></div>
      <Loaded from={queue}>
        {() => rows.length === 0 ? <Card><Empty title={group === "waiting" ? "Nothing is waiting for you" : "No decisions yet"}>Suggestions appear here after you investigate an issue.</Empty></Card> : <ul className="space-y-4">{rows.map((item) => <Suggestion key={item.id} item={item} highlighted={String(item.id) === wanted} />)}</ul>}
      </Loaded>
    </Page>
  );
}

function Suggestion({ item, highlighted }: { item: Recommendation; highlighted: boolean }) {
  const { refresh, status } = useApp();
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => { if (highlighted) ref.current?.scrollIntoView({ block: "center" }); }, [highlighted]);

  const canPost = status?.github_writes === "enabled_with_approval" && status.write_repository?.toLowerCase() === item.repository.toLowerCase();
  const open = ["PENDING", "APPROVED", "FAILED"].includes(item.status);
  const payload = item.recommended_payload;

  async function decide(kind: "approve" | "reject") {
    setBusy(kind);
    setError(null);
    try {
      if (kind === "reject") await api(`/api/action-recommendations/${item.id}/reject`, { method: "POST", body: { reason: reason.trim() || null } });
      else {
        if (item.status === "PENDING") await api(`/api/action-recommendations/${item.id}/approve`, { method: "POST", body: {} });
        await api(`/api/action-recommendations/${item.id}/execute`, { method: "POST", body: {} });
      }
    } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "The decision could not be saved.");
    } finally {
      setBusy(null);
      refresh();
    }
  }

  return (
    <li ref={ref} className={cx("card p-4 sm:p-5", highlighted && "border-accent")}>
      <div className="flex flex-wrap items-center gap-2"><Badge code={item.status} /><span className="text-[13px] text-muted">{item.repository}, suggested {ago(item.created_at)}</span></div>
      <h2 className="mt-2 text-base">{words(item.action_type)}: <Outside href={item.issue_url}>#{item.issue_number} {item.issue_title}</Outside></h2>
      <p className="mt-1 text-muted">{item.reason}</p>
      <div className="mt-3 rounded-lg bg-sunken p-3">
        <p className="text-[13px] font-medium">{consequence(item)}</p>
        {payload.comment_body && <p className="mt-2 whitespace-pre-wrap break-words border-l-2 pl-3 text-[13px]">{payload.comment_body}</p>}
      </div>
      {item.failure_reason && <p className="mt-3 text-critical">{item.failure_reason}</p>}
      {error && <div className="mt-3"><Failure error={error} /></div>}
      {open && (rejecting ? (
        <form className="mt-4 flex flex-wrap gap-2" onSubmit={(event) => { event.preventDefault(); void decide("reject"); }}><input autoFocus value={reason} maxLength={1000} onChange={(event) => setReason(event.target.value)} aria-label="Reason (optional)" placeholder="Reason (optional)" className="field !w-auto min-w-0 flex-1 basis-60" /><Button type="submit" tone="danger" busy={busy === "reject"}>Reject</Button><Button onClick={() => setRejecting(false)}>Back</Button></form>
      ) : (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          {item.status !== "FAILED" && <Button tone="primary" busy={busy === "approve"} disabled={!canPost} onClick={() => void decide("approve")}>{payload.comment_body || payload.label ? "Approve and post" : "Approve"}</Button>}
          <Button onClick={() => setRejecting(true)}>Reject</Button>
          {!canPost && item.status !== "FAILED" && <p className="text-[13px] text-muted">Approval is off here: {status?.github_writes === "enabled_with_approval" ? "this repository is not the one writes are allowed for." : "GitHub writes are turned off."}</p>}
        </div>
      ))}
    </li>
  );
}
