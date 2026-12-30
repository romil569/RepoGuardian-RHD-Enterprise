"use client";

import { Check, CircleSlash, FlaskConical, GitCommitHorizontal, OctagonX, Square, Undo2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { cx } from "@/components/ui";
import { FINDINGS, MODEL, REPOSITORY, STAGES, TESTS_BEFORE, type Line, type Sample, type Stage } from "./sample";
import { fixable, type Run } from "./use-run";

export type DeckProps = { run: Run; motion: "assemble" | "steady" | "leave"; onNormal: () => void; onDisconnect: () => void };

/** Where a stage stands. Lime is kept for one meaning: a test proved it. */
export function stageState(run: Run, stage: Stage): "waiting" | "active" | "done" | "failed" | "proven" | "skipped" {
  if (run.phase === "report" && run.committed.length) return stage === 3 && run.committed.some((id) => id !== "DOCS-2") ? "proven" : "done";
  if (!run.item) return "waiting";
  if (run.item.fix?.docs && (stage === 1 || stage === 3)) return "skipped";
  if (stage === 3 && run.stage >= 3) return "proven";
  if (run.phase === "stopped") return stage < run.stage ? "done" : "waiting";
  if (stage === run.stage) return stage === 1 ? "failed" : stage === 2 && run.phase === "commit" ? "done" : "active";
  return stage < run.stage ? "done" : "waiting";
}
export const STATE_WORD = { waiting: "Waiting", active: "Now", done: "Done", failed: "As expected", proven: "Proven", skipped: "Not needed" };

export function Rhd() {
  return <svg viewBox="0 0 64 64" aria-hidden><path d="M32 3 57 17.5v29L32 61 7 46.5v-29Z" /><path d="M14 33h9l4-13 8 25 5-12h10" className="mark" /></svg>;
}
export function Hdr() {
  return <svg viewBox="0 0 64 64" aria-hidden><path d="M20 4h24l16 16v24L44 60H20L4 44V20Z" /><path d="M25 21 14 32l11 11M39 21l11 11-11 11M34 18l-4 28" className="mark" /></svg>;
}

export function Findings({ run }: { run: Run }) {
  const rest = FINDINGS.filter((item) => !item.fix);
  const label = (id: string) => (run.committed.includes(id) ? (id.startsWith("DOCS") ? "Committed" : "Proven, committed") : run.stopped.includes(id) ? "Stopped" : run.item?.id === id ? "Now" : run.phase === "choose" ? "" : run.chosen.includes(id) ? "Next" : "Not chosen");
  return (
    <>
      <h3 className="deck-label">HDR can fix <b>{fixable.length}</b></h3>
      <ul className="finds">
        {fixable.map((item) => {
          const chosen = run.chosen.includes(item.id), said = label(item.id);
          return (
            <li key={item.id} className={cx("find", chosen && "is-chosen", run.item?.id === item.id && "is-now", run.committed.includes(item.id) && !item.fix?.docs && "is-proven")}>
              <label>
                <input type="checkbox" checked={chosen} disabled={run.phase !== "choose"} onChange={() => run.act({ type: "toggle", id: item.id })} />
                <span className="box" aria-hidden><Check /></span>
                <span className="find-text"><span className="find-meta"><span>{item.id}</span><span>{item.priority}</span>{said && <em>{said}</em>}</span><span className="find-title">{item.title}</span></span>
              </label>
            </li>
          );
        })}
      </ul>
      <h3 className="deck-label">Not for HDR now <b>{rest.length}</b></h3>
      <ul className="finds is-rest">{rest.map((item) => <li key={item.id} className="find"><div><span className="find-text"><span className="find-meta"><span>{item.id}</span><em>{item.decision}</em></span><span className="find-title">{item.title}</span><span className="find-why">{item.reason}</span></span></div></li>)}</ul>
    </>
  );
}

function Diff({ lines, file, line }: { lines: Line[]; file: string; line: number }) {
  let at = line;
  return (
    <figure className="code">
      <figcaption>{file}</figcaption>
      <div className="code-body" tabIndex={0} role="group" aria-label={`Change in ${file}`}>
        {lines.map((row, index) => {
          const number = row.kind === "cut" ? at : at++;
          return <div key={index} className={`row is-${row.kind}`}><i>{number}</i><b aria-label={row.kind === "add" ? "added" : row.kind === "cut" ? "removed" : undefined}>{row.kind === "add" ? "+" : row.kind === "cut" ? "−" : " "}</b><code>{row.text}</code></div>;
        })}
      </div>
    </figure>
  );
}

function Code({ title, lines, tone }: { title: React.ReactNode; lines: string[]; tone?: "failed" }) {
  return <figure className={cx("code", tone && `is-${tone}`)}><figcaption>{title}</figcaption><div className="code-body" tabIndex={0} role="group" aria-label="Output">{lines.map((text, index) => <div key={index} className="row"><i>{tone ? "" : index + 1}</i><b> </b><code>{text}</code></div>)}</div></figure>;
}

function Counter({ to }: { to: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let frame = 0;
    const start = performance.now(), tick = (now: number) => { const t = Math.min(1, (now - start) / 900); if (ref.current) ref.current.textContent = String(Math.round(to * (1 - (1 - t) ** 3))); if (t < 1) frame = requestAnimationFrame(tick); };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [to]);
  return <span ref={ref}>{to}</span>;
}

function Facts({ rows }: { rows: [string, React.ReactNode][] }) {
  return <dl className="facts">{rows.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>;
}

function StageBody({ run, item }: { run: Run; item: Sample }) {
  const fix = item.fix!;
  if (run.shown === 0) return <Facts rows={[["Cause", fix.cause], ["Smallest change", fix.change], ["Where", <code key="w">{fix.file}:{fix.line}</code>], ["What could go wrong", fix.risk]]} />;
  if (run.shown === 1) return fix.test && fix.failure ? <div className="pair"><Code title={<>New test in {fix.testFile}</>} lines={fix.test} /><Code tone="failed" title={<><OctagonX aria-hidden />Fails before the fix</>} lines={fix.failure} /></div> : <p className="quiet">Only a document changes, so no test is needed.</p>;
  if (run.shown === 2) return <Diff lines={fix.diff} file={fix.file} line={fix.line} />;
  if (run.shown === 3) return fix.docs ? <p className="quiet">Only a document changes, so no test is needed.</p> : run.stage < 3 ? <p className="quiet">The tests run after the fix.</p> : (
    <div className="proof">
      <div className="proof-count"><p><Counter to={run.tests} /><small>of {run.tests} tests pass</small></p><p className="proof-turn"><s>1 failed</s><strong><FlaskConical aria-hidden />Proven by a new test</strong></p></div>
      <Diff lines={fix.diff} file={fix.file} line={fix.line} />
    </div>
  );
  return run.stage === 4 ? <Facts rows={[["Commit", <code key="c">{fix.commit}</code>], ["Branch", <code key="b">{fix.branch}</code>], ["Message", fix.message], ["GitHub", "Nothing was pushed. This commit is only on this computer."]]} /> : <p className="quiet">HDR commits only after you approve.</p>;
}

export function Work({ run }: { run: Run }) {
  const { item } = run;
  if (run.phase === "choose") {
    const chosen = fixable.filter((entry) => run.chosen.includes(entry.id));
    return (
      <div className="work" key="choose">
        <h2 className="work-title">Choose what HDR may fix</h2>
        <p className="work-lead">Nothing in your files changes until you approve.</p>
        {chosen.length === 0 ? <p className="quiet">Select at least one finding on the left.</p> : <ol className="plans">{chosen.map((entry) => <li key={entry.id}><p><strong>{entry.id}</strong><code>{entry.fix!.file}:{entry.fix!.line}</code></p><p>{entry.fix!.cause}</p><p className="plan-change">{entry.fix!.change}</p></li>)}</ol>}
      </div>
    );
  }
  if (run.phase === "report") {
    return (
      <div className="work" key="report">
        <h2 className="work-title">{run.committed.length === 0 ? "No fix is committed" : run.committed.length === 1 ? "1 fix is ready" : `${run.committed.length} fixes are ready`}</h2>
        <p className="work-lead">Each one is a local commit on its own branch. Nothing was pushed.</p>
        <ul className="results">{fixable.filter((entry) => run.committed.includes(entry.id)).map((entry) => (
          <li key={entry.id}><p className={cx("result-proof", !entry.fix?.docs && "is-proven")}>{entry.fix?.docs ? <><Check aria-hidden />Document changed</> : <><FlaskConical aria-hidden />Proven by a new test</>}</p><p className="result-title">{entry.fix!.message}</p><p className="result-where"><code>{entry.fix!.branch}</code><code>{entry.fix!.commit}</code></p><p>Remaining risk: {entry.fix!.risk}</p></li>
        ))}</ul>
        <p className="report-actions"><button type="button" className="line-button" onClick={() => run.act({ type: "again" })}>Choose more findings</button></p>
      </div>
    );
  }
  if (!item) return null;
  return (
    <div className="work" key={item.id}>
      <p className="work-id">{item.id}<span>{item.title}</span></p>
      <h2 className={cx("work-title", run.shown === 1 && !item.fix?.docs && "is-failed", run.shown === 3 && run.stage >= 3 && "is-proven")}>{run.phase === "stopped" ? "Stopped" : run.stageName}</h2>
      {run.phase === "stopped" ? <><p className="work-lead">HDR put your files back as they were. The unfinished change is saved as a patch.</p><p className="report-actions"><button type="button" className="line-button" onClick={() => run.act({ type: "again" })}>Back to the findings</button></p></> : <div className="work-body" key={run.shown}><StageBody run={run} item={item} /></div>}
    </div>
  );
}

export function Activity({ run }: { run: Run }) {
  const end = useRef<HTMLLIElement>(null);
  useEffect(() => { const list = end.current?.closest(".log"); if (list) list.scrollTop = list.scrollHeight; }, [run.log.length]);
  return (
    <ol className="log" aria-label="What HDR did" tabIndex={0}>
      {run.log.map((entry, index) => <li key={entry.id} ref={index === run.log.length - 1 ? end : undefined} className={cx(`by-${entry.actor.toLowerCase()}`, entry.tone && `is-${entry.tone}`, index === run.log.length - 1 && "is-last")}><b>{entry.actor === "YOU" ? "You" : entry.actor}</b><span>{entry.tone === "failed" && <OctagonX aria-label="Failed test" />}{entry.tone === "proven" && <Check aria-label="Passed" />}{entry.text}</span></li>)}
    </ol>
  );
}

export function Dock({ run }: { run: Run }) {
  return (
    <div className="dock" role="group" aria-label="HDR controls">
      <button type="button" className="key is-stop" disabled={!run.canStop} onClick={() => run.act({ type: "stop" })}><Square aria-hidden />Stop</button>
      <button type="button" className={cx("key is-approve", run.phase === "commit" && !run.item?.fix?.docs && "is-proven")} disabled={!run.approve || (run.phase === "choose" && run.chosen.length === 0)} onClick={() => run.act({ type: "approve" })}>
        {run.phase === "commit" ? <GitCommitHorizontal aria-hidden /> : run.approve ? <Check aria-hidden /> : <CircleSlash aria-hidden />}<span>{run.approve ?? "Nothing to approve"}</span>
      </button>
      <button type="button" className="key is-undo" disabled={!run.canUndo} onClick={() => run.act({ type: "undo" })}><Undo2 aria-hidden />Undo</button>
    </div>
  );
}

export const Status = ({ run }: { run: Run }) => <p className={`status is-${run.beam}`} role="status"><i aria-hidden />{run.status}</p>;
export const Leave = ({ onNormal, onDisconnect }: Pick<DeckProps, "onNormal" | "onDisconnect">) => <div className="leave"><button type="button" onClick={onNormal}>Normal view</button><button type="button" onClick={onDisconnect}><X aria-hidden />Disconnect</button></div>;
export { MODEL, REPOSITORY, STAGES };
