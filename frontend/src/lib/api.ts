import { useAuthStore } from "@/stores/authStore";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const send = (token: string | null) => {
    const headers = new Headers(options.headers || {});
    if (token) headers.set("Authorization", `Bearer ${token}`);
    else headers.delete("Authorization");
    if (!(options.body instanceof FormData) && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
    return fetch(path, { cache: "no-store", ...options, headers });
  };
  let res: Response;
  try {
    res = await send(useAuthStore.getState().accessToken);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    useAuthStore.setState({ sessionError: "Connection interrupted. Check your network and retry; your session has not been cleared." });
    throw new ApiError(0, "Could not reach AfterClass. Check your connection and try again.");
  }
  const originalToken = useAuthStore.getState().accessToken;
  if (res.status === 401 && originalToken) {
    const recovery = await useAuthStore.getState().recoverSession();
    if (recovery === "restored") {
      try {
        res = await send(useAuthStore.getState().accessToken);
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") throw error;
        useAuthStore.setState({ sessionError: "Connection interrupted. Your signed-in session is being kept while AfterClass reconnects." });
        throw new ApiError(0, "Could not reach AfterClass. Check your connection and try again.");
      }
      if (res.status === 401) await useAuthStore.getState().logout();
    } else if (recovery === "unavailable") {
      throw new ApiError(0, "Couldn't confirm your session because AfterClass is unreachable. Reconnect and retry.");
    }
  }
  if (res.ok) useAuthStore.setState({ sessionError: null });
  if (res.status === 204) {
    return undefined as T;
  }
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    const detail = data?.detail;
    const message = typeof detail === "string"
      ? detail
      : Array.isArray(detail) ? detail.map(({ msg }) => msg).filter(Boolean).join(" ") : "";
    throw new ApiError(res.status, message || "Request failed");
  }
  return data as T;
}
