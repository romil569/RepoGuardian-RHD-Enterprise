"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "./api";

type State<T> = { path: string | null; data?: T; error?: ApiError };

/** Loads a path. A new `revision` loads it again and keeps showing the last data meanwhile. Pass null to wait. */
export function useApi<T>(path: string | null, revision = 0) {
  const [state, setState] = useState<State<T>>({ path: null });
  const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion((value) => value + 1), []);

  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    api<T>(path, { signal: controller.signal })
      .then((data) => setState({ path, data }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setState((last) => ({ path, data: last.path === path ? last.data : undefined, error: error instanceof ApiError ? error : new ApiError("Something went wrong.", 0) }));
      });
    return () => controller.abort();
  }, [path, version, revision]);

  const current = state.path === path;
  return { data: current ? state.data : undefined, error: current ? state.error : undefined, loading: Boolean(path) && !current, reload };
}
