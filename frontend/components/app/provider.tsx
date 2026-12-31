"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, ApiError } from "@/lib/api";
import type { Conversation, Job, Notice, Repo, Status } from "@/lib/types";
import { useApi } from "@/lib/use-api";

type Theme = "light" | "dark" | "system";
type ActiveJob = Job & { id: string; name: string };

type AppState = {
  repositories: Repo[] | undefined;
  repository: Repo | undefined;
  selectRepository: (id: number) => void;
  repositoriesError: ApiError | undefined;
  refresh: () => void;
  status: Status | undefined;
  conversations: Conversation[];
  refreshConversations: () => void;
  notices: Notice[];
  job: ActiveJob | null;
  dismissJob: () => void;
  analyze: (repository: string) => Promise<void>;
  connecting: boolean;
  setConnecting: (open: boolean) => void;
  theme: Theme;
  setTheme: (theme: Theme) => void;
  /** Changes when an analysis finishes, so that pages load the new data. */
  version: number;
};

const Context = createContext<AppState | null>(null);

export function useApp(): AppState {
  const value = useContext(Context);
  if (!value) throw new Error("useApp needs AppProvider");
  return value;
}

export function applyTheme(theme: Theme) {
  const dark = theme === "dark" || (theme === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [version, setVersion] = useState(0);
  const repos = useApi<Repo[]>("/api/repositories");
  const status = useApi<Status>("/api/system/status");
  const history = useApi<{ conversations: Conversation[] }>("/api/v5/conversations?limit=100");
  const notices = useApi<{ items: Notice[] }>("/api/v5/notifications");
  const [selected, setSelected] = useState<number | null>(null);
  const [job, setJob] = useState<ActiveJob | null>(null);
  const [connecting, setConnecting] = useState(false);
  const [theme, setThemeState] = useState<Theme>("system");

  useEffect(() => {
    // Read after mount, because the server cannot know what this browser stored.
     
    setThemeState((localStorage.getItem("rg-theme") as Theme | null) ?? "system");
    setSelected(Number(localStorage.getItem("rg-repository")) || null);
  }, []);

  useEffect(() => {
    if (theme !== "system") return;
    const query = matchMedia("(prefers-color-scheme: dark)");
    const update = () => applyTheme("system");
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, [theme]);

  const setTheme = useCallback((next: Theme) => {
    localStorage.setItem("rg-theme", next);
    setThemeState(next);
    applyTheme(next);
  }, []);

  const selectRepository = useCallback((id: number) => {
    localStorage.setItem("rg-repository", String(id));
    setSelected(id);
  }, []);

  const { reload: reloadRepos } = repos;
  const { reload: reloadNotices } = notices;
  const { reload: reloadHistory } = history;
  const { reload: reloadStatus } = status;
  const refresh = useCallback(() => {
    reloadRepos();
    reloadNotices();
    reloadHistory();
    reloadStatus();
    setVersion((value) => value + 1);
  }, [reloadHistory, reloadNotices, reloadRepos, reloadStatus]);

  const analyze = useCallback(
    async (repository: string) => {
      const started = await api<{ job_id: string; repository: Repo }>("/api/v5/repositories/analyze", { method: "POST", body: { repository } });
      setJob({ id: started.job_id, name: started.repository.full_name, status: "QUEUED", stages: [], progress: 0, error: null });
      selectRepository(started.repository.id);
      reloadRepos();
    },
    [reloadRepos, selectRepository]
  );

  const jobId = job && (job.status === "QUEUED" || job.status === "RUNNING") ? job.id : null;
  useEffect(() => {
    if (!jobId) return;
    let stopped = false;
    let failures = 0;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const next = await api<Job>(`/api/v5/jobs/${jobId}`);
        if (stopped) return;
        failures = 0;
        setJob((current) => (current?.id === jobId ? { ...current, ...next, id: jobId } : current));
        if (next.status === "COMPLETED" || next.status === "FAILED") return refresh();
      } catch (error) {
        if (stopped) return;
        failures += 1;
        if (failures >= 5 || (error instanceof ApiError && error.status === 404)) {
          setJob((current) => (current?.id === jobId ? { ...current, status: "FAILED", error: error instanceof Error ? error.message : "Lost contact with the server." } : current));
          return;
        }
      }
      timer = setTimeout(poll, 900 * (failures + 1));
    };
    void poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [jobId, refresh]);

  // Follow an analysis that was already running when the page opened.
  const running = notices.data?.items.find((item) => item.kind === "running");
  useEffect(() => {
    if (!running || job) return;
    const id = new URL(running.href, location.origin).searchParams.get("job");
     
    if (id) setJob({ id, name: running.repository ?? "", status: "RUNNING", stages: [], progress: 0, error: null });
  }, [running, job]);

  const value = useMemo<AppState>(() => {
    const repositories = repos.data;
    return {
      repositories,
      repository: repositories?.find((item) => item.id === selected) ?? repositories?.[0],
      selectRepository,
      repositoriesError: repos.error,
      refresh,
      status: status.data,
      conversations: history.data?.conversations ?? [],
      refreshConversations: reloadHistory,
      notices: notices.data?.items ?? [],
      job,
      dismissJob: () => setJob(null),
      analyze,
      connecting,
      setConnecting,
      theme,
      setTheme,
      version
    };
  }, [repos.data, repos.error, selected, selectRepository, refresh, status.data, history.data, reloadHistory, notices.data, job, analyze, connecting, theme, setTheme, version]);

  return <Context.Provider value={value}>{children}</Context.Provider>;
}
