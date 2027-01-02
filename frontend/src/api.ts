export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "") ?? "";

/** FastAPI sends a string for its own errors and a list of field problems for invalid input. */
function errorText(detail: unknown): string {
  if (!Array.isArray(detail)) return String(detail);
  return detail
    .map((item: { msg?: string; loc?: Array<string | number> }) => {
      const field = item.loc?.[item.loc.length - 1];
      const message = (item.msg ?? "Invalid value").replace(/^Value error, /, "");
      return typeof field === "string" && !["body", "parameters"].includes(field)
        ? field.replaceAll("_", " ") + ": " + message
        : message;
    })
    .join(". ");
}

function expireSession() {
  localStorage.removeItem("quantx_access_token");
  window.dispatchEvent(new Event("quantx-auth-expired"));
}

export async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const token = localStorage.getItem("quantx_access_token");
  const response = await fetch(API_BASE_URL + path, {
    ...init,
    headers: {
      ...(init?.headers ?? {}),
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
    },
  });
  const payload = await response.json().catch(() => ({}));
  if (response.status === 401) expireSession();
  if (!response.ok) {
    const detail = typeof payload === "object" && payload !== null && "detail" in payload
      ? errorText((payload as { detail: unknown }).detail)
      : "Request failed (" + response.status + ")";
    throw new Error(detail);
  }
  return payload as T;
}

export function postJson<T>(path: string, body: unknown): Promise<T> {
  return requestJson<T>(path, { method: "POST", body: JSON.stringify(body) });
}

export function getJson<T>(path: string): Promise<T> {
  return requestJson<T>(path);
}

/** Save a file the backend generated, using the name it chose. */
export async function downloadFile(path: string): Promise<string> {
  const token = localStorage.getItem("quantx_access_token");
  const response = await fetch(API_BASE_URL + path, { headers: token ? { Authorization: "Bearer " + token } : {} });
  if (response.status === 401) expireSession();
  if (!response.ok) {
    const payload = await response.json().catch(() => ({})) as { detail?: unknown };
    throw new Error(payload.detail ? errorText(payload.detail) : "Download failed (" + response.status + ")");
  }
  const name = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") ?? "")?.[1] ?? "quantx_report";
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
  return name;
}
