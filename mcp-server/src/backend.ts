import { apiBaseUrl, mcpToken } from "./catalog.js";

export async function callRepoGuardian(path: string, init?: RequestInit): Promise<unknown> {
  const headers = new Headers(init?.headers);
  headers.set("Content-Type", "application/json");
  headers.set("X-RepoGuardian-Client", "repoguardian-mcp");
  if (mcpToken) headers.set("Authorization", `Bearer ${mcpToken}`);
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, { ...init, headers, signal: AbortSignal.timeout(120_000) });
  } catch (error) {
    if (error instanceof DOMException && error.name === "TimeoutError") throw new Error("The RepoGuardian API did not answer within two minutes.");
    throw new Error(`The RepoGuardian API at ${apiBaseUrl} is not answering. Start it, then try again.`);
  }
  const text = await response.text();
  let payload: unknown;
  try {
    payload = text ? JSON.parse(text) : {};
  } catch {
    throw new Error(`The RepoGuardian API answered ${response.status} without JSON. Check REPOGUARDIAN_API_URL.`);
  }
  if (response.status === 401) throw new Error("The RepoGuardian API needs an access token. Set REPOGUARDIAN_MCP_TOKEN to its API_ACCESS_TOKEN.");
  if (!response.ok) {
    const detail = (payload as { detail?: unknown }).detail ?? payload;
    throw new Error(`RepoGuardian API ${response.status}: ${(typeof detail === "string" ? detail : JSON.stringify(detail)).slice(0, 500)}`);
  }
  return payload;
}

export async function executeRhdTool(tool: string, payload: Record<string, unknown>): Promise<unknown> {
  return callRepoGuardian("/api/platform/tools/execute", { method: "POST", body: JSON.stringify({ tool, payload }) });
}

export async function listRepositories(): Promise<Record<string, unknown>[]> {
  return (await callRepoGuardian("/api/repositories")) as Record<string, unknown>[];
}

export async function repositoryByName(fullName: string): Promise<Record<string, unknown> | undefined> {
  return (await listRepositories()).find((repo) => String(repo.full_name).toLowerCase() === fullName.toLowerCase());
}
