function normalizeApiBase(rawBase: string | undefined): string {
  const trimmed = (rawBase || "/api").trim().replace(/\/+$/, "");
  if (!trimmed) return "/api";
  if (trimmed === "/api" || trimmed.endsWith("/api")) return trimmed;
  return `${trimmed}/api`;
}

export const API_BASE = normalizeApiBase(import.meta.env.VITE_API_BASE_URL);

export function getStoredToken(): string | null {
  return localStorage.getItem("sc_access_token");
}

export function setStoredToken(token: string | null) {
  if (token) {
    localStorage.setItem("sc_access_token", token);
  } else {
    localStorage.removeItem("sc_access_token");
  }
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  };

  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const resp = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!resp.ok) {
    let message = `Request failed (${resp.status})`;
    try {
      const errData = await resp.json();
      message = errData.detail || errData.message || message;
    } catch {
      const text = await resp.text();
      if (text) message = text;
    }
    if (resp.status >= 502 && resp.status <= 504) {
      message = "Backend API server is unreachable (port 8000). Start both servers using 'npm run start_all'.";
    }
    throw new ApiError(resp.status, message);
  }

  return (await resp.json()) as T;
}

export async function apiDownload(path: string, filename: string): Promise<void> {
  const token = getStoredToken();
  const headers: Record<string, string> = {};
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const resp = await fetch(`${API_BASE}${path}`, { headers });
  if (!resp.ok) {
    throw new ApiError(resp.status, `Download failed (${resp.status})`);
  }
  const blob = await resp.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
