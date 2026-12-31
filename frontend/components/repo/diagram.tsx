"use client";

import { Download, ZoomIn, ZoomOut } from "lucide-react";
import { useId, useState } from "react";
import { Button, IconButton } from "@/components/ui";
import { saveFile } from "@/lib/api";
import { count } from "@/lib/format";
import type { Artifact } from "@/lib/types";

/** Draws a module map. Selecting a box highlights what it imports and what imports it. */
export function Diagram({ artifact }: { artifact: Artifact }) {
  const [active, setActive] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);
  const arrow = useId();
  const graph = artifact.graph;
  if (!graph || graph.nodes.length === 0) return <p className="p-5 text-muted">There is nothing to draw for this repository.</p>;
  const nodes = new Map(graph.nodes.map((node) => [node.id, node]));
  const touching = (id: string) => !active || id === active || graph.edges.some((edge) => (edge.source === active && edge.target === id) || (edge.target === active && edge.source === id));
  const left = Math.min(...graph.nodes.map((node) => node.x)) - 60;
  const right = Math.max(...graph.nodes.map((node) => node.x + node.width)) + 60;
  const width = right - left;
  const name = artifact.title.toLowerCase().replace(/\W+/g, "-");
  const selected = active ? nodes.get(active) : undefined;
  const out = graph.edges.filter((edge) => edge.source === active);
  const into = graph.edges.filter((edge) => edge.target === active);

  return (
    <div>
      <div className="flex flex-wrap items-center gap-1 border-b px-3 py-2">
        <p aria-live="polite" className="min-w-0 flex-1 basis-60 px-1 text-[13px] text-muted">{selected ? `${selected.label}: uses ${out.length ? out.map((edge) => nodes.get(edge.target)?.label).join(", ") : "no other box"}; used by ${into.length ? into.map((edge) => nodes.get(edge.source)?.label).join(", ") : "no other box"}.` : `${count(graph.nodes.length, "box", "boxes")}, ${count(graph.edges.length, "connection")}. Select a box to see its connections.`}</p>
        <IconButton icon={ZoomOut} label="Zoom out" disabled={zoom <= 0.5} onClick={() => setZoom(zoom - 0.25)} />
        <IconButton icon={ZoomIn} label="Zoom in" disabled={zoom >= 2} onClick={() => setZoom(zoom + 0.25)} />
        <Button small tone="ghost" icon={Download} onClick={() => saveFile(`${name}.svg`, artifact.svg, "image/svg+xml")}>SVG</Button>
        <Button small tone="ghost" icon={Download} onClick={() => saveFile(`${name}.mmd`, artifact.mermaid, "text/plain")}>Mermaid</Button>
      </div>
      <div className="overflow-auto p-2" style={{ maxHeight: "70vh" }}>
        <svg viewBox={`${left} 0 ${width} ${graph.height}`} style={{ width: `${width * zoom}px`, maxWidth: zoom === 1 ? "100%" : undefined, minWidth: Math.min(width, 560) * Math.min(zoom, 1) }} className="mx-auto block h-auto" role="group" aria-label={`${artifact.title} diagram`}>
          <defs><marker id={arrow} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 8 4 0 8Z" className="fill-muted" /></marker></defs>
          {graph.edges.map((edge) => {
            const from = nodes.get(edge.source);
            const to = nodes.get(edge.target);
            if (!from || !to) return null;
            const down = to.y >= from.y + from.height;
            const up = to.y + to.height <= from.y;
            const x1 = from.x + from.width / 2;
            const x2 = to.x + to.width / 2;
            const y1 = down ? from.y + from.height : up ? from.y : from.y + from.height;
            const y2 = down ? to.y : up ? to.y + to.height : to.y + to.height;
            const bend = down || up ? (y2 - y1) / 2 : 36;
            // An arrow that passes a row swings to the side, so it does not hide behind the boxes there.
            const side = Math.abs(y2 - y1) > 160 ? (x2 > x1 ? 190 : -190) : 0;
            const on = !active || edge.source === active || edge.target === active;
            return <path key={`${edge.source}>${edge.target}`} d={`M${x1} ${y1}C${x1 + side} ${y1 + bend} ${x2 + side} ${down || up ? y2 - bend : y2 + bend} ${x2} ${y2}`} fill="none" markerEnd={`url(#${arrow})`} strokeWidth={Math.min(1 + Math.log2(edge.imports + 1) / 2, 4)} className={active && on ? "stroke-accent" : "stroke-muted"} opacity={on ? 0.75 : 0.12}><title>{`${from.label} imports ${to.label} in ${edge.imports} places`}</title></path>;
          })}
          {graph.nodes.map((node) => (
            <g key={node.id} role="button" tabIndex={0} aria-pressed={active === node.id} aria-label={`${node.label}, ${node.detail}`} opacity={touching(node.id) ? 1 : 0.35} className="cursor-pointer" onClick={() => setActive(active === node.id ? null : node.id)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); setActive(active === node.id ? null : node.id); } }}>
              <rect x={node.x} y={node.y} width={node.width} height={node.height} rx="10" strokeWidth={active === node.id ? 2 : 1} className={active === node.id ? "fill-accent-soft stroke-accent" : "fill-surface stroke-muted"} />
              <text x={node.x + 14} y={node.y + 27} fontSize="14" fontWeight="600" className="fill-ink">{node.label.length > 24 ? `…${node.label.slice(-23)}` : node.label}</text>
              <text x={node.x + 14} y={node.y + 47} fontSize="12" className="fill-muted">{node.detail.length > 30 ? `${node.detail.slice(0, 29)}…` : node.detail}</text>
            </g>
          ))}
        </svg>
      </div>
    </div>
  );
}
