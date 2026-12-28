import axios, { AxiosError } from "axios";

import { API_BASE_PATH, STORAGE_KEYS } from "@/lib/constants";
import type { ApiErrorBody } from "@/types/api";

/**
 * Central axios instance. All requests are proxied to the FastAPI backend
 * through the Next.js rewrite configured in next.config.ts.
 */
export const api = axios.create({
  baseURL: API_BASE_PATH,
  timeout: 120_000,
});

api.interceptors.request.use((config) => {
  const raw =
    typeof window !== "undefined"
      ? window.localStorage.getItem(STORAGE_KEYS.auth)
      : null;

  if (raw) {
    try {
      const { access_token } = JSON.parse(raw) as { access_token?: string };
      // Never overwrite a token the caller already attached explicitly
      // (e.g. fetchMe right after login, before storage is updated).
      if (access_token && !config.headers.Authorization) {
        config.headers.Authorization = `Bearer ${access_token}`;
      }
    } catch {
      /* corrupted storage is handled by the auth guard */
    }
  }

  return config;
});

/** Fired when the backend rejects the stored session (401). */
export const SESSION_EXPIRED_EVENT = "personarag:session-expired";

api.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorBody>) => {
    const status = error.response?.status;
    const url = error.config?.url ?? "";
    const isAuthCall = url.includes("/auth/login") || url.includes("/auth/register");

    if (status === 401 && !isAuthCall && typeof window !== "undefined") {
      window.localStorage.removeItem(STORAGE_KEYS.auth);
      window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT));
    }

    return Promise.reject(error);
  },
);

/** Extract a human readable message from a backend error payload. */
export function getApiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;

    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }

    if (Array.isArray(detail)) {
      const joined = detail
        .map((item) =>
          typeof item === "string"
            ? item
            : typeof item?.msg === "string"
              ? item.msg
              : "",
        )
        .filter(Boolean)
        .join(" ");

      if (joined) return joined;
    }

    if (error.code === "ERR_NETWORK") {
      return "Cannot reach the PersonaRAG backend. Check that it is running.";
    }

    if (typeof error.message === "string" && error.message.trim()) {
      return error.message;
    }
  }

  if (error instanceof Error && error.message) {
    return error.message;
  }

  return "Something went wrong. Please try again.";
}
