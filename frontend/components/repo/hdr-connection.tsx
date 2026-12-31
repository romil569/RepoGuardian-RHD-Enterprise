"use client";

import { Cable, Check, Copy, FolderDown, Loader2, PlugZap, RefreshCw, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { deckFonts } from "@/app/fonts";
import { useApp } from "@/components/app/provider";
import { Loaded } from "@/components/app/page";
import { Badge, Button, Card, cx, Failure, Segments } from "@/components/ui";
import { Deck } from "@/components/deck/deck";
import { Ignition, IGNITE_MS, LAND_MS, RETREAT_MS, trace, type Act, type Traced } from "@/components/deck/ignition";
import { isDone, useRun, type Run } from "@/components/deck/use-run";
import { useSession } from "@/components/deck/use-session";
import { api, ApiError } from "@/lib/api";
import type { HdrSession, HdrSetup, Repo } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import "@/components/deck/deck.css";

type Mode = "normal" | "charge" | "retreat" | "ignite" | "deck" | "land" | "aside";
type Problem = { reason: string; next: string };
type Link = ReturnType<typeof useSession>;

const shell = () => document.getElementById("main")?.parentElement?.parentElement ?? null;
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const gb = (bytes: number, digits = 0) => `${(bytes / 1024 ** 3).toFixed(digits)} GB`;
const disk = (bytes: number) => `${(bytes / 1e9).toFixed(1)} GB`;

/** Connect HDR: what it needs, the connection itself, and the Command Deck once it is real. */
export function HdrConnection({ repository }: { repository: Repo }) {
  const { version, refresh } = useApp();
  const setup = useApi<HdrSetup>(`/api/repositories/${repository.id}/hdr/setup`, version);
  const link = useSession(repository.id);
  return <Loaded from={setup} rows={4}>{(data) => <Connection repository={repository} setup={data} link={link} reload={setup.reload} refresh={refresh} />}</Loaded>;
}

function Connection({ repository, setup, link, reload, refresh }: { repository: Repo; setup: HdrSetup; link: Link; reload: () => void; refresh: () => void }) {
  const { session, gone } = link;
  const installed = setup.models.map((item) => item.name);
  const [chosen, setChosen] = useState<Change>({});
  const speed = chosen.speed ?? setup.choice.speed ?? "fast", suggestion = setup.suggestions[speed];
  const model = chosen.model ?? (setup.choice.model && installed.includes(setup.choice.model) && (setup.choice.speed ?? "fast") === speed ? setup.choice.model : installed.includes(suggestion.model) ? suggestion.model : installed[0] ?? suggestion.model);
  const clone = chosen.clone ?? setup.choice.clone ?? setup.clones[0] ?? "";
  const plan = chosen.plan ?? setup.choice.plan_only ?? suggestion.plan_only;

  const [mode, setMode] = useState<Mode>("normal");
  const [problem, setProblem] = useState<Problem | null>(null);
  const [left, setLeft] = useState<string | null>(null);
  const [scene, setScene] = useState<{ traced: Traced; origin: { x: number; y: number } } | null>(null);
  const connect = useRef<HTMLButtonElement>(null), notice = useRef<HTMLDivElement>(null), stage = useRef<HTMLDivElement>(null), timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const began = useRef(0), stay = useRef(false);
  const covered = mode !== "normal" && mode !== "aside";
  const live = !!session && session.phase !== "connecting" && session.phase !== "refused" && !session.lost && !gone;

  const clear = () => { timers.current.forEach(clearTimeout); timers.current = []; };
  const later = (work: () => void, wait: number) => { timers.current.push(setTimeout(work, wait)); };
  useEffect(() => clear, []);
  useEffect(() => { const page = shell(); if (page) page.inert = covered; return () => { if (page) page.inert = false; }; }, [covered]);
  useEffect(() => {
    if (mode === "deck" && !document.activeElement?.closest(".deck")) (stage.current?.querySelector<HTMLElement>(".is-approve:not(:disabled)") ?? stage.current?.querySelector<HTMLElement>(".key:not(:disabled), .leave button"))?.focus({ preventScroll: true });
    if (mode === "normal" && (problem || left)) notice.current?.focus();
  }, [mode, problem, left]);

  const look = useCallback(() => {
    const page = shell(), box = connect.current?.getBoundingClientRect();
    const origin = box ? { x: box.left + box.width / 2, y: box.top + box.height / 2 } : { x: innerWidth / 2, y: innerHeight / 2 };
    setScene(page && !calm() ? { traced: trace(page, origin), origin } : null);
  }, []);
  const back = (why: Problem) => { clear(); setMode("retreat"); later(() => { setProblem(why); setMode("normal"); link.forget(); reload(); }, calm() ? 150 : RETREAT_MS); };
  const start = async () => {
    clear(); setProblem(null); setLeft(null); look(); setMode("charge");
    began.current = performance.now(); stay.current = false;
    await link.send("", { clone, model, plan_only: plan, speed });
  };
  const cancel = () => { void link.disconnect(); back({ reason: "You cancelled the connection.", next: "Nothing was changed. Connect again when you are ready." }); };
  const leave = (why: Problem | null, note: string | null) => { clear(); look(); setMode("land"); later(() => { setProblem(why); setLeft(note); setMode("normal"); refresh(); }, calm() ? 150 : LAND_MS); };
  const quit = () => {
    const kept = session?.findings.filter(isDone).length ?? 0;
    void link.disconnect().then(reload);
    leave(null, `HDR is disconnected. ${kept ? `${kept} local ${kept === 1 ? "commit is" : "commits are"} kept.` : "Nothing was committed."}${session?.phase === "commit" ? " The change you had not approved is saved as a patch file." : ""}`);
  };

  // The neon look opens only when the server says that HDR is connected.
  const step = useRef<() => void>(undefined);
  useEffect(() => {
    step.current = () => {
      const refused = link.error ? { reason: link.error, next: "Your report is unchanged." } : gone ? { reason: gone, next: "Start RepoGuardian, then connect again." } : session?.problem ?? session?.lost ?? null;
      if (mode === "charge" && !stay.current) {
        if (live && !link.busy) { stay.current = true; later(() => { setMode("ignite"); later(() => setMode("deck"), calm() ? 150 : IGNITE_MS); }, Math.max(calm() ? 0 : 450, 1100 - (performance.now() - began.current))); }
        else if (refused && !link.busy && session?.phase !== "connecting") { stay.current = true; later(() => back(refused), 2600); }
      } else if ((mode === "deck" || mode === "ignite" || mode === "aside") && (session?.lost || gone) && !stay.current) {
        stay.current = true;
        const why = session?.lost ?? { reason: gone!, next: "Your finished commits are kept. Start RepoGuardian, then connect again." };
        const end = () => { if (gone) link.forget(); };
        if (mode === "aside") { setProblem(why); setMode("normal"); end(); } else { clear(); setMode("deck"); later(() => { leave(why, null); later(end, LAND_MS); }, calm() ? 600 : 1900); }
      }
    };
    step.current();
  });
  useEffect(() => { if (mode === "deck" && live) stay.current = false; }, [mode, live]);

  const escape = useRef<() => void>(undefined);
  useEffect(() => { escape.current = mode === "charge" ? cancel : mode === "ignite" ? () => { clear(); setMode("deck"); } : undefined; });
  useEffect(() => { const press = (event: KeyboardEvent) => { if (event.key === "Escape") escape.current?.(); }; addEventListener("keydown", press); return () => removeEventListener("keydown", press); }, []);
  const target = useCallback(() => stage.current?.querySelector("[data-beam]")?.getBoundingClientRect(), []);

  const showDeck = (mode === "ignite" || mode === "deck" || mode === "land") && !!session;
  const act: Act | null = mode === "charge" || mode === "ignite" || mode === "retreat" || mode === "land" ? mode : null;
  const open = live && (mode === "normal" || mode === "aside");
  const failed = !!(link.error || session?.phase === "refused");

  return (
    <>
      <div ref={notice} tabIndex={-1} className="focus-visible:outline-none">
        {problem && (
          <div role="alert" className="mb-5 flex flex-wrap items-center gap-3 rounded-xl border border-critical/30 bg-critical-soft px-4 py-3">
            <div className="min-w-0 flex-1 basis-72 break-words"><p className="font-medium text-critical">{problem.reason}</p><p className="mt-0.5">{problem.next}</p></div>
            <Button small onClick={() => void start()}>Connect again</Button>
          </div>
        )}
        {left && <p role="status" className="mb-5 rounded-xl bg-info-soft px-4 py-3 text-info">{left}</p>}
      </div>
      <Card title="HDR on this computer" action={open && session ? <Badge tone="good">Connected</Badge> : undefined}>
        <div className="space-y-4 px-4 pb-4 pt-1 sm:px-5">
          {open && session ? <p className="text-muted">HDR works with {session.model} in <code className="break-all">{session.clone}</code>.</p> : <Setup repository={repository} setup={setup} model={model} clone={clone} plan={plan} speed={speed} onChange={(change) => setChosen((old) => ({ ...old, ...change }))} reload={reload} />}
          {open ? <Button tone="primary" icon={PlugZap} onClick={() => { look(); stay.current = false; setProblem(null); setLeft(null); setMode("deck"); }}>Open the Command Deck</Button>
            : <button ref={connect} type="button" onClick={() => void start()} className="inline-flex h-10 shrink-0 items-center justify-center gap-2 rounded-lg bg-accent px-4 font-medium text-accent-on transition hover:opacity-90"><Cable aria-hidden className="h-4 w-4" />Connect HDR</button>}
          <p className="text-[13px] text-muted">HDR shows a plan first. It asks you before it changes code, before it runs the project&apos;s tests and before each commit. It never pushes to GitHub.</p>
        </div>
      </Card>
      {covered && createPortal(
        <div ref={stage} className={cx("hdr-stage", deckFonts, `is-${mode}`)}>
          <div className="stage-dim" />
          {showDeck && <LiveDeck session={session} link={link} repository={repository} motion={mode === "ignite" ? "assemble" : mode === "land" ? "leave" : "steady"} onNormal={() => { setMode("aside"); refresh(); }} onDisconnect={quit} />}
          {act && scene && <Ignition key={mode === "land" ? "land" : "out"} act={act} traced={scene.traced} origin={scene.origin} target={target} />}
          {(mode === "charge" || mode === "retreat") && (
            <div className="plate" role="status">
              <p className="plate-title">{mode === "retreat" || failed ? "HDR did not connect" : live ? "HDR is connected" : "Connecting to HDR"}</p>
              <Checks session={session} model={model} error={link.error} />
              <button type="button" autoFocus disabled={mode === "retreat" || live} onClick={() => (failed ? back(session?.problem ?? { reason: link.error ?? "HDR did not connect.", next: "Your report is unchanged." }) : cancel())}>{failed ? "Close" : "Cancel"}</button>
            </div>
          )}
          {mode === "ignite" && <button type="button" className="skip" onClick={() => { clear(); setMode("deck"); }}>Skip</button>}
        </div>, document.body)}
    </>
  );
}

function LiveDeck({ session, link, ...rest }: { session: HdrSession; link: Link; repository: Repo; motion: "assemble" | "steady" | "leave"; onNormal: () => void; onDisconnect: () => void }) {
  const run: Run = useRun(session, link.send, link.busy, !!link.gone);
  return <Deck run={run} motion={rest.motion} repository={rest.repository.full_name} repositoryId={rest.repository.id} error={link.error} onNormal={rest.onNormal} onDisconnect={rest.onDisconnect} />;
}

function Checks({ session, model, error }: { session: HdrSession | null; model: string; error: string | null }) {
  const asking = { ollama: "Looking for Ollama on this computer", clone: "Checking your copy of the repository", model: `Waiting for an answer from ${model}` };
  const rows = session?.checks ?? (["ollama", "clone", "model"] as const).map((name, index) => ({ name, state: error ? ("skipped" as const) : index ? ("waiting" as const) : ("asking" as const), text: "" }));
  return (
    <>
      <ul>{rows.map(({ name, state, text }) => <li key={name} className={`is-${state}`}>{state === "ok" ? <Check aria-hidden /> : state === "failed" ? <X aria-hidden /> : state === "asking" ? <Loader2 aria-hidden className="turn" /> : <i aria-hidden />}<span>{state === "skipped" ? "Not checked" : (state === "ok" || state === "failed") && text ? text : asking[name]}</span></li>)}</ul>
      {error && <p className="plate-error">{error}</p>}
    </>
  );
}

type Change = { model?: string; clone?: string; plan?: boolean; speed?: "fast" | "careful" };
type SetupProps = { repository: Repo; setup: HdrSetup; model: string; clone: string; plan: boolean; speed: "fast" | "careful"; onChange: (change: Change) => void; reload: () => void };

function Setup({ repository, setup, model, clone, plan, speed, onChange, reload }: SetupProps) {
  const [busy, setBusy] = useState(false), [error, setError] = useState<string | null>(null);
  const { memory, graphics } = setup, suggestion = setup.suggestions[speed], current = setup.models.find((item) => item.name === model), other = !!clone && !setup.clones.includes(clone);
  async function copy() {
    setBusy(true); setError(null);
    try { onChange({ clone: (await api<{ clone: string }>(`/api/repositories/${repository.id}/hdr/clone`, { method: "POST" })).clone }); reload(); } catch (problem) { setError(problem instanceof ApiError ? problem.message : "That did not work."); } finally { setBusy(false); }
  }
  const field = "mt-1 h-10 w-full rounded-lg border bg-surface px-3";
  return (
    <div className="grid gap-x-8 gap-y-4 lg:grid-cols-2">
      <div>
        <label className="font-medium" htmlFor="hdr-model">AI model</label>
        {!setup.ollama ? <div className="mt-1 rounded-lg bg-high-soft px-3 py-2 text-high"><p>Ollama is not running. It is a free program that runs AI models on your own computer.</p><p className="mt-1">Open it from the Start menu, or <a className="underline" href="https://ollama.com/download" target="_blank" rel="noreferrer">get it from ollama.com</a>. Then check again.</p><div className="mt-2"><Button small icon={RefreshCw} onClick={reload}>Check again</Button></div></div>
          : setup.models.length ? <select id="hdr-model" className={field} value={model} onChange={(event) => onChange({ model: event.target.value })}>{setup.models.map((item) => <option key={item.name} value={item.name}>{item.name}{item.name === suggestion.model ? " (suggested)" : ""}</option>)}</select>
            : <p className="mt-1 text-muted">No model is installed yet.</p>}
        {current && <p className="mt-1.5 text-[13px] text-muted">{disk(current.size)}. {current.license ?? "License unknown"}. {current.note}</p>}
        {setup.ollama && !setup.models.some((item) => item.name === suggestion.model) && <div className="mt-2 text-[13px] text-muted"><p>Suggested for this computer: {suggestion.model}, {disk(suggestion.size)}, {suggestion.license}. To download it, run this in a terminal:</p><Line text={suggestion.command} label="the download command" /></div>}
        <p className="mt-2 text-[13px] text-muted">This computer: {memory ? `${gb(memory)} memory` : "memory unknown"}, {graphics ? `${graphics.name} with ${gb(graphics.memory)}` : "no NVIDIA graphics card found"}. {suggestion.reason}</p>
      </div>
      <div>
        <label className="font-medium" htmlFor="hdr-clone">Copy of {repository.full_name} on this computer</label>
        {setup.clones.length > 0 && <select aria-label="Copies found on this computer" className={field} value={other ? "" : clone} onChange={(event) => onChange({ clone: event.target.value })}>{setup.clones.map((path) => <option key={path} value={path}>{path}</option>)}<option value="">Another folder</option></select>}
        {(setup.clones.length === 0 || !clone || other) && <input id="hdr-clone" className={field} value={clone} spellCheck={false} placeholder="Path of the folder, such as C:\projects\my-app" onChange={(event) => onChange({ clone: event.target.value })} />}
        {setup.clones.length === 0 && <div className="mt-2"><Button small icon={FolderDown} busy={busy} onClick={() => void copy()}>Get a copy for HDR</Button><p className="mt-1.5 text-[13px] text-muted">Downloads the public repository from GitHub into RepoGuardian&apos;s hdr-work folder. No code from it runs.</p></div>}
        {error && <div className="mt-2"><Failure error={error} /></div>}
        <div className="mt-4"><Segments label="How HDR works" value={speed} options={[{ value: "fast", label: "Fast" }, { value: "careful", label: "Careful" }]} onChange={(value) => onChange({ speed: value, model: undefined })} /><p className="mt-1.5 text-[13px] text-muted">{speed === "fast" ? "Fast has two tries for each finding. If both fail, it stops and offers Careful." : "Careful looks at more code and has three tries. One fix can take several minutes."}</p></div>
        <div className="mt-4"><Segments label="What HDR may do" value={plan ? "plan" : "fix"} options={[{ value: "fix", label: "Plan and fix" }, { value: "plan", label: "Plan only" }]} onChange={(value) => onChange({ plan: value === "plan" })} /></div>
      </div>
    </div>
  );
}

function Line({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return <div className="mt-1 flex items-center gap-2 rounded-lg bg-sunken p-2 pl-3"><code className="min-w-0 flex-1 break-all">{text}</code><Button small icon={copied ? Check : Copy} aria-label={copied ? "Copied" : `Copy ${label}`} onClick={() => void navigator.clipboard.writeText(text).then(() => setCopied(true), () => setCopied(false))}>{copied ? "Copied" : "Copy"}</Button></div>;
}
