"use client";

import { useCallback, useEffect, useMemo, useReducer } from "react";
import { FINDINGS, STAGES, TESTS_BEFORE, type Sample, type Stage } from "./sample";

/** A simulated HDR run. It exists so that every state of the deck can be seen and clicked. */
export type Phase = "choose" | "working" | "commit" | "stopped" | "report";
export type Entry = { id: number; actor: "RHD" | "HDR" | "YOU"; text: string; tone?: "proven" | "failed" };
type State = { phase: Phase; chosen: string[]; at: number; stage: Stage; view: Stage | null; committed: string[]; stopped: string[]; log: Entry[]; surge: number; next: number };
type Action = { type: "toggle"; id: string } | { type: "approve" } | { type: "advance" } | { type: "stop" } | { type: "undo" } | { type: "view"; stage: Stage } | { type: "again" };

export const fixable = FINDINGS.filter((item) => item.fix);
const say = (state: State, ...entries: Omit<Entry, "id">[]): Pick<State, "log" | "next"> => ({ log: [...state.log, ...entries.map((entry, index) => ({ ...entry, id: state.next + index }))], next: state.next + entries.length });

const START: State = {
  phase: "choose", chosen: ["ISSUE-21", "ISSUE-18"], at: 0, stage: 0, view: null, committed: [], stopped: [], surge: 0, next: 3,
  log: [{ id: 0, actor: "RHD", text: "Sent 7 findings from the report." }, { id: 1, actor: "HDR", text: "The clone matches the report. No uncommitted changes." }, { id: 2, actor: "HDR", text: "3 can be fixed here. Waiting for your choice." }]
};

function open(state: State, at: number): State {
  const id = state.chosen[at];
  return id ? { ...state, phase: "working", at, stage: 0, view: null, ...say(state, { actor: "HDR", text: `Opened ${id} on a local branch.` }) } : { ...state, phase: "report", view: null, ...say(state, { actor: "HDR", text: "Wrote the fix report. Nothing was pushed." }) };
}

function reduce(state: State, action: Action): State {
  const item = fixable.find((entry) => entry.id === state.chosen[state.at]);
  const fix = item?.fix;
  switch (action.type) {
    case "toggle":
      return state.phase !== "choose" ? state : { ...state, chosen: fixable.map((entry) => entry.id).filter((id) => (id === action.id ? !state.chosen.includes(id) : state.chosen.includes(id))) };
    case "approve":
      if (state.phase === "choose" && state.chosen.length) return open({ ...state, ...say(state, { actor: "YOU", text: `Approved ${state.chosen.join(", ")}.` }) }, 0);
      if (state.phase === "commit" && item && fix) return { ...state, phase: "working", stage: 4, view: null, committed: [...state.committed, item.id], ...say(state, { actor: "YOU", text: "Approved the commit." }, { actor: "HDR", text: `Committed ${fix.commit} on ${fix.branch}.` }) };
      return state;
    case "advance":
      if (state.phase !== "working" || !item || !fix) return state;
      state = { ...state, view: null };
      if (state.stage === 4) return open(state, state.at + 1);
      if (state.stage === 0) return fix.docs ? { ...state, stage: 2, ...say(state, { actor: "HDR", text: `Changed ${fix.file}.` }) } : { ...state, stage: 1, ...say(state, { actor: "HDR", text: `New test fails, as expected: ${fix.testFile}.`, tone: "failed" }) };
      if (state.stage === 1) return { ...state, stage: 2, ...say(state, { actor: "HDR", text: `Changed ${fix.file}, line ${fix.line}.` }) };
      if (fix.docs) return { ...state, phase: "commit", ...say(state, { actor: "HDR", text: "Only a document changed. Read the change, then decide." }) };
      return { ...state, stage: 3, phase: "commit", surge: state.surge + 1, ...say(state, { actor: "HDR", text: `All ${TESTS_BEFORE + state.committed.filter((id) => id !== "DOCS-2").length + 1} tests pass. The fix is proven.`, tone: "proven" }) };
    case "stop":
      if (!item || (state.phase !== "working" && state.phase !== "commit")) return state;
      return { ...state, phase: "stopped", view: null, stopped: [...state.stopped, item.id], ...say(state, { actor: "YOU", text: "Pressed Stop." }, { actor: "HDR", text: `Put the clone back. The unfinished change is saved as ${item.id.toLowerCase()}.patch.` }) };
    case "undo": {
      const last = state.committed.at(-1);
      if (!last || state.phase === "working" || state.phase === "commit") return state;
      return { ...state, committed: state.committed.slice(0, -1), ...say(state, { actor: "YOU", text: `Undid the commit for ${last}.` }, { actor: "HDR", text: "The branch is back where it was. The change is saved as a patch." }) };
    }
    case "view":
      return { ...state, view: action.stage === state.stage ? null : action.stage };
    case "again":
      return { ...START, log: state.log, next: state.next, surge: state.surge };
  }
}

const WAIT: Record<Stage, number> = { 0: 2600, 1: 3200, 2: 2800, 3: 0, 4: 2200 };

export type Run = ReturnType<typeof useRun>;
export function useRun(live: boolean) {
  const [state, dispatch] = useReducer(reduce, START);
  useEffect(() => {
    if (!live || state.phase !== "working") return;
    const timer = setTimeout(() => dispatch({ type: "advance" }), WAIT[state.stage]);
    return () => clearTimeout(timer);
  }, [live, state.phase, state.stage, state.at]);

  const act = useCallback((action: Action) => dispatch(action), []);
  return useMemo(() => {
    const item: Sample | undefined = state.phase === "choose" || state.phase === "report" ? undefined : fixable.find((entry) => entry.id === state.chosen[state.at]);
    const tests = TESTS_BEFORE + state.committed.filter((id) => id !== "DOCS-2").length + (state.phase === "commit" && !item?.fix?.docs ? 1 : 0);
    const shown = state.view ?? state.stage;
    const beam: "idle" | "working" | "failed" | "proven" | "stopped" = state.phase === "stopped" ? "stopped" : state.phase === "choose" || state.phase === "report" ? "idle" : state.stage === 1 ? "failed" : state.stage >= 3 && !item?.fix?.docs ? "proven" : "working";
    const approve = state.phase === "choose" ? `Approve ${state.chosen.length} ${state.chosen.length === 1 ? "fix" : "fixes"}` : state.phase === "commit" ? "Approve commit" : null;
    const status =
      state.phase === "choose" ? "Waiting for your choice" : state.phase === "commit" ? "Waiting for your approval" : state.phase === "stopped" ? "Stopped by you" : state.phase === "report" ? "Finished" : ["Reading the code", "Proving the bug", "Writing the smallest fix", "Running all tests", "Committing locally"][state.stage];
    return { ...state, item, tests, shown, beam, approve, status, stageName: STAGES[shown], canUndo: state.committed.length > 0 && (state.phase === "stopped" || state.phase === "report"), canStop: state.phase === "working" || state.phase === "commit", act };
  }, [state, act]);
}
