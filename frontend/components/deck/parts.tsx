"use client";

import { Check, ChevronDown, CircleSlash, FlaskConical, GitCommitHorizontal, OctagonX, Square, Undo2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { cx } from "@/components/ui";
import { FINDINGS, MODEL, REPOSITORY, SMALL_MODEL, STAGES, TESTS_BEFORE, type Line, type Sample, type Stage } from "./sample";
import { fixable, type Run } from "./use-run";

export type DeckProps = { run: Run; motion: "assemble" | "steady" | "leave"; onNormal: () => void; onDisconnect: () => void };
type Standing = "waiting" | "active" | "done" | "failed" | "proven" | "skipped" | "off";

/** Where a stage stands. Lime is kept for one meaning: a test proved it. */
export function stageState(run: Run, stage: Stage): [Standing, string] {
  const waiting: [Standing, string] = ["waiting", "Waiting"], done: [Standing, string] = ["done", "Done"], proven: [Standing, string] = ["proven", "Proven"];
  if (run.plan) return stage > 0 ? ["off", "Off"] : run.phase === "plans" ? done : run.item ? ["active", "Now"] : waiting;
  if (run.phase === "report") return !run.committed.length ? waiting : stage === 3 && run.committed.some((id) => id !== "DOCS-2") ? proven : done;
  if (run.phase === "undone") return stage === 4 ? ["waiting", "Undone"] : waiting;
  if (!run.item) return waiting;
  if (run.item.fix?.docs && (stage === 1 || stage === 3)) return ["skipped", "Not needed"];
  if (run.phase === "gaveup") return stage < 2 ? done : stage === 2 ? ["done", "3 tries"] : stage === 3 ? ["failed", "Still failing"] : waiting;
  if (run.phase === "stopped") return stage < run.stage ? done : waiting;
  if (stage === 3 && run.proven) return proven;
  if (stage === run.stage) return run.failing === stage ? ["failed", stage === 1 ? "As expected" : "Still failing"] : stage === 2 && run.phase === "commit" ? done : ["active", run.trying && stage > 1 ? `Try ${run.attempt} of 3` : "Now"];
  return stage < run.stage ? done : waiting;
}

export function Rhd() {
  return <svg viewBox="0 0 64 64" aria-hidden><path d="M32 3 57 17.5v29L32 61 7 46.5v-29Z" /><path d="M14 33h9l4-13 8 25 5-12h10" className="mark" /></svg>;
}
export function Hdr() {
  return <svg viewBox="0 0 64 64" aria-hidden><path d="M20 4h24l16 16v24L44 60H20L4 44V20Z" /><path d="M25 21 14 32l11 11M39 21l11 11-11 11M34 18l-4 28" className="mark" /></svg>;
}

/** A list that says when there is more below: the end fades, and a small button moves on. */
export function Scroller({ className, label, follow, children }: { className?: string; label: string; follow?: number; children: React.ReactNode }) {
  const ref = useRef<HTMLDivElement>(null), [more, setMore] = useState(false);
  useEffect(() => {
    const box = ref.current;
    if (!box) return;
    const look = () => setMore(box.scrollHeight - box.scrollTop - box.clientHeight > 12);
    const watch = new ResizeObserver(look);
    watch.observe(box);
    if (box.firstElementChild) watch.observe(box.firstElementChild);
    box.addEventListener("scroll", look, { passive: true });
    look();
    return () => { watch.disconnect(); box.removeEventListener("scroll", look); };
  }, []);
  useEffect(() => { if (follow !== undefined && ref.current) ref.current.scrollTop = ref.current.scrollHeight; }, [follow]);
  return (
    <div className={cx("scroller", more && "has-more", className)}>
      <div ref={ref} className="scroll" tabIndex={0} role="group" aria-label={label}><div>{children}</div></div>
      {more && <button type="button" className="more" tabIndex={-1} aria-label={`${label}: show more`} onClick={() => ref.current?.scrollBy({ top: ref.current.clientHeight * 0.7, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" })}><ChevronDown aria-hidden />More</button>}
    </div>
  );
}

export function Findings({ run }: { run: Run }) {
  const rest = FINDINGS.filter((item) => !item.fix);
  const label = (id: string) => (run.committed.includes(id) ? (id.startsWith("DOCS") ? "Committed" : "Proven, committed") : run.failed.includes(id) ? "Not fixed" : run.stopped.includes(id) ? "Stopped" : run.undone.includes(id) ? "Undone" : run.item?.id === id ? "Now" : run.phase === "choose" ? "" : !run.chosen.includes(id) ? "Not chosen" : run.phase === "plans" || run.chosen.indexOf(id) < run.at ? (run.plan ? "Planned" : "") : "Next");
  return (
    <>
      <h3 className="deck-label">{run.plan ? "HDR can plan" : "HDR can fix"} <b>{fixable.length}</b></h3>
      <ul className="finds">
        {fixable.map((item) => {
          const chosen = run.chosen.includes(item.id), said = label(item.id);
          return (
            <li key={item.id} className={cx("find", chosen && "is-chosen", run.item?.id === item.id && "is-now", run.committed.includes(item.id) && !item.fix?.docs && "is-proven", run.failed.includes(item.id) && "is-failed")}>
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

function Code({ title, lines, tone }: { title: React.ReactNode; lines: string[]; tone?: "failed" | "proven" }) {
  return <figure className={cx("code", tone && `is-output is-${tone}`)}><figcaption>{tone === "failed" ? <OctagonX aria-hidden /> : tone === "proven" ? <Check aria-hidden /> : null}{title}</figcaption><div className="code-body" tabIndex={0} role="group" aria-label={tone ? "Test output" : "New test"}>{lines.map((text, index) => <div key={index} className="row"><i>{tone ? "" : index + 1}</i><b> </b><code>{text}</code></div>)}</div></figure>;
}

const Why = ({ children }: { children: React.ReactNode }) => <section className="why"><h3>Why this change</h3>{children}</section>;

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
  const fix = item.fix!, { trying } = run, past = run.shown < run.stage || run.phase === "commit";
  if (run.shown === 0) return <Facts rows={[["Cause", fix.cause], ["Smallest change", fix.change], ["Where", <code key="w">{fix.file}:{fix.line}</code>], ["What could go wrong", fix.risk]]} />;
  if (fix.docs && (run.shown === 1 || run.shown === 3)) return <p className="quiet">Only a document changes, so no test is needed.</p>;
  if (run.shown === 1) return <div className="stack"><Code title={<>New test in {fix.testFile}</>} lines={fix.test!} />{past || run.step >= 2 ? <Code tone="failed" title="Fails before the fix, so the bug is real" lines={fix.failure!} /> : <p className="quiet">Running the new test on the old code.</p>}</div>;
  const diff = <Diff lines={trying?.diff ?? fix.diff} file={trying && run.attempt === 3 ? "tracker/report.py" : fix.file} line={trying && run.attempt === 3 ? 44 : fix.line} />;
  if (run.shown === 2) return <div className="stack">{diff}<Why><p>{fix.cause}</p><p><b>{trying ? `Try ${run.attempt}:` : "Change:"}</b> {trying?.change ?? fix.change}</p></Why>{!fix.docs && <Code tone="failed" title="Test output before the fix" lines={fix.failure!} />}</div>;
  if (run.shown === 3 && run.proven) return (
    <div className="stack">
      <div className="proof-count"><p><Counter to={run.tests} /><small>of {run.tests} tests pass</small></p><p className="proof-turn"><s>1 failed</s><strong><FlaskConical aria-hidden />The bug&apos;s test now passes, and so do all the others.</strong></p></div>
      {diff}
      <Code tone="proven" title="Test output after the fix" lines={fix.passed ?? []} />
      <Why><p>{fix.cause}</p><p><b>Change:</b> {fix.change}</p></Why>
    </div>
  );
  if (run.shown === 3) return run.failing === 3 && trying ? <div className="stack"><Code tone="failed" title={`Test output of try ${run.attempt}`} lines={trying.output} />{diff}<Why><p><b>Try {run.attempt}:</b> {trying.change}</p><p><b>Result:</b> {trying.result}</p></Why></div> : <div className="stack"><p className="quiet">Running all {TESTS_BEFORE + 1} tests.</p>{diff}</div>;
  return run.stage === 4 ? <Facts rows={[["Commit", <code key="c">{fix.commit}</code>], ["Branch", <code key="b">{fix.branch}</code>], ["Message", fix.message], ["GitHub", "Nothing was pushed. This commit is only on this computer."]]} /> : <p className="quiet">HDR commits only after you approve.</p>;
}

const Lines = ({ children }: { children: React.ReactNode }) => <p className="report-actions">{children}</p>;

/** After three tries HDR stops. It shows what it tried, and which decision could unblock it. */
function GaveUp({ run, item }: { run: Run; item: Sample }) {
  return (
    <div className="work" key="gaveup">
      <p className="work-id">{item.id}<span>{item.title}</span></p>
      <h2 className="work-title is-failed">Not fixed</h2>
      <p className="work-lead">HDR tried 3 times and stopped. The clone is back as it was, and nothing was committed.</p>
      <ol className="tries">{item.tries!.map((entry, index) => <li key={entry.change}><span className="try-mark"><OctagonX aria-hidden />Try {index + 1}</span><div><p>{entry.change}</p><p className="try-result">{entry.result}</p></div></li>)}</ol>
      <div className="stack"><section className="why is-next"><h3>What you can do</h3><p>{item.advice}</p><p>The last try is saved as <code>{item.id.toLowerCase()}.patch</code>.</p></section><Code tone="failed" title="Test output of try 3" lines={item.tries![run.attempt - 1].output} /></div>
    </div>
  );
}

function Plans({ run }: { run: Run }) {
  const [copied, setCopied] = useState(""), chosen = fixable.filter((entry) => run.chosen.includes(entry.id));
  const text = chosen.map(({ id, title, fix }) => `${id}: ${title}\nCause: ${fix!.cause}\nSmallest change: ${fix!.change}\nWhere: ${fix!.file}:${fix!.line}\nRisk: ${fix!.risk}`).join("\n\n");
  return (
    <div className="work" key="plans">
      <h2 className="work-title">{chosen.length === 1 ? "1 plan is ready" : `${chosen.length} plans are ready`}</h2>
      <p className="work-lead">This computer can plan fixes, but it has too little memory to write them. None of your files was changed.</p>
      <ol className="plans">{chosen.map(({ id, fix }) => <li key={id}><p><strong>{id}</strong><code>{fix!.file}:{fix!.line}</code></p><p>{fix!.cause}</p><p className="plan-change">{fix!.change}</p><p className="plan-risk">{fix!.risk}</p></li>)}</ol>
      <Lines><button type="button" className="line-button" onClick={() => navigator.clipboard.writeText(text).then(() => setCopied("Copied."), () => setCopied("The browser did not allow copying."))}>Copy the plans</button><button type="button" className="line-button" onClick={() => run.act({ type: "again" })}>Choose other findings</button><span role="status">{copied}</span></Lines>
    </div>
  );
}

function Undone({ run }: { run: Run }) {
  const item = fixable.find((entry) => entry.id === run.undone.at(-1));
  if (!item) return null;
  return (
    <div className="work" key="undone">
      <p className="work-id">{item.id}<span>{item.title}</span></p>
      <h2 className="work-title">Undone</h2>
      <p className="work-lead">The fix is no longer in your clone. Nothing is lost: you can put it back.</p>
      <Facts rows={[["Taken back", <><code>{item.fix!.commit}</code> on <code>{item.fix!.branch}</code></>], ["File", <><code>{item.fix!.file}</code> is as it was before the fix</>], ["Saved change", <code key="p">{item.id.toLowerCase()}.patch</code>], ["Other fixes", run.committed.length ? `${run.committed.join(", ")} ${run.committed.length === 1 ? "is" : "are"} still committed.` : "No other fix is committed."]]} />
      <Lines><button type="button" className="line-button" onClick={() => run.act({ type: "redo" })}>Put this fix back</button></Lines>
    </div>
  );
}

function Report({ run }: { run: Run }) {
  const good = run.committed.length, rows = fixable.filter((entry) => run.chosen.includes(entry.id));
  const outcome = (id: string, docs?: boolean) => (run.committed.includes(id) ? (docs ? ["is-done", "Document changed"] : ["is-proven", "Proven by its own test"]) : run.failed.includes(id) ? ["is-failed", "Not fixed after 3 tries"] : run.undone.includes(id) ? ["", "Undone by you"] : ["", "Stopped by you"]) as [string, string];
  return (
    <div className="work" key="report">
      <h2 className="work-title">{good === 0 ? "No fix is committed" : good === 1 ? "1 fix is ready" : `${good} fixes are ready`}</h2>
      <p className="work-lead">{good ? "Each fix is a local commit on its own branch. Nothing was pushed." : "Your clone is as it was. Nothing was pushed."}</p>
      <dl className="totals"><div><dt>Tests before</dt><dd>{TESTS_BEFORE}</dd></div><div><dt>Tests now</dt><dd>{run.tests}</dd></div><div><dt>Failing now</dt><dd>0</dd></div><div><dt>Files changed</dt><dd>{rows.filter((entry) => run.committed.includes(entry.id)).reduce((sum, entry) => sum + (entry.fix!.docs ? 1 : 2), 0)}</dd></div></dl>
      <ul className="results">{rows.map(({ id, title, fix, advice }) => {
        const [tone, word] = outcome(id, fix!.docs), kept = run.committed.includes(id);
        return (
          <li key={id} className={tone}>
            <p className="result-proof">{tone === "is-proven" ? <FlaskConical aria-hidden /> : tone === "is-failed" ? <OctagonX aria-hidden /> : tone ? <Check aria-hidden /> : <CircleSlash aria-hidden />}{word}</p>
            <div><p className="result-title">{kept ? fix!.message : title}</p>{kept ? <><p className="result-where"><code>{fix!.branch}</code><code>{fix!.commit}</code><code>{fix!.file}</code></p><p><b>Remaining risk:</b> {fix!.risk}</p></> : <p><b>Next step:</b> {run.failed.includes(id) ? advice : `The change is saved as ${id.toLowerCase()}.patch.`}</p>}</div>
          </li>
        );
      })}</ul>
      <Lines><button type="button" className="line-button" onClick={() => run.act({ type: "again" })}>Choose more findings</button></Lines>
    </div>
  );
}

export function Work({ run }: { run: Run }) {
  const { item } = run;
  if (run.phase === "choose") {
    const chosen = fixable.filter((entry) => run.chosen.includes(entry.id));
    return (
      <div className="work" key="choose">
        <h2 className="work-title">{run.plan ? "Choose what HDR may plan" : "Choose what HDR may fix"}</h2>
        <p className="work-lead">{run.plan ? "Plan only: this computer has too little memory to write fixes. HDR reads the code and changes nothing." : "Nothing in your files changes until you approve."}</p>
        {chosen.length === 0 ? <p className="quiet">Select at least one finding on the left.</p> : <ol className="plans">{chosen.map((entry) => <li key={entry.id}><p><strong>{entry.id}</strong><code>{entry.fix!.file}:{entry.fix!.line}</code></p><p>{entry.reason}</p></li>)}</ol>}
      </div>
    );
  }
  if (run.phase === "report") return <Report run={run} />;
  if (run.phase === "plans") return <Plans run={run} />;
  if (run.phase === "undone") return <Undone run={run} />;
  if (!item) return null;
  if (run.phase === "gaveup") return <GaveUp run={run} item={item} />;
  if (run.phase === "stopped") return <div className="work" key="stopped"><p className="work-id">{item.id}<span>{item.title}</span></p><h2 className="work-title">Stopped</h2><p className="work-lead">HDR put the clone back as it was. The unfinished change is saved as <code>{item.id.toLowerCase()}.patch</code>.</p><Lines><button type="button" className="line-button" onClick={() => run.act({ type: "again" })}>Back to the findings</button></Lines></div>;
  const red = run.shown === run.failing || (run.shown === 1 && run.stage > 1);
  return (
    <div className="work" key={item.id}>
      <p className="work-id">{item.id}<span>{item.title}</span></p>
      <h2 className={cx("work-title", red && !item.fix?.docs && "is-failed", run.shown === 3 && run.proven && "is-proven")}>{run.shown !== 3 || run.proven ? run.stageName : run.failing === 3 ? "Tests still fail" : "Running the tests"}</h2>
      <div className="work-body" key={`${run.shown}-${run.attempt}`}><StageBody run={run} item={item} /></div>
    </div>
  );
}

export function Activity({ run }: { run: Run }) {
  return (
    <ol className="log" aria-label="What HDR did">
      {run.log.map((entry, index) => <li key={entry.id} className={cx(`by-${entry.actor.toLowerCase()}`, entry.tone && `is-${entry.tone}`, index === run.log.length - 1 && "is-last")}><b>{entry.actor === "YOU" ? "You" : entry.actor}</b><span>{entry.tone === "failed" && <OctagonX aria-label="Failed" />}{entry.tone === "proven" && <Check aria-label="Passed" />}{entry.text}</span></li>)}
    </ol>
  );
}

export function Dock({ run }: { run: Run }) {
  return (
    <div className="dock" role="group" aria-label="HDR controls">
      <button type="button" className={cx("key is-approve", run.phase === "commit" && !run.item?.fix?.docs && "is-proven")} disabled={!run.approve || (run.phase === "choose" && run.chosen.length === 0)} onClick={() => run.act({ type: "approve" })}>
        {run.phase === "commit" ? <GitCommitHorizontal aria-hidden /> : run.approve ? <Check aria-hidden /> : <CircleSlash aria-hidden />}<span>{run.approve ?? "Nothing to approve"}</span>
      </button>
      <button type="button" className="key is-stop" disabled={!run.canStop} onClick={() => run.act({ type: "stop" })}><Square aria-hidden />Stop</button>
      <button type="button" className="key is-undo" disabled={!run.canUndo} onClick={() => run.act({ type: "undo" })}><Undo2 aria-hidden />Undo</button>
    </div>
  );
}

export const Status = ({ run }: { run: Run }) => <p className={`status is-${run.beam}`} role="status"><i aria-hidden />{run.status}</p>;
export const Leave = ({ onNormal, onDisconnect }: Pick<DeckProps, "onNormal" | "onDisconnect">) => <div className="leave"><button type="button" onClick={onNormal}>Normal view</button><button type="button" onClick={onDisconnect}><X aria-hidden />Disconnect</button></div>;
export { MODEL, REPOSITORY, SMALL_MODEL, STAGES };
