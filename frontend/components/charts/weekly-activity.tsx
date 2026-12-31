"use client";

import { useState } from "react";
import { count, day } from "@/lib/format";
import type { Health } from "@/lib/types";

const SERIES = [
  { key: "opened", label: "Opened", color: "var(--series-1)" },
  { key: "closed", label: "Closed", color: "var(--series-2)" }
] as const;
const HEIGHT = 140;

/** Issues opened and closed per week. Hover, focus or the table give the exact numbers. */
export function WeeklyActivity({ weeks }: { weeks: Health["history"]["weekly"] }) {
  const [active, setActive] = useState<number | null>(null);
  const peak = Math.max(1, ...weeks.flatMap((week) => [week.opened, week.closed]));
  const top = peak <= 4 ? peak : Math.ceil(peak / 4) * 4;
  const shown = active === null ? null : weeks[active];
  const opened = weeks.reduce((sum, week) => sum + week.opened, 0);
  const closed = weeks.reduce((sum, week) => sum + week.closed, 0);
  const short = (value: string) => new Date(`${value}T00:00:00`).toLocaleDateString("en", { day: "numeric", month: "short" });

  return (
    <figure className="px-4 pb-4 sm:px-5">
      <div className="flex min-h-6 flex-wrap items-center justify-between gap-2 text-[13px]">
        <ul className="flex gap-4">{SERIES.map((series) => <li key={series.key} className="flex items-center gap-1.5 text-muted"><span aria-hidden className="h-2.5 w-2.5 rounded-sm" style={{ background: series.color }} />{series.label}</li>)}</ul>
        <p aria-live="polite" className="w-full tabular-nums text-muted sm:w-auto">{shown ? `Week of ${day(shown.week_start)}: ${shown.opened} opened, ${shown.closed} closed` : `12 weeks: ${opened} opened, ${closed} closed`}</p>
      </div>
      <div className="mt-3 flex gap-2">
        <div aria-hidden className="flex w-6 flex-col justify-between text-right text-xs tabular-nums text-muted" style={{ height: HEIGHT }}><span className="-mt-2">{top}</span><span className="-mb-2">0</span></div>
        <div className="relative min-w-0 flex-1">
          <div aria-hidden className="absolute inset-x-0 top-0 border-t" />
          <div role="group" aria-label={`Issues per week. ${count(opened, "issue")} opened and ${closed} closed in 12 weeks.`} className="relative flex border-b border-muted/50" style={{ height: HEIGHT }} onMouseLeave={() => setActive(null)}>
            {weeks.map((week, index) => (
              <button key={week.week_start} type="button" aria-label={`Week of ${day(week.week_start)}: ${week.opened} opened, ${week.closed} closed`} onMouseEnter={() => setActive(index)} onFocus={() => setActive(index)} onBlur={() => setActive(null)} className="flex h-full flex-1 cursor-default items-end justify-center gap-0.5 rounded-t hover:bg-sunken focus-visible:bg-sunken">
                {SERIES.map((series) => <span key={series.key} className="w-[34%] max-w-3 rounded-t" style={{ height: `${(100 * week[series.key]) / top}%`, background: series.color }} />)}
              </button>
            ))}
          </div>
          <div aria-hidden className="mt-1 flex justify-between text-xs text-muted"><span>{short(weeks[0].week_start)}</span><span>{short(weeks[weeks.length - 1].week_start)}</span></div>
        </div>
      </div>
      <details className="mt-2 text-[13px]">
        <summary className="cursor-pointer text-muted hover:text-ink">Show as a table</summary>
        <table className="mt-2 w-full tabular-nums"><thead><tr className="text-left text-muted"><th className="font-medium">Week of</th><th className="text-right font-medium">Opened</th><th className="text-right font-medium">Closed</th></tr></thead>
          <tbody>{weeks.map((week) => <tr key={week.week_start} className="border-t"><td className="py-1">{day(week.week_start)}</td><td className="text-right">{week.opened}</td><td className="text-right">{week.closed}</td></tr>)}</tbody></table>
      </details>
    </figure>
  );
}
