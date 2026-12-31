"use client";

import { Check, ChevronDown, CircleSlash, FlaskConical, GitCommitHorizontal, OctagonX, Square, Undo2, X } from "lucide-react";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { cx } from "@/components/ui";
import { downloadFrom } from "@/lib/api";
import { words } from "@/lib/format";
import type { HdrItem } from "@/lib/types";
import { isDone, passed, STAGES, type Run, type Stage } from "./use-run";

export type DeckProps = { run: Run; repository: string; repositoryId: number; error: string | null; motion: "assemble" | "steady" | "leave"; onNormal: () => void; onDisconnect: () => void };
type Standing = "waiting" | "active" | "done" | "failed" | "proven" | "skipped" | "off";
const DECISION: Record<string, string> = { NEEDS_INFO: "Needs information", DUPLICATE: "Possible duplicate", ALREADY_IN_PR: "Already in a pull request", NEEDS_DECISION: "Needs your decision", NOT_IN_CODE: "Not in this code" };

/** Where a stage stands. Lime is kept for one meaning: a test proved it. */
export function stageState(run: Run, stage: Stage): [Standing, string] {
  const waiting: [Standing, string] = ["waiting", "Waiting"], done: [Standing, string] = ["done", "Done"], proven: [Standing, string] = ["proven", "Passed"];
  if (run.plan) return stage > 0 ? ["off", "Off"] : run.phase === "sorting" ? ["active", "Now"] : done;
  if (run.phase === "sorting") return stage === 0 ? ["active", "Now"] : waiting;
  if (run.phase === "report") return !run.chosen.some((id) => run.done.some((item) => item.id === id)) ? waiting : stage === 3 && run.done.some((item) => item.status === "FIXED" && run.chosen.includes(item.id)) ? proven : done;
  if (run.phase === "undone") return stage === 4 ? ["waiting", "Undone"] : waiting;
  if (!run.item) return waiting;
  if (run.docs && (stage === 1 || stage === 3)) return ["skipped", "Not needed"];
  if (run.phase === "gaveup") return !run.item.tries.length ? (stage < 1 ? done : stage === 1 ? ["failed", "No proof"] : waiting) : stage < 2 ? done : stage === 2 ? ["done", `${run.item.tries.length} tries`] : stage === 3 ? ["failed", "Still failing"] : waiting;
  if (run.phase === "stopped") return stage < run.stage ? done : waiting;
  if (stage === 3 && run.proven) return proven;
  if (stage === run.stage) return run.failing === stage ? ["failed", stage === 1 ? "As expected" : "Still failing"] : stage === 2 && run.phase === "commit" ? done : ["active", run.attempt > 1 && stage > 1 ? `Try ${run.attempt} of ${run.session.max_attempts}` : "Now"];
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
      <div ref={ref} className="scroll" tabIndex={0} role="region" aria-label={label}><div>{children}</div></div>
      {more && <button type="button" className="more" tabIndex={-1} aria-label={`${label}: show more`} onClick={() => ref.current?.scrollBy({ top: ref.current.clientHeight * 0.7, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" })}><ChevronDown aria-hidden />More</button>}
    </div>
  );
}

export function Findings({ run }: { run: Run }) {
  const label = (item: HdrItem) => (isDone(item) ? (item.docs ? "Committed" : "Tests pass, committed") : item.status === "UNDONE" ? "Undone" : item.status === "STOPPED" && item.stopped_because?.startsWith("You ") ? "Stopped" : item.status === "NOT_REPRODUCED" || item.status === "STOPPED" ? "Not fixed" : run.item?.id === item.id ? "Now" : run.phase === "choose" ? "" : run.phase === "plans" && run.chosen.includes(item.id) ? "Planned" : run.chosen.indexOf(item.id) > run.at ? "Next" : "Not chosen");
  if (run.phase === "sorting") return <p className="quiet">HDR reads the most important findings first and looks for the cause of each in the code.</p>;
  return (
    <>
      <h3 className="deck-label">{run.plan ? "HDR can plan" : "HDR can fix"} <b>{run.fixable.length}</b></h3>
      {run.fixable.length === 0 && <p className="quiet none">None of the findings it read has a cause that a small change fixes.</p>}
      <ul className="finds">
        {run.fixable.map((item) => {
          const chosen = run.chosen.includes(item.id), said = label(item);
          return (
            <li key={item.id} className={cx("find", chosen && "is-chosen", run.item?.id === item.id && "is-now", item.status === "FIXED" && "is-proven", said === "Not fixed" && "is-failed")}>
              <label>
                <input type="checkbox" checked={chosen || isDone(item)} disabled={run.phase !== "choose" || isDone(item)} onChange={() => run.toggle(item.id)} />
                <span className="box" aria-hidden><Check /></span>
                <span className="find-text"><span className="find-meta"><span>{item.id}</span>{item.priority && <span>{words(item.priority)}</span>}{said && <em>{said}</em>}</span><span className="find-title"><Title text={item.title} /></span></span>
              </label>
            </li>
          );
        })}
      </ul>
      {run.unread.length > 0 && <><h3 className="deck-label">Not read yet <b>{run.unread.length}</b></h3><div className="finds"><button type="button" className="line-button" disabled={run.busy || run.lost || !["choose", "report", "plans", "undone"].includes(run.phase)} onClick={() => run.act("read-more")}>Read more findings</button></div></>}
      {run.rest.length > 0 && <><h3 className="deck-label">Not for HDR now <b>{run.rest.length}</b></h3>
        <ul className="finds is-rest">{run.rest.map((item) => <li key={item.id} className="find"><div><span className="find-text"><span className="find-meta"><span>{item.id}</span><em>{DECISION[item.category] ?? words(item.category)}{item.duplicate_of ? ` of ${item.duplicate_of}` : ""}</em></span><span className="find-title"><Title text={item.title} /></span><span className="find-why">{item.reason}</span></span></div></li>)}</ul></>}
    </>
  );
}

type Row = { kind: "same" | "add" | "cut"; number: number | null; text: string };
type FileDiff = { file: string; rows: Row[] };

/** Reads a unified diff. Lines it does not know are left out of the numbers, never out of the text. */
export function readDiff(text: string): FileDiff[] {
  const files: FileDiff[] = [];
  let before = 0, after = 0, inside = false;
  for (const line of text.split("\n")) {
    const hunk = /^@@ -(\d+)(?:,\d+)? \+(\d+)/.exec(line);
    if (hunk) { before = Number(hunk[1]); after = Number(hunk[2]); if (inside) files.at(-1)?.rows.push({ kind: "same", number: null, text: "…" }); inside = true; continue; }
    if (line.startsWith("diff --git")) { inside = false; continue; }
    if (!inside || line.startsWith("--- a/") || line.startsWith("--- /dev/null")) {
      if (line.startsWith("--- ")) { inside = false; files.push({ file: line.slice(4).replace(/^a\//, ""), rows: [] }); }
      if (line.startsWith("+++ ") && line !== "+++ /dev/null" && files.length) files[files.length - 1].file = line.slice(4).replace(/^b\//, "");
      continue;
    }
    const rows = files.at(-1)?.rows;
    if (!rows) continue;
    if (line.startsWith("+")) rows.push({ kind: "add", number: after++, text: line.slice(1) });
    else if (line.startsWith("-")) rows.push({ kind: "cut", number: before++, text: line.slice(1) });
    else if (line.startsWith(" ") || line === "") { rows.push({ kind: "same", number: after++, text: line.slice(1) }); before++; }
    else rows.push({ kind: "same", number: null, text: line });
  }
  for (const file of files) while (file.rows.at(-1)?.text === "" && file.rows.at(-1)?.kind === "same") file.rows.pop();
  return files;
}

function Diff({ text }: { text: string | null }) {
  const files = useMemo(() => (text ? readDiff(text).sort((a, b) => Number(/(^|\/)tests?\//.test(a.file)) - Number(/(^|\/)tests?\//.test(b.file))) : []), [text]);
  if (!text) return null;
  if (!files.length) return <Code title="The change" lines={text.split("\n")} />;
  return <>{files.map(({ file, rows }) => (
    <figure className="code" key={file}>
      <figcaption>{file}</figcaption>
      <div className="code-body" tabIndex={0} role="group" aria-label={`Change in ${file}`}>
        {rows.map((row, index) => <div key={index} className={`row is-${row.kind}`}><i>{row.number}</i><b aria-label={row.kind === "add" ? "added" : row.kind === "cut" ? "removed" : undefined}>{row.kind === "add" ? "+" : row.kind === "cut" ? "−" : " "}</b><code>{row.text}</code></div>)}
      </div>
    </figure>
  ))}</>;
}

function Code({ title, lines, tone }: { title: React.ReactNode; lines: string[]; tone?: "failed" | "proven" }) {
  return <figure className={cx("code", tone && `is-output is-${tone}`)}><figcaption>{tone === "failed" ? <OctagonX aria-hidden /> : tone === "proven" ? <Check aria-hidden /> : null}{title}</figcaption><div className="code-body" tabIndex={0} role="group" aria-label={tone ? "Test output" : "New test"}>{lines.map((text, index) => <div key={index} className="row"><i>{tone ? "" : index + 1}</i><b> </b><code>{text}</code></div>)}</div></figure>;
}
const lines = (text: string | null | undefined) => (text ?? "").replace(/\n+$/, "").split("\n");
/** Lets a long name such as TRACKER_CARRIER_TIMEOUT break after an underscore. */
const Title = ({ text }: { text: string }) => <>{text.split(/(?<=_)/).map((part, at) => <Fragment key={at}>{at > 0 && <wbr />}{part}</Fragment>)}</>;
const limit = (run: Run) => `HDR stops by itself after ${Math.round(run.session.limit_seconds / 60)} minutes on one finding. You can stop it before.`;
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

const place = (item: HdrItem) => (item.file ? <code>{item.file}{item.line ? `:${item.line}` : ""}</code> : null);

function StageBody({ run, item }: { run: Run; item: HdrItem }) {
  const { shown, stage, phase } = run;
  if (shown === 0) return <><Facts rows={[["Cause", item.cause ?? item.reason], ["Smallest change", item.change], ["Where", place(item)]].filter((row) => row[1]) as [string, React.ReactNode][]} />{phase === "working" && stage === 0 && <p className="quiet">Running all tests once on the code as it is, so that HDR knows what already fails. {limit(run)}</p>}</>;
  if (run.docs && (shown === 1 || shown === 3)) return <p className="quiet">Only a document changes, so no test is needed.</p>;
  if (shown === 1) return !item.test ? <div className="stack"><p className="quiet">HDR writes a test that shows the bug. It must fail before anything is fixed. {limit(run)}</p><Why><p>{item.cause}</p><p><b>Plan:</b> {item.change}</p></Why></div> : <div className="stack"><Code title={<>New test in {item.test_file}</>} lines={lines(item.test)} />{item.failure ? <Code tone="failed" title="Fails before the fix, so the bug is real" lines={lines(item.failure)} /> : <p className="quiet">Running the new test on the old code.</p>}</div>;
  const last = item.tries.at(-1), change = run.phase === "commit" ? item.whole : item.diff;
  if (shown === 2) return <div className="stack">{run.phase === "commit" || stage > 2 ? <Diff text={change} /> : <>{last && <><p className="quiet">{last.result} HDR took that change back and thinks again.</p><Code tone="failed" title={`Test output of try ${item.tries.length}`} lines={lines(last.output)} /></>}{!last && <p className="quiet">HDR writes the smallest change that fixes the cause.</p>}</>}<Why><p>{item.cause}</p><p><b>Plan:</b> {item.change}</p>{item.risk && phase === "commit" && <p><b>What could go wrong:</b> {item.risk}</p>}</Why>{!run.docs && item.failure && !last && <Code tone="failed" title="Test output before the fix" lines={lines(item.failure)} />}</div>;
  if (shown === 3 && run.proven) {
    const proof = item.proven, total = passed(proof?.suite_after_summary);
    return (
      <div className="stack">
        <div className="proof-count">{total > 0 && <p><Counter to={total} /><small>{total === 1 ? "test passes" : "tests pass"}</small></p>}<p className="proof-turn"><s>{proof?.before_summary || "The new test failed"}</s><strong><FlaskConical aria-hidden />{proof?.suite_after_exit ? "The bug's test now passes. Some tests failed before this fix and still fail." : "The bug's test now passes, and so do all the others."}</strong></p></div>
        <p className="quiet">Passing tests do not prove that a change is right. Read it before you approve.</p>
        <Diff text={change} />
        <Facts rows={[["Commit message", item.message], ["Cause", item.cause], ["What could go wrong", item.risk], ["All tests before", proof?.suite_before_summary || "No summary"], ["All tests after", proof?.suite_after_summary || "No summary"]]} />
      </div>
    );
  }
  if (shown === 3) return run.failing === 3 && last ? <div className="stack"><Code tone="failed" title={`Test output of try ${item.tries.length}`} lines={lines(last.output)} /><Diff text={last.diff} /></div> : <div className="stack"><p className="quiet">Running the new test and then all tests on the changed code.</p><Diff text={item.diff} /></div>;
  return <p className="quiet">HDR commits only after you approve.</p>;
}

const Lines = ({ children }: { children: React.ReactNode }) => <p className="report-actions">{children}</p>;
const Id = ({ item }: { item: HdrItem }) => <p className="work-id">{item.id}<span>{item.title}</span></p>;

/** HDR stops when it has no proof or after its last try. It shows what it tried, and why it stopped. */
const NOT_BACK = "Nothing was committed, but HDR could not put the clone back as it was. It may still be on a branch that starts with hdr/. Look at it before you go on.";

function GaveUp({ item, run }: { item: HdrItem; run: Run }) {
  const tried = item.tries.length;
  return (
    <div className="work" key="gaveup">
      <Id item={item} />
      <h2 className="work-title is-failed">Not fixed</h2>
      <p className="work-lead">{tried ? `HDR tried ${tried} ${tried === 1 ? "time" : "times"} and stopped.` : "HDR stopped before it changed the code."} {item.not_back ? NOT_BACK : "The clone is back as it was, and nothing was committed."}</p>
      {run.session.careful && <section className="why is-next"><h3>Try again with Careful?</h3><p>Careful looks at more code and has three tries, but takes several minutes. It uses {run.session.careful} for this finding only. HDR still asks you before a commit.</p><Lines><button type="button" className="line-button" disabled={run.busy || run.lost} onClick={() => run.act("careful")}>Try again with Careful</button></Lines></section>}
      {tried > 0 && <ol className="tries">{item.tries.map((entry, index) => <li key={index}><span className="try-mark"><OctagonX aria-hidden />Try {index + 1}</span><div>{readDiff(entry.diff ?? "").flatMap(({ file, rows }) => rows.filter((row) => row.kind === "add").slice(0, 3).map((row, at) => <p key={`${file}-${at}`} className="try-code"><b>+</b> <code>{row.text.trim()}</code></p>))}<p className="try-result">{entry.result}</p></div></li>)}</ol>}
      <div className="stack">
        <section className="why is-next"><h3>{tried ? "What you can do" : "Why it stopped"}</h3>{tried ? <p>Read the last test output below. The report may lack a detail that only you know. Add it to the issue, analyze again, and HDR can try with more information.</p> : <p className="said">{item.stopped_because}</p>}{item.patch && <p>The last change is saved as <code>{item.patch}</code>.</p>}</section>
        {tried > 0 && <><Code tone="failed" title={`Test output of try ${tried}`} lines={lines(item.tries[tried - 1].output)} /><Diff text={item.tries[tried - 1].diff} /></>}
        {!tried && item.test && <Code title={<>The test HDR wrote in {item.test_file}</>} lines={lines(item.test)} />}
      </div>
    </div>
  );
}

function Plans({ run }: { run: Run }) {
  const [copied, setCopied] = useState(""), chosen = run.fixable.filter((entry) => run.chosen.includes(entry.id));
  const text = chosen.map((item) => `${item.id}: ${item.title}\nCause: ${item.reason}\nSmallest change: ${item.change}\nWhere: ${item.file}:${item.line}`).join("\n\n");
  return (
    <div className="work" key="plans">
      <h2 className="work-title">{chosen.length === 1 ? "1 plan is ready" : `${chosen.length} plans are ready`}</h2>
      <p className="work-lead">Plan only: HDR read the code and wrote down what to change. None of your files was changed. A plan can be wrong, so check it before you use it.</p>
      <ol className="plans">{chosen.map((item) => <li key={item.id}><p><strong>{item.id}</strong>{place(item)}</p><p>{item.reason}</p><p className="plan-change">{item.change}</p></li>)}</ol>
      <Lines><button type="button" className="line-button" onClick={() => navigator.clipboard.writeText(text).then(() => setCopied("Copied."), () => setCopied("The browser did not allow copying."))}>Copy the plans</button><button type="button" className="line-button" onClick={() => run.act("again")}>Choose other findings</button><span role="status">{copied}</span></Lines>
    </div>
  );
}

function Undone({ run }: { run: Run }) {
  const item = run.session.findings.find((entry) => entry.id === run.session.undone.at(-1));
  if (!item) return null;
  const others = run.done.map((entry) => entry.id);
  return (
    <div className="work" key="undone">
      <Id item={item} />
      <h2 className="work-title">Undone</h2>
      <p className="work-lead">The branch with this fix is gone from your clone. Nothing is lost: you can put it back.</p>
      <Facts rows={[["Taken back", <><code>{item.commit?.slice(0, 7)}</code> on <code>{item.branch}</code></>], ["Saved change", <code key="p">{`undone-${item.id.toLowerCase()}.patch`}</code>], ["Other fixes", others.length ? `${others.join(", ")} ${others.length === 1 ? "is" : "are"} still committed.` : "No other fix is committed."]]} />
      <Lines><button type="button" className="line-button" disabled={!run.canRedo} onClick={() => run.act("redo")}>Put this fix back</button></Lines>
    </div>
  );
}

function Report({ run, repositoryId }: { run: Run; repositoryId: number }) {
  const [problem, setProblem] = useState("");
  const rows = run.fixable.filter((item) => run.chosen.includes(item.id) || isDone(item)), good = rows.filter(isDone), last = good.filter((item) => item.proven).at(-1);
  const outcome = (item: HdrItem): [string, string] => (item.status === "FIXED" ? ["is-proven", "Passes its new test and all others"] : item.status === "DOCS_FIXED" ? ["is-done", "Document changed"] : item.status === "UNDONE" ? ["", "Undone by you"] : item.status === "NOT_REPRODUCED" ? ["is-failed", "Could not be proven"] : item.tries.length ? ["is-failed", `Not fixed after ${item.tries.length} tries`] : ["", "Stopped"]);
  return (
    <div className="work" key="report">
      <h2 className="work-title">{good.length === 0 ? "No fix is committed" : good.length === 1 ? "1 fix is ready" : `${good.length} fixes are ready`}</h2>
      <p className="work-lead">{good.length ? "Each fix is a local commit on its own branch. Nothing was pushed. Passing tests do not prove that a change is right, so read each one." : "Your clone is as it was. Nothing was pushed."}</p>
      {last?.proven && <dl className="totals"><div><dt>Tests before</dt><dd>{passed(last.proven.suite_before_summary)}</dd></div><div><dt>Tests with the last fix</dt><dd>{passed(last.proven.suite_after_summary)}</dd></div><div><dt>Files changed</dt><dd>{new Set(good.flatMap((item) => item.files)).size}</dd></div></dl>}
      <ul className="results">{rows.map((item) => {
        const [tone, word] = outcome(item), kept = isDone(item);
        return (
          <li key={item.id} className={tone}>
            <p className="result-proof">{tone === "is-proven" ? <FlaskConical aria-hidden /> : tone === "is-failed" ? <OctagonX aria-hidden /> : tone ? <Check aria-hidden /> : <CircleSlash aria-hidden />}{word}</p>
            <div><p className="result-title">{kept ? item.message ?? item.title : item.title}</p>{kept ? <><p className="result-where"><code>{item.branch}</code><code>{item.commit?.slice(0, 7)}</code>{item.files.map((file) => <code key={file}>{file}</code>)}</p>{item.risk && <p><b>What could go wrong:</b> {item.risk}</p>}</> : <p className="said"><b>Why:</b> {item.stopped_because?.split("\n")[0]}</p>}</div>
          </li>
        );
      })}</ul>
      <Lines><button type="button" className="line-button" onClick={() => downloadFrom(`/api/repositories/${repositoryId}/hdr/report.md`, "hdr-report.md").then(() => setProblem(""), (error: Error) => setProblem(error.message))}>Download the fix report</button><button type="button" className="line-button" onClick={() => run.act("again")}>Choose more findings</button><span role="status">{problem}</span></Lines>
    </div>
  );
}

function Choose({ run }: { run: Run }) {
  const chosen = run.fixable.filter((item) => run.chosen.includes(item.id)), { warnings, test_command: command } = run.session;
  return (
    <div className="work" key="choose">
      <h2 className="work-title">{!run.open.length ? "Nothing to choose" : run.plan ? "Choose what HDR may plan" : "Choose what HDR may fix"}</h2>
      <p className="work-lead">{!run.open.length ? `HDR found no ${run.fixable.length ? "other " : ""}finding that a small change can fix.${run.unread.length ? " It can read more findings." : ""}` : run.plan ? "Plan only: HDR reads the code and changes nothing. The causes below are possible, not certain. Check them yourself." : "Nothing in your files changes until you approve. The causes below are possible, not certain. Check them yourself."}</p>
      {warnings.length > 0 && <ul className="warn">{warnings.map((text) => <li key={text}>{text}</li>)}</ul>}
      {run.open.length > 0 && chosen.length === 0 && <p className="quiet">Select at least one finding on the left.</p>}
      <ol className="plans">{chosen.map((item) => <li key={item.id}><p><strong>{item.id}</strong>{place(item)}</p><p>{item.reason}</p><p className="plan-change">{item.change}</p></li>)}</ol>
      {run.needsTests && (command ? <label className="consent"><input type="checkbox" checked={run.tests} onChange={(event) => run.setTests(event.target.checked)} /><span className="box" aria-hidden><Check /></span><span>HDR may run this project&apos;s own code with <code>{command}</code>. Allow this only for a project you trust: tests run with your rights on this computer.</span></label> : <p className="quiet">This project has no Python tests, so HDR cannot prove a code fix here. It can still change documents.</p>)}
    </div>
  );
}

function Sorting({ run }: { run: Run }) {
  const now = run.session.sorting;
  return (
    <div className="work" key="sorting">
      <h2 className="work-title">Reading the findings</h2>
      <p className="work-lead">HDR looks for the cause of each finding in the code. Nothing is changed. You can stop it at any time and use what it has read.</p>
      {now && <><p className="read-count"><b>{now.done + 1}</b> of {now.total}</p><div className="read-bar" role="progressbar" aria-label="Findings read" aria-valuemin={0} aria-valuemax={now.total} aria-valuenow={now.done}><i style={{ width: `${(now.done / now.total) * 100}%` }} /></div><p className="work-id">{now.id}<span>{now.title}</span></p></>}
    </div>
  );
}

export function Work({ run, repositoryId, error }: { run: Run; repositoryId: number; error: string | null }) {
  const { item, phase } = run;
  const body = () => {
    if (phase === "sorting") return <Sorting run={run} />;
    if (phase === "choose") return <Choose run={run} />;
    if (phase === "report") return <Report run={run} repositoryId={repositoryId} />;
    if (phase === "plans") return <Plans run={run} />;
    if (phase === "undone") return <Undone run={run} />;
    if (!item) return null;
    if (phase === "gaveup") return <GaveUp item={item} run={run} />;
    if (phase === "stopped") return <div className="work" key="stopped"><Id item={item} /><h2 className="work-title">Stopped</h2><p className="work-lead">{item.not_back ? NOT_BACK : "The clone is back as it was."}{item.patch && <> The unfinished change is saved as <code>{item.patch}</code>.</>}</p><Lines><button type="button" className="line-button" onClick={() => run.act("again")}>Back to the findings</button></Lines></div>;
    const red = run.shown === run.failing || (run.shown === 1 && !!item.failure);
    return (
      <div className="work" key={item.id}>
        <Id item={item} />
        <h2 className={cx("work-title", red && !run.docs && "is-failed", run.shown === 3 && run.proven && "is-proven")}>{run.shown !== 3 || run.proven ? run.stageName : run.failing === 3 ? "Tests still fail" : "Running the tests"}</h2>
        <div className="work-body" key={`${run.shown}-${run.attempt}`}><StageBody run={run} item={item} /></div>
      </div>
    );
  };
  return <>{error && <p className="deck-error" role="alert">{error}</p>}{body()}</>;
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
      <button type="button" className={cx("key is-approve", run.proven && "is-proven")} disabled={!run.canApprove} onClick={() => run.act("approve")}>
        {run.phase === "commit" ? <GitCommitHorizontal aria-hidden /> : run.approve ? <Check aria-hidden /> : <CircleSlash aria-hidden />}<span>{run.approve ?? "Nothing to approve"}</span>
      </button>
      <button type="button" className="key is-stop" disabled={!run.canStop} onClick={() => run.act("stop")}><Square aria-hidden />{run.phase === "commit" ? "Reject" : "Stop"}</button>
      <button type="button" className="key is-undo" disabled={!run.canUndo} onClick={() => run.act("undo")}><Undo2 aria-hidden />Undo</button>
    </div>
  );
}

export const Status = ({ run }: { run: Run }) => <p className={`status is-${run.beam}`} role="status"><i aria-hidden />{run.status}</p>;
export const Leave = ({ onNormal, onDisconnect }: Pick<DeckProps, "onNormal" | "onDisconnect">) => <div className="leave"><button type="button" onClick={onNormal}>Normal view</button><button type="button" onClick={onDisconnect}><X aria-hidden />Disconnect</button></div>;
export { STAGES };
