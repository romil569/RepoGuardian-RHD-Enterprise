"use client";

import { useEffect, useRef } from "react";

/**
 * The transition. The lines that light up are the real lines of the screen the person is on:
 * current runs out of the button they pressed, along every border in view. If HDR answers, those
 * same lines leave the page and become the beam. If it does not, the current runs back.
 */
export type Act = "charge" | "ignite" | "retreat" | "land";
type Segment = { from: [number, number]; to: [number, number]; distance: number; tint: number };
export type Traced = { segments: Segment[]; far: number };

export const IGNITE_MS = 2500, RETREAT_MS = 950, LAND_MS = 1300;

export function trace(root: Element, origin: { x: number; y: number }): Traced {
  const segments: Segment[] = [], width = innerWidth, height = innerHeight, seen = new Set<string>();
  const add = (x1: number, y1: number, x2: number, y2: number) => {
    const clip = (value: number, end: number) => Math.min(end, Math.max(0, value));
    const [a, b, c, d] = [clip(x1, width), clip(y1, height), clip(x2, width), clip(y2, height)];
    const key = [a, b, c, d].map(Math.round).join();
    if (Math.hypot(c - a, d - b) < 14 || seen.has(key)) return;
    seen.add(key);
    // Each line starts at its end nearest to the button, so that the current always runs outwards.
    const near = Math.hypot(a - origin.x, b - origin.y) <= Math.hypot(c - origin.x, d - origin.y);
    const [from, to] = near ? [[a, b], [c, d]] as [[number, number], [number, number]] : [[c, d], [a, b]] as [[number, number], [number, number]];
    segments.push({ from, to, distance: Math.hypot(from[0] - origin.x, from[1] - origin.y), tint: (a + c) / 2 / width });
  };
  for (const element of root.querySelectorAll<HTMLElement>("*")) {
    if (segments.length > 420) break;
    const box = element.getBoundingClientRect();
    if (box.width < 14 || box.height < 1 || box.bottom < 0 || box.top > height || box.right < 0 || box.left > width) continue;
    const style = getComputedStyle(element);
    if (style.visibility === "hidden" || element.closest("svg")) continue;
    if (parseFloat(style.borderTopWidth)) add(box.left, box.top, box.right, box.top);
    if (parseFloat(style.borderBottomWidth)) add(box.left, box.bottom, box.right, box.bottom);
    if (parseFloat(style.borderLeftWidth)) add(box.left, box.top, box.left, box.bottom);
    if (parseFloat(style.borderRightWidth)) add(box.right, box.top, box.right, box.bottom);
  }
  return { segments, far: Math.max(1, ...segments.map((item) => item.distance + Math.hypot(item.to[0] - item.from[0], item.to[1] - item.from[1]))) };
}

const clamp = (value: number) => Math.min(1, Math.max(0, value));
const smooth = (value: number) => { const t = clamp(value); return t * t * (3 - 2 * t); };
const push = (value: number) => { const t = clamp(value); return t < 0.5 ? 16 * t ** 5 : 1 - (-2 * t + 2) ** 5 / 2; };
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

type Props = { act: Act; traced: Traced; origin: { x: number; y: number }; /** Finds the beam in the deck that waits underneath. */ target: () => DOMRect | undefined; vertical: boolean };

export function Ignition({ act, traced, origin, target, vertical }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const live = useRef({ act, since: 0, reach: 0 });
  useEffect(() => { if (live.current.act !== act) live.current = { ...live.current, act, since: performance.now() }; }, [act]);

  useEffect(() => {
    const canvas = ref.current, pen = canvas?.getContext("2d");
    if (!canvas || !pen) return;
    const ratio = Math.min(2, devicePixelRatio), width = innerWidth, height = innerHeight;
    canvas.width = width * ratio;
    canvas.height = height * ratio;
    pen.scale(ratio, ratio);
    live.current.since = performance.now();
    const { segments, far } = traced;
    let frame = 0;
    const stroke = (line: Segment, from: number, to: number, alpha: number, wide: number, paint: string | CanvasGradient) => {
      const x1 = lerp(line.from[0], line.to[0], from), y1 = lerp(line.from[1], line.to[1], from), x2 = lerp(line.from[0], line.to[0], to), y2 = lerp(line.from[1], line.to[1], to);
      for (const [size, share] of [[wide * 6, 0.1], [wide * 2.6, 0.22], [wide, 1]]) { pen.globalAlpha = Math.min(1, alpha * share); pen.strokeStyle = paint; pen.lineWidth = size; pen.beginPath(); pen.moveTo(x1, y1); pen.lineTo(x2, y2); pen.stroke(); }
      pen.globalAlpha = 1;
    };
    const draw = (now: number) => {
      const it = live.current, time = now - it.since;
      pen.clearRect(0, 0, width, height);
      pen.globalCompositeOperation = "lighter";
      if (it.act === "charge" || it.act === "retreat") {
        // Out along the lines while the check runs, back to the button when it fails.
        if (it.act === "charge") it.reach = Math.max(it.reach, smooth(time / 1500) * far * 1.05);
        const reach = it.act === "charge" ? it.reach : it.reach * (1 - smooth(time / RETREAT_MS));
        const wave = (time / 1700) % 1 * far * 1.25;
        for (const line of segments) {
          const long = Math.hypot(line.to[0] - line.from[0], line.to[1] - line.from[1]), done = clamp((reach - line.distance) / long);
          if (!done) continue;
          const head = Math.exp(-(((reach - line.distance - long * done) / 120) ** 2)), ripple = it.act === "charge" ? Math.exp(-(((wave - line.distance) / 90) ** 2)) : 0;
          stroke(line, 0, done, 0.3 + 0.6 * head + 0.5 * ripple, 1, "rgb(0 229 255)");
        }
        const glow = pen.createRadialGradient(origin.x, origin.y, 0, origin.x, origin.y, 130);
        const heat = it.act === "charge" ? 0.24 + 0.08 * Math.sin(time / 420) : 0.24 * (1 - smooth(time / RETREAT_MS));
        glow.addColorStop(0, `rgba(0,229,255,${heat})`);
        glow.addColorStop(1, "rgba(0,229,255,0)");
        pen.fillStyle = glow;
        pen.fillRect(origin.x - 130, origin.y - 130, 260, 260);
      } else {
        const box = target(), forward = it.act === "ignite";
        const middle = box ? { x: box.left + box.width / 2, y: box.top + box.height / 2 } : { x: width / 2, y: height / 2 };
        const start = vertical ? box?.top ?? 0 : box?.left ?? 0, size = vertical ? box?.height ?? height : box?.width ?? width;
        // The colour of a line is decided by where it is: cyan towards RHD, magenta towards HDR.
        const turn = forward ? smooth((time - 250) / 700) : 1 - smooth((time - LAND_MS * 0.3) / (LAND_MS * 0.4));
        const wash = vertical ? pen.createLinearGradient(0, start, 0, start + size) : pen.createLinearGradient(start, 0, start + size, 0);
        const towards = (r: number, g: number, b: number) => `rgb(${lerp(0, r, turn)} ${lerp(229, g, turn)} ${lerp(255, b, turn)})`;
        wash.addColorStop(0.3, "rgb(0 229 255)"); wash.addColorStop(0.5, towards(190, 190, 255)); wash.addColorStop(0.7, towards(255, 43, 214));
        for (const line of segments) {
          const wait = (line.distance / far) * 0.26;
          const go = forward ? push((time / 1150 - wait) / 0.74) : 1 - push((time / LAND_MS - wait * 0.6) / 0.72);
          const fade = forward ? 1 - smooth((time - 1500) / 500) : smooth(time / 160) * (1 - smooth((time - LAND_MS * 0.66) / (LAND_MS * 0.34)));
          if (fade <= 0) continue;
          const place = (point: [number, number]): [number, number] => {
            const share = vertical ? point[1] / height : point[0] / width, spread = lerp(share, 0.5 + (share - 0.5) * 0.3, Math.sin(clamp(go) * Math.PI));
            return vertical ? [lerp(point[0], middle.x, go), lerp(point[1], start + spread * size, go)] : [lerp(point[0], start + spread * size, go), lerp(point[1], middle.y, go)];
          };
          stroke({ ...line, from: place(line.from), to: place(line.to) }, 0, 1, fade * (0.35 + 0.4 * go) * (go > 0.98 ? 0.3 : 1), 1 + go * 0.6, wash);
        }
        // The beam: born in the middle, then it runs out to RHD and HDR.
        const born = forward ? smooth((time - 780) / 380) * (1 - smooth((time - 2050) / 420)) : 1 - smooth(time / 420), open = forward ? push((time - 850) / 900) : 1;
        if (born > 0) {
          const half = (size / 2) * lerp(0.16, 1, open), paint = vertical ? pen.createLinearGradient(0, middle.y - half, 0, middle.y + half) : pen.createLinearGradient(middle.x - half, 0, middle.x + half, 0);
          for (const [at, colour] of [[0, "0,229,255,0"], [0.06, "0,229,255,1"], [0.36, "120,235,255,1"], [0.5, "255,255,255,1"], [0.64, "255,140,235,1"], [0.94, "255,43,214,1"], [1, "255,43,214,0"]] as const) paint.addColorStop(at, `rgba(${colour})`);
          const bloom = 1 + 1.3 * Math.exp(-(((time - 1250) / 330) ** 2));
          pen.globalAlpha = born;
          pen.fillStyle = paint;
          if (vertical) pen.fillRect(middle.x - 1.5, middle.y - half, 3, half * 2); else pen.fillRect(middle.x - half, middle.y - 1.5, half * 2, 3);
          // Soft light around it: three ellipses, so that there is no hard edge.
          for (const [at, reach, thick, hue] of [[-0.5, 0.72, 62, "0,229,255"], [0.5, 0.72, 62, "255,43,214"], [0, 0.5, 34, "225,235,255"]] as const) {
            pen.save();
            pen.translate(middle.x + (vertical ? 0 : at * half), middle.y + (vertical ? at * half : 0));
            pen.scale(vertical ? thick * bloom : half * reach, vertical ? half * reach : thick * bloom);
            const light = pen.createRadialGradient(0, 0, 0, 0, 0, 1);
            for (const [stop, alpha] of [[0, 0.5], [0.25, 0.27], [0.55, 0.08], [1, 0]]) light.addColorStop(stop, `rgba(${hue},${alpha})`);
            pen.fillStyle = light;
            pen.fillRect(-1, -1, 2, 2);
            pen.restore();
          }
          pen.globalAlpha = 1;
        }
      }
      frame = requestAnimationFrame(draw);
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [origin, target, traced, vertical]);

  return <canvas ref={ref} aria-hidden className="ignition-lines" />;
}
