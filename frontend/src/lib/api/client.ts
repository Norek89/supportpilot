/**
 * Minimal fetch wrapper for the SupportPilot API.
 *
 * - Same-origin requests only (`/api/...`), cookies are httpOnly and sent automatically.
 * - Double-submit CSRF: the token from the CSRF cookie is echoed in `X-CSRF-Token`.
 * - On 401 the session is refreshed once (single in-flight refresh) and the call retried.
 */

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const CSRF_COOKIE_NAMES = ["__Host-sp_csrf", "sp_csrf"];
const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

type Scope = "tenant" | "platform";

function readCookie(names: string[]): string | null {
  if (typeof document === "undefined") return null;
  const cookies = document.cookie.split("; ");
  for (const name of names) {
    const match = cookies.find((c) => c.startsWith(`${name}=`));
    if (match) return decodeURIComponent(match.slice(name.length + 1));
  }
  return null;
}

let csrfPromise: Promise<string> | null = null;

async function csrfToken(): Promise<string> {
  const existing = readCookie(CSRF_COOKIE_NAMES);
  if (existing) return existing;
  csrfPromise ??= fetch("/api/v1/auth/csrf", { credentials: "same-origin" })
    .then(async (res) => ((await res.json()) as { csrf_token: string }).csrf_token)
    .finally(() => {
      csrfPromise = null;
    });
  return csrfPromise;
}

const refreshPromises: Partial<Record<Scope, Promise<boolean>>> = {};

function refreshSession(scope: Scope): Promise<boolean> {
  refreshPromises[scope] ??= (async () => {
    try {
      const path = scope === "platform" ? "/api/v1/platform/auth/refresh" : "/api/v1/auth/refresh";
      const res = await rawRequest("POST", path);
      return res.ok;
    } catch {
      return false;
    } finally {
      delete refreshPromises[scope];
    }
  })();
  return refreshPromises[scope];
}

async function rawRequest(method: string, path: string, body?: unknown): Promise<Response> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const isForm = body instanceof FormData;
  // For FormData the browser sets the multipart boundary itself.
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  if (UNSAFE_METHODS.has(method)) headers["X-CSRF-Token"] = await csrfToken();
  return fetch(path, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
  });
}

const NO_REFRESH_PATHS = [
  "/api/v1/auth/login",
  "/api/v1/auth/refresh",
  "/api/v1/platform/auth/login",
  "/api/v1/platform/auth/refresh",
];

export async function apiRequest<T>(
  method: string,
  path: string,
  body?: unknown,
  { scope = "tenant" as Scope } = {},
): Promise<T> {
  let response: Response;
  try {
    response = await rawRequest(method, path, body);
    if (response.status === 401 && !NO_REFRESH_PATHS.includes(path)) {
      if (await refreshSession(scope)) response = await rawRequest(method, path, body);
    }
  } catch {
    throw new ApiError(0, "network", "Network error");
  }

  if (response.status === 204) return undefined as T;
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const error = (data as { error?: { code?: string; message?: string } } | null)?.error;
    throw new ApiError(response.status, error?.code ?? "unknown", error?.message ?? "Error");
  }
  return data as T;
}

export const api = {
  get: <T>(path: string, scope?: Scope) => apiRequest<T>("GET", path, undefined, { scope }),
  post: <T>(path: string, body?: unknown, scope?: Scope) =>
    apiRequest<T>("POST", path, body, { scope }),
  patch: <T>(path: string, body?: unknown, scope?: Scope) =>
    apiRequest<T>("PATCH", path, body, { scope }),
  delete: <T>(path: string, scope?: Scope) => apiRequest<T>("DELETE", path, undefined, { scope }),
  upload: <T>(path: string, form: FormData) => apiRequest<T>("POST", path, form),
};
