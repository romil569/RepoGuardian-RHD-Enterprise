"use client";

import { AlertTriangle, CheckCircle2, ExternalLink, HelpCircle, Loader2, OctagonAlert, X, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import type { ApiError } from "@/lib/api";
import { safeUrl, words } from "@/lib/format";

export const cx = (...names: (string | false | null | undefined)[]) => names.filter(Boolean).join(" ");

const BUTTONS = {
  primary: "bg-accent text-accent-on hover:opacity-90",
  secondary: "border bg-surface text-ink hover:bg-sunken",
  ghost: "text-muted hover:bg-sunken hover:text-ink",
  danger: "border border-critical/40 text-critical hover:bg-critical-soft"
};

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & { tone?: keyof typeof BUTTONS; icon?: LucideIcon; busy?: boolean; small?: boolean };

export function buttonClass(tone: keyof typeof BUTTONS = "secondary", small = false) {
  return cx("inline-flex shrink-0 items-center justify-center gap-2 rounded-lg font-medium transition disabled:cursor-not-allowed disabled:opacity-50", small ? "h-8 px-2.5 text-[13px]" : "h-10 px-4", BUTTONS[tone]);
}

export function Button({ tone = "secondary", icon: Icon, busy, small, className, children, disabled, ...rest }: ButtonProps) {
  return (
    <button type="button" className={cx(buttonClass(tone, small), className)} disabled={disabled || busy} {...rest}>
      {busy ? <Loader2 aria-hidden className="h-4 w-4 animate-spin" /> : Icon && <Icon aria-hidden className="h-4 w-4" />}
      {children}
    </button>
  );
}

export function IconButton({ icon: Icon, label, className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { icon: LucideIcon; label: string }) {
  return (
    <button type="button" aria-label={label} title={label} className={cx("inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-muted transition hover:bg-sunken hover:text-ink disabled:opacity-40", className)} {...rest}>
      <Icon aria-hidden className="h-[18px] w-[18px]" />
    </button>
  );
}

const TONES = {
  critical: "bg-critical-soft text-critical",
  high: "bg-high-soft text-high",
  good: "bg-good-soft text-good",
  info: "bg-info-soft text-info",
  neutral: "bg-sunken text-muted"
};
export type Tone = keyof typeof TONES;

const TONE_BY_CODE: Record<string, Tone> = {
  CRITICAL: "critical", URGENT_REVIEW: "critical", BLOCKER: "critical", FAILED: "critical", AT_RISK: "critical", HIGH_ATTENTION: "critical", HIGH_SECURITY_SIGNAL: "critical",
  HIGH: "high", ATTENTION: "high", WATCH: "high", MAINTAINER_REVIEW: "high", POSSIBLE_DUPLICATE: "high", NEEDS_INFORMATION: "high", PENDING: "high", POLICY_BLOCKED: "high",
  OK: "good", HEALTHY: "good", READY: "good", EXECUTED: "good", COMPLETED: "good", OPEN: "good", WORKING: "good",
  MERGED: "info", MEDIUM: "info", APPROVED: "info", RUNNING: "info"
};

export function Badge({ code, tone, children }: { code?: string; tone?: Tone; children?: ReactNode }) {
  return <span className={cx("inline-flex items-center whitespace-nowrap rounded-md px-1.5 py-0.5 text-xs font-medium", TONES[tone ?? TONE_BY_CODE[code ?? ""] ?? "neutral"])}>{children ?? words(code)}</span>;
}

export function Card({ title, action, children, className, id }: { title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; id?: string }) {
  const heading = useId();
  return (
    <section id={id} aria-labelledby={title ? heading : undefined} className={cx("card min-w-0", className)}>
      {title && (
        <header className="flex min-h-12 flex-wrap items-center justify-between gap-2 px-4 pt-3 sm:px-5">
          <h2 id={heading} className="text-[15px]">{title}</h2>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div className="min-w-0 max-w-2xl">
        <h1 className="text-2xl">{title}</h1>
        {description && <p className="mt-1 text-muted">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  );
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-12 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="mt-1 max-w-md text-muted">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Failure({ error, retry }: { error: ApiError | string; retry?: () => void }) {
  const message = typeof error === "string" ? error : error.message;
  const locked = typeof error !== "string" && error.code === "ACCESS_TOKEN_REQUIRED";
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-xl border border-critical/30 bg-critical-soft px-4 py-3 text-critical">
      <OctagonAlert aria-hidden className="h-5 w-5 shrink-0" />
      <p className="min-w-0 flex-1 basis-60">{message}</p>
      {locked && <Link href="/settings#access" className={buttonClass("secondary", true)}>Enter the token</Link>}
      {retry && !locked && <Button small onClick={retry}>Try again</Button>}
    </div>
  );
}

export function Loading({ rows = 4 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Loading" className="space-y-3 p-5">
      {Array.from({ length: rows }, (_, index) => <div key={index} className="h-4 animate-pulse rounded bg-sunken" style={{ width: `${92 - (index % 3) * 18}%` }} />)}
    </div>
  );
}

export function Outside({ href, children, className }: { href: string | null | undefined; children: ReactNode; className?: string }) {
  const url = safeUrl(href);
  if (!url) return <span className={className}>{children}</span>;
  return (
    <a href={url} target="_blank" rel="noreferrer noopener" className={cx("inline-flex items-baseline gap-1 text-accent hover:underline", className)}>
      <span className="min-w-0">{children}</span>
      <ExternalLink aria-hidden className="h-3 w-3 shrink-0 self-center" />
      <span className="sr-only">(opens in a new tab)</span>
    </a>
  );
}

const STATE_ICONS: Record<string, [LucideIcon, string]> = {
  OK: [CheckCircle2, "text-good"],
  ATTENTION: [AlertTriangle, "text-high"],
  BLOCKER: [OctagonAlert, "text-critical"],
  UNKNOWN: [HelpCircle, "text-muted"]
};

export function StateIcon({ state }: { state: string }) {
  const [Icon, color] = STATE_ICONS[state] ?? STATE_ICONS.UNKNOWN;
  return <Icon role="img" aria-label={state === "OK" ? "Passed" : words(state)} className={cx("h-5 w-5 shrink-0", color)} />;
}

/** A modal on the browser's own dialog element, which handles focus trapping and Escape. */
export function Dialog({ title, open, onClose, children, side }: { title: string; open: boolean; onClose: () => void; children: ReactNode; side?: "left" | "right" }) {
  const ref = useRef<HTMLDialogElement>(null);
  const heading = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      aria-labelledby={heading}
      onClose={onClose}
      onClick={(event) => event.target === ref.current && ref.current?.close()}
      className={cx(
        "border bg-surface p-0 text-ink shadow-pop backdrop:bg-black/50",
        side ? "m-0 h-dvh max-h-none w-[min(100vw,30rem)] max-w-none" : "m-auto w-[min(calc(100vw-2rem),32rem)] rounded-2xl",
        side === "right" && "ml-auto border-y-0 border-r-0",
        side === "left" && "w-[min(85vw,18rem)] border-y-0 border-l-0"
      )}
    >
      {open && (
        <div className="flex max-h-[inherit] min-h-0 flex-col">
          <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b bg-surface px-5 py-3">
            <h2 id={heading} className="min-w-0 text-base">{title}</h2>
            <IconButton icon={X} label="Close" onClick={() => ref.current?.close()} />
          </header>
          <div className="min-h-0 flex-1 overflow-y-auto">{children}</div>
        </div>
      )}
    </dialog>
  );
}

export function Segments<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: { value: T; label: string }[]; onChange: (value: T) => void }) {
  return (
    <div role="group" aria-label={label} className="inline-flex max-w-full overflow-x-auto rounded-lg bg-sunken p-0.5">
      {options.map((option) => (
        <button key={option.value} type="button" aria-pressed={value === option.value} onClick={() => onChange(option.value)} className={cx("h-8 whitespace-nowrap rounded-md px-3 text-[13px] font-medium", value === option.value ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-ink")}>
          {option.label}
        </button>
      ))}
    </div>
  );
}

export function RefLink({ item }: { item: { source_type: string; github_number: number | null; title: string; source_url: string | null } }) {
  const prefix = item.source_type === "PULL_REQUEST" ? "PR " : "";
  return <Outside href={item.source_url}>{item.github_number ? `${prefix}#${item.github_number} ` : ""}{item.title}</Outside>;
}
