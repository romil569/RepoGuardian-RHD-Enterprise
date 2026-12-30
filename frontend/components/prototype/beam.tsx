"use client";

import { useEffect, useRef } from "react";
import { COMMITS } from "./sample";

type Props = { vertical?: boolean; state: "idle" | "working" | "failed" | "proven" | "stopped"; surge: number; /** Where the two test stages sit on the beam, 0 to 1. */ failing: number; test: number };

const CYAN = [0, 229, 255], MAGENTA = [255, 43, 214], LIME = [182, 255, 60], RED = [255, 77, 94];
const mix = (a: number[], b: number[], t: number) => a.map((value, index) => value + (b[index] - value) * Math.min(1, Math.max(0, t)));
const css = (color: number[], alpha: number) => `rgba(${color.map(Math.round).join(",")},${alpha})`;
const beat = (x: number) => (x < 0.18 ? -0.12 * Math.sin((x / 0.18) * Math.PI) : x < 0.34 ? (x - 0.18) / 0.16 : x < 0.52 ? 1 - ((x - 0.34) / 0.18) * 1.38 : x < 0.68 ? -0.38 + ((x - 0.52) / 0.16) * 0.38 : 0);
const PEAK = Math.max(...COMMITS);

/** The live line between RHD and HDR. Its beats are the repository's commits per day, its colour is the state of the run. */
export function Beam({ vertical = false, state, surge, failing, test }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const live = useRef({ state, surge, failing, test, energy: 0.35, fail: 0, proven: 0, surgedAt: -1e9, lastSurge: surge });
  useEffect(() => { Object.assign(live.current, { state, failing, test }); if (surge !== live.current.lastSurge) { live.current.lastSurge = surge; live.current.surgedAt = performance.now(); } }, [state, surge, failing, test]);

  useEffect(() => {
    const canvas = ref.current, pen = canvas?.getContext("2d");
    if (!canvas || !pen) return;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0, before = 0, along = 0, across = 0;
    const size = () => {
      const ratio = Math.min(2, devicePixelRatio), box = canvas.getBoundingClientRect();
      canvas.width = Math.max(1, box.width * ratio);
      canvas.height = Math.max(1, box.height * ratio);
      [along, across] = vertical ? [box.height, box.width] : [box.width, box.height];
      pen.setTransform(ratio, 0, 0, ratio, 0, 0);
      if (vertical) pen.transform(0, 1, -1, 0, box.width, 0);
    };
    const draw = (now: number) => {
      const it = live.current, step = Math.min(0.05, (now - before) / 1000), ease = still ? 1 : 1 - Math.exp(-step * 3.2);
      before = now;
      it.energy += ((it.state === "working" ? 1 : it.state === "failed" ? 0.85 : it.state === "proven" ? 0.6 : it.state === "stopped" ? 0.05 : 0.32) - it.energy) * ease;
      it.fail += ((it.state === "failed" ? 1 : 0) - it.fail) * ease;
      it.proven += ((it.state === "proven" ? 1 : 0) - it.proven) * ease;
      const time = still ? 0 : now / 1000, middle = across / 2, spot = it.test * along, broken = it.failing * along;
      const since = (now - it.surgedAt) / 1000, front = still ? 1e9 : Math.max(0, since) * along * 0.95, swell = since < 0 || still ? 0 : Math.exp(-since * 1.1) * Math.min(1, since * 6);
      const colour = (x: number) => {
        let base = mix(CYAN, MAGENTA, (x / along - 0.3) / 0.4);
        base = mix(base, RED, it.fail * Math.exp(-(((x - broken) / (along * 0.13)) ** 2)) * 1.3);
        const reach = it.proven * (Math.abs(x - spot) < front ? 1 : 0) * Math.max(Math.exp(-Math.abs(x - spot) / (along * 0.16)), swell * 1.1);
        const lit = Math.min(1, Math.max(0, (reach - 0.22) / 0.3));
        return mix(base, LIME, lit * lit * (3 - 2 * lit));
      };
      pen.save();
      pen.setTransform(1, 0, 0, 1, 0, 0);
      pen.clearRect(0, 0, canvas.width, canvas.height);
      pen.restore();
      pen.globalCompositeOperation = "lighter";
      const gradient = (alpha: number) => { const paint = pen.createLinearGradient(0, 0, along, 0); for (let i = 0; i <= 24; i++) paint.addColorStop(i / 24, css(colour((i / 24) * along), alpha * Math.min(1, i / 1.2, (24 - i) / 1.2))); return paint; };
      const reachAcross = Math.min(middle * 0.82, 96), days = COMMITS.length, shift = still ? 0 : (time * (0.6 + it.energy * 2.4)) % days;
      const height = (x: number, strand: number) => {
        const place = (x / along) * 30 - shift + days * 4, day = Math.floor(place) % days, edge = Math.sin((x / along) * Math.PI) ** 0.5;
        const heart = strand > 1 ? 0 : -beat(place - Math.floor(place)) * (COMMITS[day] / PEAK) * reachAcross * (0.25 + 0.55 * it.energy) * (strand ? 0.55 : 1);
        const wave = Math.sin(x * (0.011 + strand * 0.004) - time * (1.1 + strand * 0.5) + strand * 2.1) * reachAcross * 0.13 * it.energy * (strand + 0.6);
        const jag = it.fail * Math.exp(-(((x - broken) / (along * 0.09)) ** 2)) * Math.sin(x * 0.9 + time * 9 + strand) * Math.sin(x * 0.37) * reachAcross * 0.42;
        const burst = swell * Math.exp(-(((Math.abs(x - spot) - front) / (along * 0.07)) ** 2)) * Math.sin(x * 0.11 + strand) * reachAcross * 0.9;
        return (heart + wave + jag + burst) * edge;
      };
      for (let strand = 0; strand < 4; strand++) {
        pen.beginPath();
        for (let x = 0; x <= along; x += 2.5) pen.lineTo(x, middle + height(x, strand));
        if (strand < 2) { pen.strokeStyle = gradient(0.1); pen.lineWidth = 9; pen.stroke(); }
        pen.strokeStyle = gradient(strand === 0 ? 0.95 : 0.34);
        pen.lineWidth = strand === 0 ? 1.8 : 1;
        pen.stroke();
      }
      for (let layer = 1; layer <= 10; layer++) { const width = 3 + (layer / 10) ** 2 * (46 + swell * 90); pen.fillStyle = gradient((0.075 + swell * 0.05) * (1.15 - layer / 10) * (0.5 + it.energy * 0.6)); pen.fillRect(0, middle - width / 2, along, width); }
      pen.fillStyle = "rgba(240,250,255,.85)";
      pen.fillRect(along * 0.02, middle - 0.75, along * 0.96, 1.5);
    };
    const loop = (now: number) => { draw(now); frame = still ? 0 : requestAnimationFrame(loop); };
    const wake = () => { cancelAnimationFrame(frame); frame = 0; if (!document.hidden) frame = requestAnimationFrame((now) => { before = now; loop(now); }); };
    const watch = new ResizeObserver(() => { size(); if (still) draw(performance.now()); });
    watch.observe(canvas);
    size();
    wake();
    const redraw = still ? setInterval(() => { before = 0; draw(performance.now()); }, 400) : undefined;
    document.addEventListener("visibilitychange", wake);
    return () => { cancelAnimationFrame(frame); clearInterval(redraw); watch.disconnect(); document.removeEventListener("visibilitychange", wake); };
  }, [vertical]);

  return <canvas ref={ref} aria-hidden data-beam className="beam-canvas" />;
}
