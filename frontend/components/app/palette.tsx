"use client";

import { CircleDot, FolderGit2, MessageSquareText, Plus, Search, type LucideIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { cx } from "@/components/ui";
import type { Issue } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { NAVIGATION } from "./navigation";
import { useApp } from "./provider";

type Command = { id: string; group: string; label: string; hint?: string; icon: LucideIcon; run: () => void };

export function Palette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (open && !ref.current?.open) ref.current?.showModal();
    if (!open && ref.current?.open) ref.current.close();
  }, [open]);
  // "close" arrives a moment after Escape. Without onCancel, Ctrl+K in between would be lost.
  return (
    <dialog ref={ref} aria-label="Search and commands" onCancel={onClose} onClose={(event) => !event.currentTarget.open && onClose()} onClick={(event) => event.target === ref.current && ref.current?.close()} className="mx-auto mt-[12vh] w-[min(calc(100vw-1.5rem),36rem)] rounded-2xl border bg-surface p-0 text-ink shadow-pop backdrop:bg-black/50">
      {open && <Commands close={() => ref.current?.close()} />}
    </dialog>
  );
}

function Commands({ close }: { close: () => void }) {
  const router = useRouter();
  const { repository, repositories, conversations, selectRepository, setConnecting } = useApp();
  const issues = useApi<Issue[]>(repository ? `/api/repositories/${repository.id}/issues` : null);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const list = useRef<HTMLUListElement>(null);

  const results = useMemo(() => {
    const go = (href: string) => () => { close(); router.push(href); };
    const text = query.trim().toLowerCase();
    const match = (value: string) => text.split(/\s+/).every((word) => value.toLowerCase().includes(word));
    const rows: Command[] = [];
    if (text && repository) rows.push({ id: "ask", group: "Ask", label: `Ask RHD: ${query.trim()}`, icon: MessageSquareText, run: go(`/chat?q=${encodeURIComponent(query.trim())}`) });
    for (const item of NAVIGATION.flatMap((section) => section.items)) if (match(`${item.label} ${item.about}`)) rows.push({ id: item.href, group: "Go to", label: item.label, hint: item.about, icon: item.icon, run: go(item.href) });
    if (match("connect add repository")) rows.push({ id: "connect", group: "Go to", label: "Connect a repository", icon: Plus, run: () => { close(); setConnecting(true); } });
    if (text) {
      for (const item of (issues.data ?? []).filter((issue) => match(`#${issue.github_issue_number} ${issue.title}`)).slice(0, 6)) rows.push({ id: `issue-${item.id}`, group: "Issues", label: `#${item.github_issue_number} ${item.title}`, icon: CircleDot, run: go(`/issues?issue=${item.id}`) });
      for (const item of conversations.filter((entry) => match(entry.title)).slice(0, 5)) rows.push({ id: item.id, group: "Conversations", label: item.title, icon: MessageSquareText, run: go(`/chat?c=${item.id}`) });
    }
    for (const item of (repositories ?? []).filter((entry) => entry.id !== repository?.id && match(entry.full_name)).slice(0, 5)) rows.push({ id: `repo-${item.id}`, group: "Switch repository", label: item.full_name, icon: FolderGit2, run: () => { close(); selectRepository(item.id); } });
    return rows;
  }, [query, repository, repositories, conversations, issues.data, close, router, selectRepository, setConnecting]);

  const index = Math.min(active, Math.max(results.length - 1, 0));
  useEffect(() => { list.current?.querySelector(`[data-index="${index}"]`)?.scrollIntoView({ block: "nearest" }); }, [index]);

  return (
    <>
      <div className="flex items-center gap-3 border-b px-4">
        <Search aria-hidden className="h-4 w-4 text-muted" />
        <input
          autoFocus
          role="combobox"
          aria-expanded="true"
          aria-controls="palette-results"
          aria-activedescendant={results.length ? `palette-${index}` : undefined}
          aria-label="Search pages, issues, conversations and repositories"
          placeholder="Search, jump or ask a question"
          value={query}
          onChange={(event) => { setQuery(event.target.value); setActive(0); }}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown") { event.preventDefault(); setActive((index + 1) % Math.max(results.length, 1)); }
            if (event.key === "ArrowUp") { event.preventDefault(); setActive((index - 1 + results.length) % Math.max(results.length, 1)); }
            if (event.key === "Enter") { event.preventDefault(); results[index]?.run(); }
          }}
          className="h-14 w-full bg-transparent text-base placeholder:text-muted focus-visible:outline-none"
        />
      </div>
      <ul ref={list} id="palette-results" role="listbox" aria-label="Results" className="max-h-[50vh] overflow-y-auto p-2">
        {results.map((item, position) => (
          <li key={item.id} role="presentation">
            {results[position - 1]?.group !== item.group && <p aria-hidden className="px-3 pb-1 pt-2 text-xs font-medium text-muted">{item.group}</p>}
            <div id={`palette-${position}`} data-index={position} role="option" aria-selected={position === index} onMouseMove={() => setActive(position)} onClick={item.run} className={cx("flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2", position === index && "bg-accent-soft")}>
              <item.icon aria-hidden className="h-4 w-4 shrink-0 text-muted" />
              <span className="min-w-0 flex-1 truncate">{item.label}</span>
              {item.hint && <span className="hidden truncate text-[13px] text-muted sm:block">{item.hint}</span>}
            </div>
          </li>
        ))}
        {results.length === 0 && <li className="px-3 py-8 text-center text-muted">Nothing matches.</li>}
      </ul>
    </>
  );
}
