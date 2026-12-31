"use client";

import { Cable, Check, Loader2, PlugZap, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { deckFonts } from "@/app/fonts";
import { Page } from "@/components/app/page";
import { Badge, Button, Card, cx, PageHeader, Segments } from "@/components/ui";
import { Deck } from "./deck";
import { Ignition, IGNITE_MS, LAND_MS, RETREAT_MS, trace, type Act, type Traced } from "./ignition";
import { FINDINGS, MODEL, OUTCOMES, PROBLEMS, REPOSITORY, SCENARIOS, SMALL_MODEL, type Outcome } from "./sample";
import { useRun } from "./use-run";
import "./deck.css";

type Mode = "normal" | "charge" | "retreat" | "ignite" | "deck" | "land" | "aside";
type Check = "waiting" | "asking" | "ok" | "failed" | "skipped";
type Problem = keyof typeof PROBLEMS;

const shell = () => document.getElementById("main")?.parentElement?.parentElement ?? null;
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

export function Prototype() {
  const [outcome, setOutcome] = useState<Outcome>("connects");
  const [mode, setMode] = useState<Mode>("normal");
  const [checks, setChecks] = useState<[Check, Check]>(["asking", "waiting"]);
  const [problem, setProblem] = useState<{ reason: string; next: string } | null>(null);
  const [left, setLeft] = useState(false);
  const [scene, setScene] = useState<{ traced: Traced; origin: { x: number; y: number } } | null>(null);
  const connect = useRef<HTMLButtonElement>(null), notice = useRef<HTMLDivElement>(null), stage = useRef<HTMLDivElement>(null), timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const run = useRun(mode === "deck" || mode === "aside"), { act: tell } = run;
  const covered = mode !== "normal" && mode !== "aside";

  const clear = () => { timers.current.forEach(clearTimeout); timers.current = []; };
  const later = (work: () => void, wait: number) => { timers.current.push(setTimeout(work, wait)); };
  useEffect(() => clear, []);
  useEffect(() => { const page = shell(); if (page) page.inert = covered; return () => { if (page) page.inert = false; }; }, [covered]);
  useEffect(() => { if (mode === "deck") (stage.current?.querySelector<HTMLElement>(".is-approve:not(:disabled)") ?? stage.current?.querySelector<HTMLElement>(".key:not(:disabled), .leave button"))?.focus({ preventScroll: true }); if (mode === "normal" && (problem || left)) notice.current?.focus(); }, [mode, problem, left]);

  useEffect(() => { if (mode === "ignite") tell({ type: "resume" }); }, [mode, tell]);

  const look = useCallback(() => {
    const page = shell(), box = connect.current?.getBoundingClientRect();
    const origin = box ? { x: box.left + box.width / 2, y: box.top + box.height / 2 } : { x: innerWidth / 2, y: innerHeight / 2 };
    setScene(page && !calm() ? { traced: trace(page, origin), origin } : null);
  }, []);

  const back = (why: Problem) => { clear(); setMode("retreat"); later(() => { setProblem(PROBLEMS[why]); setMode("normal"); }, calm() ? 150 : RETREAT_MS); };
  const start = () => {
    clear(); setProblem(null); setLeft(false); look(); setChecks(["asking", "waiting"]); setMode("charge");
    if (outcome === "no-ollama") { later(() => setChecks(["failed", "skipped"]), 1500); later(() => back("no-ollama"), 4200); return; }
    later(() => setChecks(["ok", "asking"]), 1200);
    if (outcome === "connects") { later(() => setChecks(["ok", "ok"]), 2300); later(() => { setMode("ignite"); later(() => setMode("deck"), calm() ? 150 : IGNITE_MS); }, 2700); }
    if (outcome === "no-model") { later(() => setChecks(["ok", "failed"]), 2300); later(() => back("no-model"), 5000); }
    if (outcome === "slow") { later(() => setChecks(["ok", "failed"]), 6000); later(() => back("slow"), 8700); }
  };
  const failed = checks.includes("failed"), model = run.plan ? SMALL_MODEL : MODEL;
  const close = () => back(!failed ? "cancelled" : outcome === "connects" ? "cancelled" : outcome);
  const leave = (why: { reason: string; next: string } | null) => { clear(); look(); setMode("land"); later(() => { setProblem(why); setLeft(!why); setMode("normal"); }, calm() ? 150 : LAND_MS); };
  /** The connection breaks while the deck is open: the beam goes out from HDR's end, then the normal screen returns. */
  const lose = () => {
    const at = run.canStop && run.item && !run.committed.includes(run.item.id) ? run.item.id : null;
    clear(); run.act({ type: "lost" });
    later(() => leave(at ? { reason: `HDR stopped answering while it was working on ${at}.`, next: `The clone is back as it was, and the unfinished change is saved as ${at.toLowerCase()}.patch.${run.committed.length ? ` ${run.committed.length} finished ${run.committed.length === 1 ? "commit is" : "commits are"} kept.` : ""} Connect again to start this fix again.` } : PROBLEMS.lost), 1900);
  };
  const skip = () => { clear(); setMode("deck"); };

  const escape = useRef<() => void>(undefined);
  useEffect(() => { escape.current = mode === "charge" ? close : mode === "ignite" ? skip : undefined; });
  useEffect(() => { const press = (event: KeyboardEvent) => { if (event.key === "Escape") escape.current?.(); }; addEventListener("keydown", press); return () => removeEventListener("keydown", press); }, []);
  const target = useCallback(() => stage.current?.querySelector("[data-beam]")?.getBoundingClientRect(), []);

  const showDeck = mode === "ignite" || mode === "deck" || mode === "land";
  const act: Act | null = mode === "charge" || mode === "ignite" || mode === "retreat" || mode === "land" ? mode : null;

  return (
    <Page>
      <div className="mb-6 rounded-xl border border-dashed border-high bg-high-soft px-4 py-3 text-high">
        <p className="font-semibold">SAMPLE DATA. Prototype for Gate 2.</p>
        <p className="text-[13px]">No repository, AI model or test runs behind this page. Choose what should happen, then press Connect HDR.</p>
        <div className="mt-3 flex flex-wrap gap-x-6 gap-y-2">
          <Segments label="After connecting" value={run.scenario} options={SCENARIOS} onChange={(scenario) => run.act({ type: "scenario", scenario })} />
          <Segments label="What the connection does" value={outcome} options={OUTCOMES} onChange={setOutcome} />
        </div>
      </div>
      <PageHeader title="Fixes" description={`HDR fixes the findings you choose, in the copy of ${REPOSITORY} on this computer. It never pushes to GitHub.`} actions={mode === "aside" ? <Button tone="primary" icon={PlugZap} onClick={() => setMode("deck")}>Open the Command Deck</Button> : <button ref={connect} type="button" onClick={start} className="inline-flex h-10 shrink-0 items-center justify-center gap-2 rounded-lg bg-accent px-4 font-medium text-accent-on transition hover:opacity-90"><Cable aria-hidden className="h-4 w-4" />Connect HDR</button>} />
      <div ref={notice} tabIndex={-1} className="focus-visible:outline-none">
        {problem && (
          <div role="alert" className="mb-5 flex flex-wrap items-center gap-3 rounded-xl border border-critical/30 bg-critical-soft px-4 py-3">
            <div className="min-w-0 flex-1 basis-72"><p className="font-medium text-critical">{problem.reason}</p><p className="mt-0.5">{problem.next}</p></div>
            <Button small onClick={start}>Connect again</Button>
          </div>
        )}
        {left && <p role="status" className="mb-5 rounded-xl bg-info-soft px-4 py-3 text-info">HDR is disconnected. {run.committed.length ? `${run.committed.length} local ${run.committed.length === 1 ? "commit is" : "commits are"} kept.` : "Your files were not changed."} Your choices are saved, so you can continue later.</p>}
        {mode === "aside" && <p role="status" className="mb-5 rounded-xl bg-good-soft px-4 py-3 text-good">HDR is still connected. Now: {run.status.toLowerCase()}.</p>}
      </div>
      <Card title={`${FINDINGS.length} findings from the last report`} action={<Badge tone="high">Sample data</Badge>}>
        <ul className="mt-3 divide-y border-t">
          {FINDINGS.map((item) => (
            <li key={item.id} className="px-4 py-3 sm:px-5">
              <div className="flex flex-wrap items-center gap-2"><Badge code={item.priority.toUpperCase()}>{item.priority}</Badge><Badge tone="neutral">{item.decision}</Badge><span className="text-[13px] text-muted">{item.id}</span>{run.committed.includes(item.id) && <Badge tone="good">Committed locally</Badge>}</div>
              <p className="mt-1 font-medium">{item.title}</p><p className="text-[13px] text-muted">{item.reason}</p>
            </li>
          ))}
        </ul>
      </Card>
      {covered && createPortal(
        <div ref={stage} className={cx("hdr-stage", deckFonts, `is-${mode}`)}>
          <div className="stage-dim" />
          {showDeck && <Deck run={run} motion={mode === "ignite" ? "assemble" : mode === "land" ? "leave" : "steady"} onNormal={() => setMode("aside")} onDisconnect={() => leave(null)} />}
          {act && scene && <Ignition key={mode === "land" ? "land" : "out"} act={act} traced={scene.traced} origin={scene.origin} target={target} />}
          {(mode === "charge" || mode === "retreat") && (
            <div className="plate" role="status">
              <p className="plate-title">{mode === "retreat" || failed ? "HDR did not connect" : checks[1] === "ok" ? "HDR is connected" : "Connecting to HDR"}</p>
              <ul><Row state={checks[0]} asking="Looking for Ollama on this computer" ok="Ollama is running" failed="Ollama is not running" /><Row state={checks[1]} asking={`Waiting for an answer from ${model}`} ok={`${model} answered`} failed={outcome === "slow" ? `${model} did not answer in time` : `${model} is not installed`} /></ul>
              <button type="button" autoFocus disabled={mode === "retreat"} onClick={close}>{failed ? "Close" : "Cancel"}</button>
            </div>
          )}
          {mode === "ignite" && <button type="button" className="skip" onClick={skip}>Skip</button>}
          <p className="sample-mark">SAMPLE DATA<span>Nothing here is a real run</span>{mode === "deck" && <button type="button" disabled={run.lost} onClick={lose}>Show a lost connection</button>}</p>
        </div>, document.body)}
    </Page>
  );
}

function Row({ state, asking, ok, failed }: { state: Check; asking: string; ok: string; failed: string }) {
  return <li className={`is-${state}`}>{state === "ok" ? <Check aria-hidden /> : state === "failed" ? <X aria-hidden /> : state === "asking" ? <Loader2 aria-hidden className="turn" /> : <i aria-hidden />}{state === "ok" ? ok : state === "failed" ? failed : state === "skipped" ? "Not checked" : asking}</li>;
}
