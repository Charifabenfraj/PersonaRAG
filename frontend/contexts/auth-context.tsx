"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { SESSION_EXPIRED_EVENT } from "@/services/api";
import * as authService from "@/services/auth";
import { STORAGE_KEYS } from "@/lib/constants";
import type {
  LoginPayload,
  RegisterPayload,
  TokenResponse,
  UserPublic,
} from "@/types/api";

type AuthStatus = "loading" | "authenticated" | "unauthenticated";

interface StoredSession {
  access_token: string;
  user: UserPublic;
}

interface AuthContextValue {
  status: AuthStatus;
  user: UserPublic | null;
  login: (payload: LoginPayload) => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function readSession(): StoredSession | null {
  if (typeof window === "undefined") return null;

  const raw = window.localStorage.getItem(STORAGE_KEYS.auth);
  if (!raw) return null;

  try {
    const parsed = JSON.parse(raw) as Partial<StoredSession>;
    if (!parsed.access_token || !parsed.user) return null;
    return parsed as StoredSession;
  } catch {
    window.localStorage.removeItem(STORAGE_KEYS.auth);
    return null;
  }
}

function writeSession(session: StoredSession): void {
  window.localStorage.setItem(STORAGE_KEYS.auth, JSON.stringify(session));
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<UserPublic | null>(null);
  const sessionRef = useRef<StoredSession | null>(null);

  const clearSession = useCallback(() => {
    sessionRef.current = null;
    window.localStorage.removeItem(STORAGE_KEYS.auth);
    setUser(null);
    setStatus("unauthenticated");
  }, []);

  useEffect(() => {
    const stored = readSession();

    if (!stored) {
      setStatus("unauthenticated");
      return;
    }

    sessionRef.current = stored;
    setUser(stored.user);

    let cancelled = false;

    authService
      .fetchMe()
      .then((me) => {
        if (cancelled) return;
        const next = { access_token: stored.access_token, user: me };
        sessionRef.current = next;
        writeSession(next);
        setUser(me);
        setStatus("authenticated");
      })
      .catch(() => {
        if (cancelled) return;
        // fetchMe already triggered the 401 cleanup interceptor when needed.
        clearSession();
      });

    const onExpired = () => clearSession();
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);

    return () => {
      cancelled = true;
      window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
    };
  }, [clearSession]);

  const login = useCallback(async (payload: LoginPayload) => {
    const tokenResponse: TokenResponse = await authService.login(payload);
    // Pass the fresh token explicitly: it is not in localStorage yet, so the
    // axios interceptor cannot attach it to /auth/me.
    const me = await authService.fetchMe(tokenResponse.access_token);
    const session: StoredSession = {
      access_token: tokenResponse.access_token,
      user: me,
    };
    sessionRef.current = session;
    writeSession(session);
    setUser(me);
    setStatus("authenticated");
  }, []);

  const register = useCallback(
    async (payload: RegisterPayload) => {
      await authService.register(payload);
      await login({ email: payload.email, password: payload.password });
    },
    [login],
  );

  const logout = useCallback(() => {
    clearSession();
    window.localStorage.removeItem(STORAGE_KEYS.tenant);
  }, [clearSession]);

  const value = useMemo(
    () => ({ status, user, login, register, logout }),
    [status, user, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
