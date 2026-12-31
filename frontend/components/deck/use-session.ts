"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { HdrSession } from "@/lib/types";

const QUICK = 600, SLOW = 4000;

/** Follows the HDR session of one repository. Everything shown comes from the server; nothing is guessed here. */
export function useSession(repositoryId: number) {
  const path = `/api/repositories/${repositoryId}/hdr/session`;
  const [session, setSession] = useState<HdrSession | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  /** The app's own server stopped answering, or it no longer knows this session. */
  const [gone, setGone] = useState<string | null>(null);
  const missed = useRef(0), order = useRef(0), known = useRef(false);
  const take = useCallback((view: HdrSession | null) => { missed.current = 0; known.current = !!view; setSession(view); }, []);

  const load = useCallback(async () => {
    const mine = ++order.current;
    try {
      const view = await api<HdrSession | null>(path);
      if (mine !== order.current) return;
      if (!view && known.current) setGone("RepoGuardian was started again, so the connection to HDR is gone.");
      else take(view);
    } catch {
      if (mine === order.current && known.current && ++missed.current >= 3) setGone("RepoGuardian's server stopped answering.");
    }
  }, [path, take]);

  useEffect(() => { const first = setTimeout(() => void load(), 0); return () => clearTimeout(first); }, [load]);
  const phase = session?.phase;
  useEffect(() => {
    if (!phase || phase === "refused" || gone) return;
    const timer = setInterval(() => void load(), phase === "connecting" || phase === "sorting" || phase === "working" ? QUICK : SLOW);
    return () => clearInterval(timer);
  }, [phase, gone, load]);

  const send = useCallback(async (action: string, body?: unknown) => {
    setBusy(true);
    setError(null);
    order.current++; // an older answer must not replace the newer one
    try { take(await api<HdrSession>(action ? `${path}/${action}` : path, { method: "POST", body })); return true; } catch (problem) {
      setError(problem instanceof ApiError ? problem.message : "That did not work.");
      return false;
    } finally { setBusy(false); }
  }, [path, take]);
  const disconnect = useCallback(async () => { order.current++; known.current = false; try { await api(path, { method: "DELETE" }); } catch { /* the server is gone, and the session with it */ } order.current++; setSession(null); setGone(null); setError(null); }, [path]);
  const forget = useCallback(() => { order.current++; known.current = false; setSession(null); setGone(null); }, []);
  return { session, error, busy, gone, send, disconnect, forget };
}
