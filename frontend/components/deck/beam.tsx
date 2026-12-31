"use client";

import { useEffect, useRef } from "react";
import type { Beamed, Entry } from "./use-run";

type Props = {
  state: Beamed; surge: number; /** The newest event from HDR. Each new one sends one pulse. */ event: Entry | undefined;
  /** Places on the beam, 0 (RHD) to 1 (HDR): the stage HDR is in, the failing test, the tests that prove the fix, and where a plan-only beam ends. */
  now: number; failing: number; proof: number; end: number;
  /** Commits per day of the clone, oldest first. */ commits: number[];
};

const CYAN = [0, 229, 255], MAGENTA = [255, 43, 214], LIME = [182, 255, 60], RED = [255, 77, 94];
const mix = (a: number[], b: number[], t: number) => a.map((value, index) => value + (b[index] - value) * Math.min(1, Math.max(0, t)));
const css = (color: number[], alpha: number) => `rgba(${color.map(Math.round).join(",")},${alpha.toFixed(3)})`;
const beat = (x: number) => (x < 0.18 ? -0.12 * Math.sin((x / 0.18) * Math.PI) : x < 0.34 ? (x - 0.18) / 0.16 : x < 0.52 ? 1 - ((x - 0.34) / 0.18) * 1.38 : x < 0.68 ? -0.38 + ((x - 0.52) / 0.16) * 0.38 : 0);
const bell = (distance: number, width: number) => Math.exp(-((distance / width) ** 2));
const STOPS = 28;
const REST: Record<Beamed, number> = { idle: 0.1, working: 0.2, failed: 0.2, proven: 0.16, stopped: 0.03, lost: 0 };
/** Dust in the shaft. Golden-angle steps spread it evenly without a random look on each load. */
const DUST = Array.from({ length: 38 }, (_, index) => ({ along: (index * 0.618) % 1, angle: index * 2.4, out: 0.45 + ((index * 0.37) % 1) * 0.6 }));

/**
 * The line between RHD and HDR. Its beats are the repository's commits per day. It moves only when
 * HDR reports an event: a pulse runs to the current stage, and then the beam comes to rest again.
 */
export function Beam(props: Props) {
  const { state, surge, event, now: place, failing, proof, end, commits } = props;
  const ref = useRef<HTMLCanvasElement>(null);
  const live = useRef({ commits, state, place, failing, proof, end, energy: 0.1, fail: 0, proven: 0, cut: 0, limit: end, shift: 0, phase: 0, surgedAt: -1e9, lastSurge: surge, lastEvent: event?.id ?? -1, pulses: [] as { at: number; to: number; up: boolean; colour: number[] }[] });
  useEffect(() => {
    const it = live.current;
    Object.assign(it, { commits, state, place, failing, proof, end });
    if (surge !== it.lastSurge) { it.lastSurge = surge; it.surgedAt = performance.now(); }
    if (event && event.id !== it.lastEvent) {
      it.lastEvent = event.id;
      it.energy = Math.min(1, it.energy + 0.7);
      it.pulses = [...it.pulses.slice(-3), { at: performance.now(), to: event.actor === "RHD" ? 0.08 : place, up: !!event.up, colour: event.tone === "failed" ? RED : [215, 248, 255] }];
    }
  }, [state, surge, event, place, failing, proof, end, commits]);

  useEffect(() => {
    const canvas = ref.current, pen = canvas?.getContext("2d");
    if (!canvas || !pen) return;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0, before = performance.now(), along = 0, across = 0;
    const size = () => {
      const ratio = Math.min(2, devicePixelRatio), box = canvas.getBoundingClientRect();
      canvas.width = Math.max(1, box.width * ratio);
      canvas.height = Math.max(1, box.height * ratio);
      [along, across] = [box.height, box.width];
      // Everything below is drawn along x. This turns it, so that x runs down the shaft.
      pen.setTransform(0, ratio, -ratio, 0, box.width * ratio, 0);
    };
    const draw = (now: number) => {
      if (!along || !across) return;
      const it = live.current, step = Math.min(0.05, Math.max(0, (now - before) / 1000)), ease = still ? 1 : 1 - Math.exp(-step * 3.2);
      before = now;
      it.energy = still ? 0.3 : it.energy + (REST[it.state] - it.energy) * (1 - Math.exp(-step * 1.15));
      it.fail += ((it.state === "failed" ? 1 : 0) - it.fail) * ease;
      it.proven += ((it.state === "proven" ? 1 : 0) - it.proven) * ease;
      it.cut = it.state === "lost" ? Math.min(1, it.cut + (still ? 1 : step / 0.9)) : 0;
      it.limit += (it.end - it.limit) * ease;
      it.shift += still ? 0 : step * it.energy * 2.4;
      it.phase += still ? 0 : step * (0.16 + it.energy * 2);
      const middle = across / 2, radius = across * 0.4, spot = it.proof * along, broken = it.failing * along, days = Math.max(1, it.commits.length), peak = Math.max(1, ...it.commits);
      const since = (now - it.surgedAt) / 1000, front = still ? 1e9 : Math.max(0, since) * along * 0.95, swell = since < 0 || still ? 0 : Math.exp(-since * 1.1) * Math.min(1, since * 6);
      const breath = still ? 1 : 1 + 0.05 * Math.sin(now / 1500);
      it.pulses = still ? [] : it.pulses.filter((pulse) => now - pulse.at < 1700);
      const pulses = it.pulses.map((pulse) => {
        const t = (now - pulse.at) / 1000, go = Math.min(1, t / 1.05), eased = 1 - (1 - go) ** 3, reach = Math.max(0.08, pulse.to);
        return { x: (pulse.up ? 1 - eased : eased * reach) * along, power: Math.min(1, t * 8) * (go < 1 ? 1 : Math.exp(-(t - 1.05) * 5)), colour: pulse.colour };
      });
      const power = (x: number) => {
        const share = x / along;
        return (share > it.limit ? 0.1 + 0.9 * Math.exp(-(share - it.limit) * 26) : 1) * (it.cut ? (share > 1 - it.cut * 1.05 ? 0.07 : 1 - 0.55 * it.cut) : 1) * (it.state === "stopped" ? 0.45 : 1);
      };
      const colours = Array.from({ length: STOPS + 1 }, (_, index) => {
        const x = (index / STOPS) * along;
        let base = mix(CYAN, MAGENTA, (x / along - 0.3) / 0.4);
        base = mix(base, RED, it.fail * bell(x - broken, along * 0.12) * 1.3);
        const reach = it.proven * (Math.abs(x - spot) < front ? 1 : 0) * Math.max(Math.exp(-Math.abs(x - spot) / (along * 0.16)), swell * 1.1), lit = Math.min(1, Math.max(0, (reach - 0.22) / 0.3));
        return { colour: mix(base, LIME, lit * lit * (3 - 2 * lit)), alpha: power(x) * Math.min(1, index / 1.2, (STOPS - index) / 1.2) };
      });
      const gradient = (alpha: number, white = 0) => { const paint = pen.createLinearGradient(0, 0, along, 0); colours.forEach((stop, index) => paint.addColorStop(index / STOPS, css(white ? mix(stop.colour, [255, 255, 255], white) : stop.colour, Math.min(1, alpha * stop.alpha)))); return paint; };

      pen.save();
      pen.setTransform(1, 0, 0, 1, 0, 0);
      pen.clearRect(0, 0, canvas.width, canvas.height);
      pen.restore();
      pen.globalCompositeOperation = "lighter";

      // The shaft: its edges run through the corners of the rings.
      for (const [side, alpha] of [[-0.62, 0.3], [0.62, 0.3], [-0.3, 0.13], [0.3, 0.13]]) { pen.fillStyle = gradient(alpha); pen.fillRect(0, middle + side * radius, along, 1); }
      // Dust turns around the beam. What is behind it is smaller and darker.
      for (const mote of DUST) {
        const angle = mote.angle + it.phase * 0.35, near = (Math.sin(angle) + 1) / 2, x = ((mote.along + it.phase * 0.012 * (0.5 + near)) % 1) * along;
        const colour = colours[Math.round((x / along) * STOPS)];
        pen.fillStyle = css(colour.colour, colour.alpha * (0.16 + near * 0.5));
        pen.beginPath(); pen.arc(x, middle + Math.cos(angle) * radius * mote.out, 0.6 + near * 1.2, 0, 7); pen.fill();
      }

      // A wide soft light, then the strands, then the hot core.
      for (let layer = 1; layer <= 12; layer++) { const width = 3 + (layer / 12) ** 2 * (64 + swell * 120 + it.energy * 30) * breath; pen.fillStyle = gradient((0.075 + swell * 0.05) * (1.12 - layer / 12) * (0.72 + it.energy * 0.5)); pen.fillRect(0, middle - width / 2, along, width); }
      const span = Math.min(radius, 120);
      const height = (x: number, strand: number) => {
        const at = (x / along) * 26 - it.shift + days * 40, day = Math.floor(at) % days, edge = Math.sqrt(Math.max(0, Math.sin((x / along) * Math.PI)));
        const heart = strand > 1 ? 0 : -beat(at - Math.floor(at)) * ((it.commits[day] ?? 0) / peak) * span * (0.2 + 0.6 * it.energy) * (strand ? 0.55 : 1);
        // Two strands wind around the beam, half a turn apart.
        const wind = strand < 2 ? 0 : Math.sin(x * 0.021 - it.phase * 1.6 + (strand - 2) * Math.PI) * span * (0.1 + 0.2 * it.energy);
        const jag = it.fail * bell(x - broken, along * 0.075) * Math.sin(x * 0.9 + it.phase * 6 + strand) * Math.sin(x * 0.37) * span * (0.26 + 0.34 * it.energy);
        const burst = swell * bell(Math.abs(x - spot) - front, along * 0.07) * Math.sin(x * 0.11 + strand) * span * 0.85;
        let kick = 0;
        for (const pulse of pulses) kick += pulse.power * bell(x - pulse.x, along * 0.028) * Math.sin((x - pulse.x) * 0.2 + strand * 1.4) * span * 0.42;
        return (heart + wind + jag + burst + kick) * edge * Math.min(1, power(x) * 1.4);
      };
      for (let strand = 0; strand < 4; strand++) {
        pen.beginPath();
        for (let x = 0; x <= along; x += 2.5) pen.lineTo(x, middle + height(x, strand));
        if (strand < 2) { pen.strokeStyle = gradient(0.12); pen.lineWidth = 9; pen.stroke(); }
        pen.strokeStyle = gradient(strand === 0 ? 0.95 : strand === 1 ? 0.34 : 0.46);
        pen.lineWidth = strand === 0 ? 1.8 : 1.1;
        pen.stroke();
      }
      pen.fillStyle = gradient(0.95, 0.82);
      pen.fillRect(0, middle - 1, along, 2);
      for (const pulse of pulses) {
        if (pulse.power < 0.02) continue;
        const light = pen.createRadialGradient(0, 0, 0, 0, 0, 1);
        for (const [stop, alpha] of [[0, 0.85], [0.18, 0.4], [0.5, 0.1], [1, 0]]) light.addColorStop(stop, css(pulse.colour, alpha * pulse.power * power(pulse.x)));
        pen.save(); pen.translate(pulse.x, middle); pen.scale(along * 0.07, radius * 0.42); pen.fillStyle = light; pen.fillRect(-1, -1, 2, 2); pen.restore();
      }
    };
    const loop = (now: number) => { draw(now); frame = requestAnimationFrame(loop); };
    const wake = () => { cancelAnimationFrame(frame); if (!document.hidden && !still) { before = performance.now(); frame = requestAnimationFrame(loop); } };
    // Resizing clears a canvas, so it is drawn again at once. Otherwise it would blink while the column changes width.
    const watch = new ResizeObserver(() => { size(); draw(performance.now()); });
    watch.observe(canvas);
    size();
    draw(performance.now());
    wake();
    const redraw = still ? setInterval(() => draw(performance.now()), 300) : undefined;
    document.addEventListener("visibilitychange", wake);
    return () => { cancelAnimationFrame(frame); clearInterval(redraw); watch.disconnect(); document.removeEventListener("visibilitychange", wake); };
  }, []);

  return <canvas ref={ref} aria-hidden data-beam className="beam-canvas" />;
}
