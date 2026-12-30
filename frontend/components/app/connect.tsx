"use client";

import { Eye, ShieldCheck } from "lucide-react";
import { useId, useState, type FormEvent } from "react";
import { Button, Dialog } from "@/components/ui";
import { useApp } from "./provider";

export function ConnectForm({ autoFocus, onStarted }: { autoFocus?: boolean; onStarted?: () => void }) {
  const { analyze, status } = useApp();
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = useId();
  const sample = status?.demo_repository;

  async function start(repository: string) {
    if (!repository.trim()) return setError("Enter a repository, for example owner/name.");
    setBusy(true);
    setError(null);
    try {
      await analyze(repository.trim());
      setValue("");
      onStarted?.();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "The repository could not be connected.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form noValidate onSubmit={(event: FormEvent) => { event.preventDefault(); void start(value); }}>
      <label htmlFor={id} className="font-medium">GitHub repository</label>
      <div className="mt-1.5 flex flex-col gap-2 sm:flex-row">
        <input id={id} autoFocus={autoFocus} value={value} onChange={(event) => setValue(event.target.value)} placeholder="owner/name or a github.com link" autoComplete="off" autoCapitalize="off" spellCheck={false} aria-invalid={Boolean(error)} aria-describedby={error ? `${id}-error` : `${id}-help`} className="field" />
        <Button type="submit" tone="primary" busy={busy}>Connect and analyze</Button>
      </div>
      {error ? <p id={`${id}-error`} role="alert" className="mt-2 text-critical">{error}</p> : <p id={`${id}-help`} className="mt-2 text-[13px] text-muted">Public repositories work right away. Private ones need a GitHub sign-in on the server.</p>}
      {sample && (
        <Button small tone="ghost" className="-ml-2.5 mt-2 !text-accent" disabled={busy} onClick={() => void start(sample)}>Use the sample repository ({sample})</Button>
      )}
    </form>
  );
}

export function ReadOnlyNote() {
  const { status } = useApp();
  const writes = status?.github_writes === "enabled_with_approval";
  return (
    <ul className="space-y-2 text-[13px] text-muted">
      <li className="flex gap-2"><Eye aria-hidden className="mt-0.5 h-4 w-4 shrink-0 text-accent" />Analysis only reads from GitHub. It never changes code, issues or pull requests.</li>
      <li className="flex gap-2"><ShieldCheck aria-hidden className="mt-0.5 h-4 w-4 shrink-0 text-accent" />{writes ? `Labels and comments can be posted to ${status?.write_repository} only, and only after you approve each one.` : "Posting to GitHub is turned off on this server."}</li>
    </ul>
  );
}

export function ConnectDialog() {
  const { connecting, setConnecting } = useApp();
  return (
    <Dialog title="Connect a repository" open={connecting} onClose={() => setConnecting(false)}>
      <div className="space-y-5 p-5">
        <ConnectForm autoFocus onStarted={() => setConnecting(false)} />
        <ReadOnlyNote />
      </div>
    </Dialog>
  );
}
