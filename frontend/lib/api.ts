// Same-origin API client. Session cookie + CSRF header; no tokens in localStorage (spec §10.1).

export class ApiError extends Error {
  constructor(message: string, public status: number, public code: string, public retryable = false) {
    super(message);
  }
}

function csrfToken() {
  return document.cookie.split("; ").find((v) => v.startsWith("csrftoken="))?.slice(10);
}

type Options = {method?: "GET" | "POST" | "PATCH"; body?: unknown; idempotencyKey?: string; signal?: AbortSignal};

export async function api<T>(path: string, {method = "GET", body, idempotencyKey, signal}: Options = {}): Promise<T> {
  const headers = new Headers({Accept: "application/json"});
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  if (method !== "GET") {
    const token = csrfToken();
    if (token) headers.set("X-CSRFToken", token);
    if (!isForm) headers.set("Content-Type", "application/json");
    if (idempotencyKey) headers.set("Idempotency-Key", idempotencyKey);
  }
  let response: Response;
  try {
    response = await fetch(`/api/v1/${path}`, {
      method, headers, cache: "no-store", credentials: "same-origin", signal,
      body: isForm ? (body as FormData) : body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    throw new ApiError("Cannot reach OpsSentinel. Check your connection and retry.", 0, "OFFLINE", true);
  }
  let data: Record<string, unknown> = {};
  try {
    data = await response.json();
  } catch {
    if (!response.ok) throw new ApiError("The server returned an unexpected response.", response.status, "BAD_RESPONSE", true);
  }
  if (response.status === 401 && typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
    window.location.assign(`/login?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);  // session expired
  }
  if (!response.ok) {
    throw new ApiError(String(data.message ?? "Request failed."), response.status, String(data.code ?? "ERROR"),
                       Boolean(data.retryable));
  }
  return data as T;
}

export function newKey() {
  return typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;
}

export function errorMessage(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 404) return "This record is unavailable or outside your access.";
    if (error.status === 403) return error.message === "Insufficient access." ? "Your role does not allow this action." : error.message;
    return error.message;
  }
  return error instanceof Error ? error.message : "Something went wrong.";
}
