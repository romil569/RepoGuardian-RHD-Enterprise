"use client";

import { Plus, RefreshCw, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Page } from "@/components/app/page";
import { useApp } from "@/components/app/provider";
import { Badge, Button, Card, Dialog, Empty, Failure, Loading, Outside, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { ago, count, words } from "@/lib/format";
import type { Repo } from "@/lib/types";

export function RepositoriesView() {
  const { repositories, repository, selectRepository, setConnecting, analyze, job, refresh, status } = useApp();
  const router = useRouter();
  const [removing, setRemoving] = useState<Repo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const active = job?.status === "RUNNING" || job?.status === "QUEUED" ? job.name : null;

  async function remove(item: Repo) {
    setRemoving(null);
    setError(null);
    try {
      await api(`/api/repositories/${item.id}`, { method: "DELETE" });
      refresh();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "The repository could not be removed.");
    }
  }

  return (
    <Page>
      <PageHeader title="Repositories" description="RepoGuardian keeps a copy of what it read, so pages load fast and work between syncs." actions={<Button tone="primary" icon={Plus} onClick={() => setConnecting(true)}>Connect repository</Button>} />
      {error && <div className="mb-4"><Failure error={error} /></div>}
      <Card>
        {!repositories ? <Loading /> : repositories.length === 0 ? <Empty title="No repository is connected">Connect one to see its triage, risks and architecture.</Empty> : (
          <ul className="divide-y">
            {repositories.map((item) => (
              <li key={item.id} className="flex flex-wrap items-center gap-3 px-4 py-4 sm:px-5">
                <div className="min-w-0 flex-1 basis-72">
                  <p className="flex flex-wrap items-center gap-2"><Outside href={item.html_url} className="font-medium">{item.full_name}</Outside>{item.id === repository?.id && <Badge tone="info">Selected</Badge>}{item.is_private && <Badge>Private</Badge>}</p>
                  {item.description && <p className="truncate text-muted">{item.description}</p>}
                  <p className="text-[13px] text-muted">{item.last_synced_at ? `${count(item.open_issues, "open issue")}, ${count(item.open_pull_requests, "open pull request")}, ${item.source_analyzed ? `${count(item.files_read, "file")} read` : "source not read"}, synced ${ago(item.last_synced_at)}` : "Not analyzed yet"}. {words(item.access_mode)}.</p>
                </div>
                <div className="flex gap-2">
                  <Button small onClick={() => { selectRepository(item.id); router.push("/"); }}>Open</Button>
                  <Button small icon={RefreshCw} busy={active === item.full_name} onClick={() => { setError(null); analyze(item.full_name).catch((problem: Error) => setError(problem.message)); }}>{item.last_synced_at ? "Refresh" : "Analyze"}</Button>
                  {status?.mode !== "PUBLIC_READ_ONLY" && <Button small tone="danger" icon={Trash2} disabled={active === item.full_name} aria-label={`Remove ${item.full_name}`} onClick={() => setRemoving(item)}>Remove</Button>}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Dialog title="Remove this repository?" open={removing !== null} onClose={() => setRemoving(null)}>
        <div className="p-5"><p>This deletes RepoGuardian’s copy of {removing?.full_name}, including its conversations, investigations and pending approvals. The repository on GitHub is not touched.</p><div className="mt-5 flex justify-end gap-2"><Button onClick={() => setRemoving(null)}>Keep it</Button><Button tone="danger" onClick={() => removing && void remove(removing)}>Remove</Button></div></div>
      </Dialog>
    </Page>
  );
}
