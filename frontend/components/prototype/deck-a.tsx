"use client";

import { Check, FlaskConical, OctagonX } from "lucide-react";
import { cx } from "@/components/ui";
import { Beam } from "./beam";
import { Activity, Dock, Findings, Hdr, Leave, MODEL, REPOSITORY, Rhd, STAGES, STATE_WORD, stageState, Status, Work, type DeckProps } from "./parts";
import type { Stage } from "./sample";

const AT = [0.1, 0.3, 0.5, 0.7, 0.9];

/** Design A, "Bridge": the beam spans the room. Each fix travels through five gates from RHD to HDR. */
export function DeckA({ run, motion, onNormal, onDisconnect }: DeckProps) {
  return (
    <div className={cx("deck deck-a", `is-${motion}`)} data-state={run.beam}>
      <div aria-hidden className="a-floor"><div /></div>
      <header className="a-top"><p className="a-name">Command Deck</p><p className="a-where">{REPOSITORY}<span>{MODEL} on this computer</span></p><Leave onNormal={onNormal} onDisconnect={onDisconnect} /></header>
      <section className="a-bridge" aria-label="Progress of the current fix">
        <div className="node is-rhd"><Rhd /><p><b>RHD</b>found it</p></div>
        <div className="a-span">
          <Beam state={run.beam} surge={run.surge} failing={AT[1]} test={AT[3]} />
          <ol className="gates">
            {STAGES.map((name, index) => {
              const state = stageState(run, index as Stage), reachable = !!run.item && run.phase !== "stopped" && index <= run.stage;
              return (
                <li key={name} className={`gate is-${state}`} style={{ left: `${AT[index] * 100}%` }}>
                  <svg viewBox="0 0 60 120" aria-hidden><path className="half" d="M26 4 8 22v76l18 18" /><path className="half is-right" d="M34 4l18 18v76l-18 18" /></svg>
                  <button type="button" disabled={!reachable} aria-current={run.item && run.shown === index ? "step" : undefined} onClick={() => run.act({ type: "view", stage: index as Stage })}>
                    <b>{name}</b><span>{state === "proven" ? <FlaskConical aria-hidden /> : state === "failed" ? <OctagonX aria-hidden /> : state === "done" ? <Check aria-hidden /> : null}{STATE_WORD[state]}</span>
                  </button>
                </li>
              );
            })}
          </ol>
        </div>
        <div className="node is-hdr"><p><b>HDR</b>fixes it</p><Hdr /></div>
      </section>
      <div className="a-main">
        <section className="slab is-left" aria-label="Findings from RHD"><div className="slab-in"><Findings run={run} /></div></section>
        <main className="slab is-center"><div className="slab-in"><Work run={run} /></div></main>
        <section className="slab is-right" aria-label="HDR activity"><div className="slab-in"><h3 className="deck-label">HDR activity</h3><Activity run={run} /></div></section>
      </div>
      <footer className="a-dock"><Status run={run} /><Dock run={run} /><p className="a-local">Local only. HDR never pushes.</p></footer>
    </div>
  );
}
