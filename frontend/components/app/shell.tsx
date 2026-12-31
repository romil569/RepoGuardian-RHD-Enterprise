"use client";

import { Bell, Check, ChevronsUpDown, Loader2, Menu, Monitor, Moon, MoreHorizontal, PanelLeft, Plus, Search, Sun, SquarePen } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState, type ReactNode } from "react";
import { Button, cx, Dialog, Failure, IconButton } from "@/components/ui";
import { api } from "@/lib/api";
import { ago, words } from "@/lib/format";
import type { Conversation } from "@/lib/types";
import { ConnectDialog } from "./connect";
import { NAVIGATION } from "./navigation";
import { Palette } from "./palette";
import { useApp } from "./provider";

/** A small popup that closes on Escape, on outside click and after a choice. */
function Popup({ label, trigger, children, align = "right", className }: { label: string; trigger: ReactNode; children: (close: () => void) => ReactNode; align?: "left" | "right"; className?: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => !ref.current?.contains(event.target as Node) && setOpen(false);
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      ref.current?.querySelector("button")?.focus();
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  return (
    <div ref={ref} className={cx("relative", className)}>
      <button type="button" aria-label={label} title={label} aria-expanded={open} onClick={() => setOpen(!open)} className="flex h-9 w-full min-w-9 items-center justify-center gap-2 rounded-lg px-2 text-muted hover:bg-sunken hover:text-ink">{trigger}</button>
      {open && <div className={cx("absolute top-full z-30 mt-1 w-[min(20rem,calc(100vw-1.5rem))] rounded-xl border bg-surface p-1.5 shadow-pop", align === "right" ? "right-0" : "left-0")}>{children(() => setOpen(false))}</div>}
    </div>
  );
}

const ITEM = "flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left hover:bg-sunken";

function RepositorySwitcher() {
  const { repositories, repository, selectRepository, setConnecting } = useApp();
  if (!repositories?.length) return <Button small icon={Plus} onClick={() => setConnecting(true)}>Connect repository</Button>;
  return (
    <Popup align="left" className="min-w-0 max-w-[22rem]" label={`Repository: ${repository?.full_name}. Switch`} trigger={<><span className="min-w-0 truncate font-medium text-ink">{repository?.full_name}</span><ChevronsUpDown aria-hidden className="h-4 w-4 shrink-0" /></>}>
      {(close) => (
        <>
          <ul className="max-h-72 overflow-y-auto">
            {repositories.map((item) => (
              <li key={item.id}>
                <button type="button" aria-current={item.id === repository?.id} className={ITEM} onClick={() => { selectRepository(item.id); close(); }}>
                  <span className="min-w-0 flex-1"><span className="block truncate font-medium">{item.full_name}</span><span className="block text-xs text-muted">{words(item.access_mode)}, {item.last_synced_at ? `synced ${ago(item.last_synced_at)}` : "not analyzed yet"}</span></span>
                  {item.id === repository?.id && <Check aria-hidden className="h-4 w-4 text-accent" />}
                </button>
              </li>
            ))}
          </ul>
          <button type="button" className={cx(ITEM, "mt-1 border-t !rounded-t-none pt-2.5 text-accent")} onClick={() => { close(); setConnecting(true); }}><Plus aria-hidden className="h-4 w-4" />Connect a repository</button>
        </>
      )}
    </Popup>
  );
}

function Notifications() {
  const { notices } = useApp();
  const waiting = notices.filter((item) => item.kind !== "running").length;
  return (
    <Popup label={waiting ? `Notifications: ${waiting} need attention` : "Notifications"} trigger={<span className="relative"><Bell aria-hidden className="h-[18px] w-[18px]" />{waiting > 0 && <span className="absolute -right-1.5 -top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-critical px-1 text-[10px] font-semibold text-surface">{waiting}</span>}</span>}>
      {(close) => notices.length === 0 ? <p className="px-3 py-6 text-center text-muted">Nothing needs you right now.</p> : (
        <ul className="max-h-96 overflow-y-auto">
          {notices.map((item) => (
            <li key={item.id}>
              <Link href={item.href} onClick={close} className={cx(ITEM, "!items-start")}>
                {item.kind === "running" ? <Loader2 aria-hidden className="mt-1 h-3.5 w-3.5 shrink-0 animate-spin text-accent" /> : <span aria-hidden className={cx("mt-1.5 h-2 w-2 shrink-0 rounded-full", item.kind === "failed" ? "bg-critical" : "bg-high")} />}
                <span className="min-w-0"><span className="block font-medium">{item.title}</span><span className="line-clamp-2 text-[13px] text-muted">{item.detail}</span><span className="text-xs text-muted">{item.repository}{item.at && `, ${ago(item.at)}`}</span></span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Popup>
  );
}

const THEMES = [["light", "Light", Sun], ["dark", "Dark", Moon], ["system", "Same as this device", Monitor]] as const;

function ThemeMenu() {
  const { theme, setTheme } = useApp();
  const Icon = THEMES.find(([value]) => value === theme)?.[2] ?? Monitor;
  return (
    <Popup label="Theme" trigger={<Icon aria-hidden className="h-[18px] w-[18px]" />}>
      {(close) => THEMES.map(([value, label, ThemeIcon]) => (
        <button key={value} type="button" aria-pressed={theme === value} className={ITEM} onClick={() => { setTheme(value); close(); }}><ThemeIcon aria-hidden className="h-4 w-4 text-muted" /><span className="flex-1">{label}</span>{theme === value && <Check aria-hidden className="h-4 w-4 text-accent" />}</button>
      ))}
    </Popup>
  );
}

function ConversationRow({ item, current, onNavigate }: { item: Conversation; current: boolean; onNavigate?: () => void }) {
  const { refreshConversations } = useApp();
  const router = useRouter();
  const [mode, setMode] = useState<"rename" | "delete" | null>(null);
  const [title, setTitle] = useState(item.title);
  const [error, setError] = useState<string | null>(null);

  async function finish(work: Promise<unknown>, leaves = false) {
    try {
      await work;
      setMode(null);
      refreshConversations();
      if (leaves && current) router.push("/chat");
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "That did not work.");
    }
  }

  return (
    <li className={cx("group relative flex items-center rounded-lg", current ? "bg-accent-soft" : "hover:bg-sunken")}>
      <Link href={`/chat?c=${item.id}`} onClick={onNavigate} aria-current={current ? "page" : undefined} title={item.title} className="min-w-0 flex-1 truncate rounded-lg px-2.5 py-1.5 text-[13px]">{item.title}</Link>
      <button type="button" aria-label={`Options for ${item.title}`} onClick={() => { setTitle(item.title); setError(null); setMode("rename"); }} className="mr-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-muted opacity-0 hover:text-ink focus-visible:opacity-100 group-hover:opacity-100 [@media(hover:none)]:opacity-100"><MoreHorizontal aria-hidden className="h-4 w-4" /></button>
      <Dialog title={mode === "delete" ? "Delete this conversation?" : "Conversation"} open={mode !== null} onClose={() => setMode(null)}>
        <div className="space-y-4 p-5">
          {error && <Failure error={error} />}
          {mode === "delete" ? (
            <>
              <p>“{item.title}” and its answers will be removed from this server. This cannot be undone.</p>
              <div className="flex justify-end gap-2"><Button onClick={() => setMode("rename")}>Keep it</Button><Button tone="danger" onClick={() => void finish(api(`/api/v5/conversations/${item.id}`, { method: "DELETE" }), true)}>Delete</Button></div>
            </>
          ) : (
            <form onSubmit={(event) => { event.preventDefault(); if (title.trim()) void finish(api(`/api/v5/conversations/${item.id}`, { method: "PATCH", body: { title: title.trim() } })); }}>
              <label className="font-medium">Name<input autoFocus value={title} maxLength={120} onChange={(event) => setTitle(event.target.value)} className="field mt-1.5" /></label>
              <div className="mt-4 flex justify-between gap-2"><Button tone="danger" onClick={() => setMode("delete")}>Delete</Button><Button type="submit" tone="primary" disabled={!title.trim()}>Save</Button></div>
            </form>
          )}
        </div>
      </Dialog>
    </li>
  );
}

function Conversations({ onNavigate }: { onNavigate?: () => void }) {
  const { conversations } = useApp();
  const current = useSearchParams().get("c");
  const [query, setQuery] = useState("");
  const shown = conversations.filter((item) => `${item.title} ${item.repository}`.toLowerCase().includes(query.trim().toLowerCase()));
  return (
    <section aria-label="Conversations" className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center justify-between px-2.5 pb-1"><h2 className="text-xs font-medium tracking-normal text-muted">Conversations</h2></div>
      {conversations.length > 5 && <input type="search" value={query} onChange={(event) => setQuery(event.target.value)} aria-label="Search conversations" placeholder="Search conversations" className="field mb-1 !h-8 text-[13px]" />}
      <ul className="min-h-0 flex-1 overflow-y-auto">
        {shown.map((item) => <ConversationRow key={item.id} item={item} current={item.id === current} onNavigate={onNavigate} />)}
        {shown.length === 0 && <li className="px-2.5 py-1.5 text-[13px] text-muted">{query ? "No conversation matches." : "Your questions will appear here."}</li>}
      </ul>
    </section>
  );
}

function SideNavigation({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const { notices } = useApp();
  const decisions = notices.filter((item) => item.kind === "decision").length;
  return (
    <div className="flex h-full min-h-0 flex-col gap-4 p-3">
      <Link href="/" onClick={onNavigate} className="flex items-center gap-2.5 px-2.5 pt-1.5">
        <svg aria-hidden viewBox="0 0 24 24" className="h-6 w-6 text-accent"><path fill="currentColor" d="M12 1.5 3 5v6.2c0 5.3 3.7 9.6 9 11.3 5.3-1.7 9-6 9-11.3V5l-9-3.5Z" /><path d="M8.5 8v8m0-4.5c4 0 6.5-.6 6.5-3" fill="none" stroke="rgb(var(--surface))" strokeWidth="1.8" strokeLinecap="round" /><circle cx="15" cy="7.6" r="1.6" fill="rgb(var(--surface))" /></svg>
        <span className="text-[15px] font-semibold tracking-tight">RepoGuardian</span>
      </Link>
      <Link href="/chat" onClick={onNavigate} className="flex h-10 items-center justify-center gap-2 rounded-lg bg-accent font-medium text-accent-on hover:opacity-90"><SquarePen aria-hidden className="h-4 w-4" />New conversation</Link>
      <nav aria-label="Main" className="space-y-4">
        {NAVIGATION.map((section) => (
          <div key={section.title}>
            <h2 className="px-2.5 pb-1 text-xs font-medium tracking-normal text-muted">{section.title}</h2>
            <ul>
              {section.items.map((item) => {
                const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
                return (
                  <li key={item.href}>
                    <Link href={item.href} onClick={onNavigate} aria-current={active ? "page" : undefined} className={cx("flex items-center gap-2.5 rounded-lg px-2.5 py-1.5", active ? "bg-sunken font-medium text-ink" : "text-muted hover:bg-sunken hover:text-ink")}>
                      <item.icon aria-hidden className={cx("h-4 w-4", active && "text-accent")} />
                      <span className="flex-1">{item.label}</span>
                      {item.href === "/review-queue" && decisions > 0 && <span className="rounded-md bg-high-soft px-1.5 text-xs font-medium text-high">{decisions}<span className="sr-only"> waiting</span></span>}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>
      <Suspense><Conversations onNavigate={onNavigate} /></Suspense>
    </div>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const { repositoriesError, refresh } = useApp();
  const pathname = usePathname();
  const [palette, setPalette] = useState(false);
  const [menu, setMenu] = useState(false);
  const [wide, setWide] = useState(true);

  useEffect(() => {
    const open = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") { event.preventDefault(); setPalette((value) => !value); }
    };
    window.addEventListener("keydown", open);
    return () => window.removeEventListener("keydown", open);
  }, []);

  return (
    <div className="flex h-dvh overflow-hidden">
      <a href="#main" className="sr-only z-50 rounded-lg bg-accent px-4 py-2 text-accent-on focus:not-sr-only focus:fixed focus:left-3 focus:top-3">Skip to content</a>
      {wide && <aside className="no-print hidden w-60 shrink-0 border-r bg-surface lg:block"><SideNavigation /></aside>}
      <Dialog title="Menu" side="left" open={menu} onClose={() => setMenu(false)}><div className="h-[calc(100dvh-4rem)]"><SideNavigation onNavigate={() => setMenu(false)} /></div></Dialog>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="no-print flex h-14 shrink-0 items-center gap-1.5 border-b bg-surface px-2 sm:px-3">
          <IconButton icon={Menu} label="Open menu" className="lg:hidden" onClick={() => setMenu(true)} />
          <IconButton icon={PanelLeft} label={wide ? "Hide sidebar" : "Show sidebar"} aria-expanded={wide} className="hidden lg:inline-flex" onClick={() => setWide(!wide)} />
          <RepositorySwitcher />
          <div className="flex-1" />
          <button type="button" onClick={() => setPalette(true)} aria-label="Search and commands" className="flex h-9 items-center gap-2 rounded-lg px-2.5 text-muted hover:bg-sunken hover:text-ink sm:w-56 sm:border">
            <Search aria-hidden className="h-4 w-4" /><span className="hidden flex-1 text-left text-[13px] sm:block">Search or jump to</span><kbd className="hidden rounded border px-1.5 text-[11px] sm:block">Ctrl K</kbd>
          </button>
          <Notifications />
          <ThemeMenu />
        </header>
        <main id="main" tabIndex={-1} key={pathname} className="relative min-h-0 flex-1 overflow-y-auto focus-visible:outline-none">
          {repositoriesError && pathname !== "/settings" ? <div className="mx-auto max-w-3xl p-6"><Failure error={repositoriesError} retry={refresh} /></div> : children}
        </main>
      </div>
      <ConnectDialog />
      <Palette open={palette} onClose={() => setPalette(false)} />
    </div>
  );
}
