"use client";

import { Check, FlaskConical, OctagonX } from "lucide-react";
import { cx } from "@/components/ui";
import { Beam } from "./beam";
import { Activity, Dock, Findings, Hdr, Leave, MODEL, REPOSITORY, Rhd, STAGES, STATE_WORD, stageState, Status, Work, type DeckProps } from "./parts";
import type { Stage } from "./sample";

const AT = [0.17, 0.335, 0.5, 0.665, 0.83];
const HEX = "50,3 93,27 93,73 50,97 7,73 7,27";

/** Design B, "Reactor": the beam falls through a shaft. Each fix sinks through five rings, from RHD down to HDR. */
export function DeckB({ run, motion, onNormal, onDisconnect }: DeckProps) {
  return (
    <div className={cx("deck deck-b", `is-${motion}`)} data-state={run.beam}>
      <div aria-hidden className="b-depth" />
      <section className="b-findings" aria-label="Findings from RHD"><header><p className="b-name">Command<br />Deck</p><p className="b-where">{REPOSITORY}</p></header><div className="b-scroll"><Findings run={run} /></div></section>
      <section className="b-shaft" aria-label="Progress of the current fix">
        <div className="node is-rhd"><Rhd /><p><b>RHD</b>found it</p></div>
        <div className="b-core">
          {STAGES.map((name, index) => <Ring key={name} back at={AT[index]} state={stageState(run, index as Stage)} />)}
          <Beam vertical state={run.beam} surge={run.surge} failing={AT[1]} test={AT[3]} />
          {STAGES.map((name, index) => <Ring key={name} at={AT[index]} state={stageState(run, index as Stage)} />)}
          <ol className="levels">
            {STAGES.map((name, index) => {
              const state = stageState(run, index as Stage), reachable = !!run.item && run.phase !== "stopped" && index <= run.stage;
              return (
                <li key={name} className={`level is-${state}`} style={{ top: `${AT[index] * 100}%` }}>
                  <button type="button" disabled={!reachable} aria-current={run.item && run.shown === index ? "step" : undefined} onClick={() => run.act({ type: "view", stage: index as Stage })}>
                    <b>{name}</b><span>{state === "proven" ? <FlaskConical aria-hidden /> : state === "failed" ? <OctagonX aria-hidden /> : state === "done" ? <Check aria-hidden /> : null}{STATE_WORD[state]}</span>
                  </button>
                </li>
              );
            })}
          </ol>
        </div>
        <div className="node is-hdr"><Hdr /><p><b>HDR</b>fixes it</p></div>
      </section>
      <main className="b-work"><Status run={run} /><Work run={run} /></main>
      <section className="b-activity" aria-label="HDR activity"><Leave onNormal={onNormal} onDisconnect={onDisconnect} /><h3 className="deck-label">HDR activity</h3><Activity run={run} /><p className="b-model">{MODEL}<span>on this computer. HDR never pushes.</span></p></section>
      <footer className="b-dock"><Dock run={run} /></footer>
    </div>
  );
}

function Ring({ at, state, back }: { at: number; state: string; back?: boolean }) {
  return <div aria-hidden className={cx("hoop", back ? "is-back" : "is-front", `is-${state}`)} style={{ top: `${at * 100}%` }}><svg viewBox="0 0 100 100"><polygon points={HEX} /><polygon points={HEX} className="inner" /></svg></div>;
}
