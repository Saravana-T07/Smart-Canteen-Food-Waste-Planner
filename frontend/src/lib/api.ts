const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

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

function formatErrorDetail(detail: unknown, fallback: string): string {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object") {
          const rec = item as { loc?: unknown[]; msg?: string };
          const field = Array.isArray(rec.loc)
            ? rec.loc.filter((p) => p !== "body").join(".")
            : "";
          return field ? `${field}: ${rec.msg || "Invalid value"}` : rec.msg || "Invalid input";
        }
        return String(item);
      })
      .join("; ");
  }
  return fallback;
}

async function extractErrorMessage(resp: Response, fallback: string): Promise<string> {
  if (resp.status >= 502 && resp.status <= 504) {
    return "Backend API server is unreachable (port 8000). Start both servers using 'npm run start_all'.";
  }
  try {
    const errData = await resp.json();
    if (errData && typeof errData === "object") {
      if ("detail" in errData) {
        return formatErrorDetail((errData as { detail: unknown }).detail, fallback);
      }
      if ("message" in errData && typeof (errData as { message: unknown }).message === "string") {
        return (errData as { message: string }).message;
      }
    }
  } catch {
    try {
      const text = await resp.text();
      if (text) return text;
    } catch {
      // ignore body read error
    }
  }
  return fallback;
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

  let resp: Response;
  try {
    resp = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new ApiError(
      0,
      "Cannot connect to backend API server. Verify the backend is running (e.g., 'npm run start_all')."
    );
  }

  if (!resp.ok) {
    if (resp.status === 401 && !path.startsWith("/auth/login")) {
      setStoredToken(null);
      window.dispatchEvent(new Event("sc-auth-expired"));
    }
    const message = await extractErrorMessage(resp, `Request failed (${resp.status})`);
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

  let resp: Response;
  try {
    resp = await fetch(`${API_BASE}${path}`, { headers });
  } catch {
    throw new ApiError(
      0,
      "Cannot connect to backend API server to download file."
    );
  }

  if (!resp.ok) {
    if (resp.status === 401) {
      setStoredToken(null);
      window.dispatchEvent(new Event("sc-auth-expired"));
    }
    const message = await extractErrorMessage(resp, `Download failed (${resp.status})`);
    throw new ApiError(resp.status, message);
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
