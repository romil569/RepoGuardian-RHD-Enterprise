"use client";

import { Check, FlaskConical, OctagonX, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { cx } from "@/components/ui";
import { Beam } from "./beam";
import { Activity, Dock, Findings, Hdr, Leave, Rhd, Scroller, STAGES, stageState, Status, Work, type DeckProps } from "./parts";
import type { Stage } from "./use-run";

const AT = [0.15, 0.325, 0.5, 0.675, 0.85];
const HEX = "50,3 93,27 93,73 50,97 7,73 7,27";
/** The rings are seen from a little above, so the lower ones look more open. */
const TILT = [77, 75, 73, 71, 69];

/** The Command Deck: a beam falls through a shaft of five rings, from RHD down to HDR, and the current fix sinks with it. */
export function Deck({ run, repository, repositoryId, error, motion, onNormal, onDisconnect }: DeckProps) {
  const [open, setOpen] = useState(false), last = run.log.at(-1);
  useEffect(() => {
    if (!open) return;
    const press = (event: KeyboardEvent) => { if (event.key === "Escape") setOpen(false); };
    addEventListener("keydown", press);
    return () => removeEventListener("keydown", press);
  }, [open]);
  const folded = run.hasCode || ["report", "plans", "gaveup"].includes(run.phase);
  const strip = useRef<HTMLButtonElement>(null), shut = useRef<HTMLButtonElement>(null), was = useRef(false);
  useEffect(() => { if (open) shut.current?.focus(); else if (was.current) strip.current?.focus({ preventScroll: true }); was.current = open; }, [open]);
  const standing = STAGES.map((_, index) => stageState(run, index as Stage));
  return (
    <div className={cx("deck", `is-${motion}`, run.hasCode ? "has-code" : "is-hero", folded && "is-folded")} data-state={run.beam} data-plan={run.plan || undefined} data-open={open || undefined}>
      <section className="b-findings" aria-label="Findings from RHD">
        <header><p className="b-name">Command<br />Deck</p><p className="b-where">{repository}<span>{run.session.model} on this computer</span></p>{run.plan && <p className="b-plan">Plan only</p>}</header>
        <Scroller label="Findings"><Findings run={run} /></Scroller>
      </section>
      <section className="b-shaft" aria-label="Progress of the current fix">
        <div aria-hidden className="b-depth" />
        <div className="node is-rhd"><Rhd /><p><b>RHD</b>found it</p></div>
        <div className="b-core">
          {STAGES.map((name, index) => <Ring key={name} back index={index} state={standing[index][0]} />)}
          <Beam state={run.beam} commits={run.session.commits_per_day} surge={run.surge} event={last} now={run.item ? AT[run.stage] : run.phase === "sorting" ? AT[0] : run.phase === "choose" ? 0.08 : 0.97} failing={AT[run.failing ?? 1]} proof={AT[3]} end={run.plan ? AT[0] + 0.03 : 1} />
          {STAGES.map((name, index) => <Ring key={name} index={index} state={standing[index][0]} />)}
          <ol className="levels">
            {STAGES.map((name, index) => {
              const [state, word] = standing[index], reachable = !!run.item && !run.plan && (run.phase === "working" || run.phase === "commit") && index <= run.stage;
              return (
                <li key={name} className={`level is-${state}`} style={{ top: `${AT[index] * 100}%` }}>
                  <button type="button" disabled={!reachable} aria-current={run.item && run.shown === index ? "step" : undefined} onClick={() => run.look(index as Stage)}>
                    <b>{name}</b><span>{state === "proven" ? <FlaskConical aria-hidden /> : state === "failed" ? <OctagonX aria-hidden /> : state === "done" ? <Check aria-hidden /> : null}{word}</span>
                  </button>
                </li>
              );
            })}
          </ol>
        </div>
        <div className="node is-hdr"><Hdr /><p><b>HDR</b>{run.beam === "lost" ? "no answer" : run.plan ? "plans it" : "fixes it"}</p></div>
      </section>
      <div className="b-top"><Status run={run} /><Leave onNormal={onNormal} onDisconnect={onDisconnect} /></div>
      <main className="b-work"><Scroller key={`${run.phase}-${run.item?.id}-${run.shown}-${run.attempt}`} label="Current step"><Work run={run} repositoryId={repositoryId} error={error} /></Scroller></main>
      <section className="b-activity" aria-label="HDR activity">
        <button ref={strip} type="button" className="strip" aria-expanded={open} aria-controls="hdr-activity" onClick={() => setOpen(true)}><i aria-hidden className={cx(last?.tone && `is-${last.tone}`)} /><span>HDR activity</span><b>{run.log.length}</b></button>
        <div id="hdr-activity" className="b-panel"><h3 className="deck-label">HDR activity <button ref={shut} type="button" className="shut" aria-label="Close HDR activity" onClick={() => setOpen(false)}><X aria-hidden /></button></h3><Scroller label="What HDR did" follow={run.log.length}><Activity run={run} /></Scroller></div>
      </section>
      <footer className="b-dock"><Dock run={run} /></footer>
    </div>
  );
}

function Ring({ index, state, back }: { index: number; state: string; back?: boolean }) {
  return (
    <div aria-hidden className={cx("hoop", back ? "is-back" : "is-front", `is-${state}`)} style={{ top: `${AT[index] * 100}%`, "--tilt": `${TILT[index]}deg`, "--turn": index } as React.CSSProperties}>
      {back && <i className="pool" />}
      <div><svg viewBox="0 0 100 100"><polygon points={HEX} /><polygon points={HEX} className="inner" /></svg><svg viewBox="0 0 100 100" className="under"><polygon points={HEX} /></svg></div>
    </div>
  );
}
