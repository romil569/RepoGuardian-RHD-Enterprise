"use client";

import { useCallback, useEffect, useMemo, useReducer } from "react";
import { FINDINGS, STAGES, TESTS_BEFORE, type Sample, type Scenario, type Stage } from "./sample";

/** A simulated HDR run. It exists so that every state of the deck can be seen and clicked. */
export type Phase = "choose" | "working" | "commit" | "stopped" | "gaveup" | "undone" | "plans" | "report";
export type Entry = { id: number; actor: "RHD" | "HDR" | "YOU"; text: string; tone?: "proven" | "failed"; /** The pulse of an undo runs back up the beam. */ up?: boolean };
type Said = Omit<Entry, "id">;
type State = {
  scenario: Scenario; phase: Phase; chosen: string[]; at: number; stage: Stage; /** How many events of this stage have arrived. */ step: number; attempt: number; view: Stage | null;
  committed: string[]; stopped: string[]; failed: string[]; undone: string[]; log: Entry[]; surge: number; next: number; lost: boolean;
};
type Action = { type: "toggle"; id: string } | { type: "approve" } | { type: "tick" } | { type: "stop" } | { type: "undo" } | { type: "redo" } | { type: "view"; stage: Stage } | { type: "again" } | { type: "scenario"; scenario: Scenario } | { type: "lost" } | { type: "resume" };

export const fixable = FINDINGS.filter((item) => item.fix);
const find = (id?: string) => fixable.find((entry) => entry.id === id);
const code = (ids: string[]) => ids.filter((id) => !find(id)?.fix?.docs).length;
const say = (state: State, ...entries: Said[]): State => ({ ...state, log: [...state.log, ...entries.map((entry, index) => ({ ...entry, id: state.next + index }))], next: state.next + entries.length });
const hdr = (text: string, tone?: Entry["tone"]): Said => ({ actor: "HDR", text, tone });
const you = (text: string): Said => ({ actor: "YOU", text });

const START: State = {
  scenario: "works", phase: "choose", chosen: ["ISSUE-21", "ISSUE-18"], at: 0, stage: 0, step: 0, attempt: 1, view: null, committed: [], stopped: [], failed: [], undone: [], surge: 0, next: 3, lost: false,
  log: [{ id: 0, actor: "RHD", text: "Sent 7 findings from the report." }, { id: 1, actor: "HDR", text: "The clone matches the report. No uncommitted changes." }, { id: 2, actor: "HDR", text: "3 can be fixed here. Waiting for your choice." }]
};

/** The try that is running, in the scenario where the fix does not work. */
export const tryOf = (scenario: Scenario, item: Sample | undefined, attempt: number) => (scenario === "fails" ? item?.tries?.[attempt - 1] : undefined);

/** The events of one stage, in the order HDR reports them. Each one sends a pulse down the beam. */
function events(state: State, item: Sample): Said[] {
  const fix = item.fix!, trying = tryOf(state.scenario, item, state.attempt), total = TESTS_BEFORE + code(state.committed) + 1;
  switch (state.stage) {
    case 0: return state.attempt > 1 ? [] : [hdr(`Read ${fix.file}.`), hdr("Found the cause."), hdr("Wrote the plan.")];
    case 1: return [hdr(`Wrote a new test in ${fix.testFile}.`), hdr("The new test fails, as expected.", "failed")];
    case 2: return [hdr(trying ? `Try ${state.attempt} of 3. ${trying.change}` : `Changed ${fix.file}, line ${fix.line}.`)];
    case 3: return [hdr(`Started all ${total} tests.`), trying ? hdr(trying.result, "failed") : hdr("The bug's test now passes, and so do all the others.", "proven")];
    case 4: return [hdr(`Committed ${fix.commit} on ${fix.branch}.`)];
  }
}

function open(state: State, at: number): State {
  const id = state.chosen[at];
  if (id) return say({ ...state, phase: "working", at, stage: 0, step: 0, attempt: 1, view: null }, hdr(state.scenario === "plan" ? `Opened ${id} to read.` : `Opened ${id} on a local branch.`));
  if (state.scenario === "plan") return say({ ...state, phase: "plans", view: null }, hdr(`${state.chosen.length === 1 ? "The plan is" : "The plans are"} ready. No file was changed.`));
  return say({ ...state, phase: "report", view: null }, hdr("Wrote the fix report. Nothing was pushed."));
}
const enter = (state: State, stage: Stage): State => ({ ...state, stage, step: 0, view: null });

function tick(state: State, item: Sample): State {
  const list = events(state, item), docs = !!item.fix!.docs;
  if (state.step < list.length) {
    const entry = list[state.step], next = say({ ...state, step: state.step + 1 }, entry);
    if (state.stage === 4 && !state.committed.includes(item.id)) next.committed = [...state.committed, item.id];
    if (entry.tone === "proven") { next.surge = state.surge + 1; next.phase = "commit"; next.view = null; }
    return next;
  }
  if (state.stage === 0) return state.scenario === "plan" ? open(state, state.at + 1) : enter(state, docs ? 2 : 1);
  if (state.stage === 1) return enter(state, 2);
  if (state.stage === 2) return docs ? say({ ...state, phase: "commit" }, hdr("Only a document changed. Read the change, then decide.")) : enter(state, 3);
  if (state.stage === 3) return state.attempt < 3 ? enter({ ...state, attempt: state.attempt + 1 }, 2) : say({ ...state, phase: "gaveup", view: null, failed: [...state.failed, item.id] }, hdr(`Stopped after 3 tries. The clone is back as it was. The last try is saved as ${item.id.toLowerCase()}.patch.`, "failed"));
  return open(state, state.at + 1);
}

function reduce(state: State, action: Action): State {
  const item = find(state.chosen[state.at]), busy = state.phase === "working" || state.phase === "commit";
  switch (action.type) {
    case "scenario": return { ...START, scenario: action.scenario, surge: state.surge };
    case "toggle": return state.phase !== "choose" ? state : { ...state, chosen: fixable.map((entry) => entry.id).filter((id) => (id === action.id ? !state.chosen.includes(id) : state.chosen.includes(id))) };
    case "approve":
      if (state.phase === "choose" && state.chosen.length) return open(say(state, you(state.scenario === "plan" ? `Asked for plans: ${state.chosen.join(", ")}.` : `Approved ${state.chosen.join(", ")}.`)), 0);
      if (state.phase === "commit") return say({ ...enter(state, 4), phase: "working" }, you("Approved the commit."));
      if (state.phase === "gaveup" || state.phase === "stopped") return open(state, state.at + 1);
      if (state.phase === "undone") return { ...state, phase: "report" };
      return state;
    case "tick": return state.phase === "working" && item && !state.lost ? tick(state, item) : state;
    case "stop": return !item || !busy ? state : say({ ...state, phase: "stopped", view: null, stopped: [...state.stopped, item.id] }, you("Pressed Stop."), hdr(`The clone is back as it was. The unfinished change is saved as ${item.id.toLowerCase()}.patch.`));
    case "undo": {
      const last = state.committed.at(-1);
      if (!last || busy) return state;
      return say({ ...state, phase: "undone", committed: state.committed.slice(0, -1), undone: [...state.undone, last] }, { ...you(`Undid the commit for ${last}.`), up: true }, { ...hdr(`Took back ${find(last)!.fix!.commit}. The change is saved as ${last.toLowerCase()}.patch.`), up: true });
    }
    case "redo": {
      const last = state.undone.at(-1);
      return !last || state.phase !== "undone" ? state : say({ ...state, phase: "report", undone: state.undone.slice(0, -1), committed: [...state.committed, last] }, you(`Put the fix for ${last} back.`), hdr(`Applied the same change and committed it on ${find(last)!.fix!.branch}.`));
    }
    case "view": return { ...state, view: action.stage === state.stage ? null : action.stage };
    case "again": return { ...START, scenario: state.scenario, log: state.log, next: state.next, surge: state.surge };
    case "lost": return say({ ...state, lost: true }, hdr("Stopped answering.", "failed"));
    case "resume":
      if (!state.lost) return state;
      return busy && item && !state.committed.includes(item.id) ? say({ ...enter(state, 0), attempt: 1, phase: "working", lost: false }, hdr(`Connected again. Started ${item.id} again from a clean copy.`)) : say({ ...state, lost: false }, hdr("Connected again."));
  }
}

const LAST: Record<Stage, number> = { 0: 1500, 1: 2200, 2: 1900, 3: 1900, 4: 1800 };

export type Run = ReturnType<typeof useRun>;
export function useRun(live: boolean) {
  const [state, dispatch] = useReducer(reduce, START);
  useEffect(() => {
    if (!live || state.lost || state.phase !== "working") return;
    const item = find(state.chosen[state.at]), more = item && state.step < events(state, item).length;
    const timer = setTimeout(() => dispatch({ type: "tick" }), more ? 950 : LAST[state.stage]);
    return () => clearTimeout(timer);
  }, [live, state]);

  const act = useCallback((action: Action) => dispatch(action), []);
  return useMemo(() => {
    const { phase, stage, scenario } = state, plan = scenario === "plan";
    const current = phase === "working" || phase === "commit" || phase === "stopped" || phase === "gaveup";
    const item = current ? find(state.chosen[state.at]) : undefined, docs = !!item?.fix?.docs, trying = tryOf(scenario, item, state.attempt);
    const proven = !!item && !docs && (phase === "commit" || (phase === "working" && stage === 4));
    /** The stage whose test fails right now: the new test, or all tests after a fix that did not work. */
    const failing: Stage | null = phase === "gaveup" ? 3 : phase === "working" && state.step >= 2 && (stage === 1 || (stage === 3 && !!trying)) ? stage : null;
    const tests = TESTS_BEFORE + code(state.committed) + (proven && !state.committed.includes(item.id) ? 1 : 0);
    const shown: Stage = state.view ?? stage;
    const beam: Beamed = state.lost ? "lost" : failing !== null ? "failed" : proven ? "proven" : phase === "working" ? "working" : phase === "stopped" ? "stopped" : "idle";
    const follows = state.at + 1 < state.chosen.length ? `Go on with ${state.chosen[state.at + 1]}` : "Show the report";
    const count = state.chosen.length, things = plan ? (count === 1 ? "plan" : "plans") : count === 1 ? "fix" : "fixes";
    const approve = state.lost ? null : phase === "choose" ? (plan ? `Write ${count} ${things}` : `Approve ${count} ${things}`) : phase === "commit" ? "Approve commit" : phase === "gaveup" || phase === "stopped" ? follows : phase === "undone" ? "Show the report" : null;
    const status = state.lost ? "Connection lost" : { choose: "Waiting for your choice", commit: "Waiting for your approval", stopped: "Stopped by you", gaveup: "Stopped after 3 tries", undone: "Undone", plans: "Plans are ready", report: "Finished", working: [plan ? "Reading and planning" : "Reading the code", "Proving the bug", trying ? `Try ${state.attempt} of 3` : "Writing the smallest fix", "Running all tests", "Committing locally"][stage] }[phase];
    /** Code needs width. Everything else leaves the room to the beam. */
    const hasCode = !!item && !docs && ((phase !== "stopped" && phase !== "gaveup" && shown >= 1 && shown <= 3) || phase === "gaveup") || (docs && phase !== "stopped" && shown === 2);
    return { ...state, plan, item, trying, proven, failing, tests, shown, beam, approve, status, hasCode, stageName: STAGES[shown], canUndo: state.committed.length > 0 && !state.lost && (phase === "stopped" || phase === "gaveup" || phase === "report" || phase === "undone"), canStop: (phase === "working" || phase === "commit") && !state.lost && !(stage === 4), act };
  }, [state, act]);
}
export type Beamed = "idle" | "working" | "failed" | "proven" | "stopped" | "lost";
