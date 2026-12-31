"use client";

import { ShieldCheck, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { Loaded, Page } from "@/components/app/page";
import { useApp } from "@/components/app/provider";
import { Button, Card, Empty, PageHeader } from "@/components/ui";
import { count, dateTime, words } from "@/lib/format";
import type { AuditEvent } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const SIZE = 25;
const TYPES = ["REPOSITORY_CONNECTED", "ANALYSIS_COMPLETED", "ANALYSIS_FAILED", "RHD_QUERY_ANSWERED", "INVESTIGATION_COMPLETED", "RECOMMENDATION_CREATED", "RECOMMENDATION_APPROVED", "RECOMMENDATION_REJECTED", "GITHUB_ACTION_EXECUTED", "GITHUB_ACTION_FAILED", "POLICY_BLOCKED_ACTION", "FEEDBACK_SUBMITTED", "REPOSITORY_DELETED", "CONVERSATION_DELETED"];

export function AuditView() {
  const { repositories, version } = useApp();
  const [type, setType] = useState("");
  const [repository, setRepository] = useState("");
  const [page, setPage] = useState(0);
  const query = new URLSearchParams({ limit: String(SIZE), offset: String(page * SIZE) });
  if (type) query.set("event_type", type);
  if (repository) query.set("repository_id", repository);
  const events = useApi<{ total: number; items: AuditEvent[] }>(`/api/audit-log?${query}`, version);
  const chain = useApi<{ status: string; checked: number; limitation: string }>(`/api/audit-log/verify`, version);
  const intact = chain.data?.status === "INTACT";
  return (
    <Page>
      <PageHeader title="Audit log" description="What RepoGuardian did, and which decisions people made." />
      {chain.data && <div className={`mb-5 flex gap-3 rounded-xl px-4 py-3 ${intact ? "bg-good-soft text-good" : "bg-critical-soft text-critical"}`}>{intact ? <ShieldCheck aria-hidden className="h-5 w-5 shrink-0" /> : <ShieldAlert aria-hidden className="h-5 w-5 shrink-0" />}<p>{intact ? `The log is consistent. ${count(chain.data.checked, "entry", "entries")} checked.` : "Some entries were changed after they were written."} <span className="opacity-90">{chain.data.limitation}</span></p></div>}
      <div className="mb-3 flex flex-wrap gap-2">
        <select aria-label="Event type" value={type} onChange={(event) => { setType(event.target.value); setPage(0); }} className="field !h-9 !w-auto max-w-full"><option value="">All events</option>{TYPES.map((item) => <option key={item} value={item}>{words(item)}</option>)}</select>
        <select aria-label="Repository" value={repository} onChange={(event) => { setRepository(event.target.value); setPage(0); }} className="field !h-9 !w-auto max-w-full"><option value="">All repositories</option>{repositories?.map((item) => <option key={item.id} value={item.id}>{item.full_name}</option>)}</select>
      </div>
      <Card>
        <Loaded from={events} rows={8}>
          {(data) => data.items.length === 0 ? <Empty title="No entries">Nothing matches this filter yet.</Empty> : (
            <>
              <ul className="divide-y">{data.items.map((item) => <li key={item.id} className="flex flex-wrap gap-x-4 gap-y-0.5 px-4 py-2.5 sm:px-5"><time className="w-40 shrink-0 text-[13px] tabular-nums text-muted">{dateTime(item.created_at)}</time><div className="min-w-0 flex-1 basis-64"><p className="break-words">{item.safe_summary}</p><p className="text-[13px] text-muted">{words(item.event_type)}, by {item.actor}</p></div></li>)}</ul>
              <div className="flex items-center justify-between border-t px-4 py-2.5 text-[13px] text-muted sm:px-5"><span>{page * SIZE + 1} to {page * SIZE + data.items.length} of {data.total}</span><span className="flex gap-2"><Button small disabled={page === 0} onClick={() => setPage(page - 1)}>Newer</Button><Button small disabled={(page + 1) * SIZE >= data.total} onClick={() => setPage(page + 1)}>Older</Button></span></div>
            </>
          )}
        </Loaded>
      </Card>
    </Page>
  );
}
