export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

const CLIENT_KEY = "rg-client";
const TOKEN_KEY = "rg-access-token";

export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly code?: string) {
    super(message);
  }
}

/** A random id made by this browser. It separates visitors on a shared server. It is not a login. */
function clientId(): string {
  let id = localStorage.getItem(CLIENT_KEY);
  if (!id) {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    id = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
    localStorage.setItem(CLIENT_KEY, id);
  }
  return id;
}

/** The server's own access token, kept for this tab only. Never a GitHub or AI provider key. */
export const accessToken = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (value: string) => (value ? sessionStorage.setItem(TOKEN_KEY, value) : sessionStorage.removeItem(TOKEN_KEY))
};

type Options = { method?: "GET" | "POST" | "PATCH" | "DELETE"; body?: unknown; signal?: AbortSignal };

async function request(path: string, { method = "GET", body, signal }: Options = {}): Promise<Response> {
  const headers: Record<string, string> = { "X-RepoGuardian-Client": clientId() };
  const token = accessToken.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { method, headers, signal, cache: "no-store", body: body === undefined ? undefined : JSON.stringify(body) });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(`The RepoGuardian API at ${API_BASE_URL} is not answering. Start it, then try again.`, 0, "OFFLINE");
  }
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as { detail?: unknown; code?: string } | null;
    const detail = typeof payload?.detail === "string" ? payload.detail : Array.isArray(payload?.detail) ? "Some of the values are not valid." : `The server answered with status ${response.status}.`;
    throw new ApiError(detail, response.status, payload?.code);
  }
  return response;
}

export async function api<T>(path: string, options?: Options): Promise<T> {
  const response = await request(path, options);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export function saveFile(name: string, content: string | Blob, type = "text/markdown") {
  const url = URL.createObjectURL(content instanceof Blob ? content : new Blob([content], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function downloadFrom(path: string, fallbackName: string) {
  const response = await request(path);
  const name = /filename="([^"]+)"/.exec(response.headers.get("content-disposition") ?? "")?.[1] ?? fallbackName;
  saveFile(name, await response.blob());
}
