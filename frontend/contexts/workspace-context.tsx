"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import * as workspacesService from "@/services/workspaces";
import { getApiErrorMessage } from "@/services/api";
import { STORAGE_KEYS } from "@/lib/constants";
import type { TenantPublic, WorkspaceSummary } from "@/types/api";

type WorkspaceStatus = "loading" | "ready" | "error";

interface WorkspaceContextValue {
  status: WorkspaceStatus;
  workspaces: WorkspaceSummary[];
  current: WorkspaceSummary | null;
  error: string | null;
  headerTitle: string;
  setHeaderTitle: (title: string) => void;
  selectWorkspace: (tenantId: string) => void;
  refresh: () => Promise<void>;
  createWorkspace: (name: string) => Promise<TenantPublic>;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

function readStoredTenantId(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(STORAGE_KEYS.tenant);
}

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<WorkspaceStatus>("loading");
  const [workspaces, setWorkspaces] = useState<WorkspaceSummary[]>([]);
  const [current, setCurrent] = useState<WorkspaceSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [headerTitle, setHeaderTitle] = useState<string>("");

  const applyWorkspaces = useCallback((list: WorkspaceSummary[]) => {
    setWorkspaces(list);

    const storedId = readStoredTenantId();
    const selected =
      list.find((workspace) => workspace.tenant_id === storedId) ?? list[0] ?? null;

    setCurrent(selected);

    if (selected) {
      window.localStorage.setItem(STORAGE_KEYS.tenant, selected.tenant_id);
    } else {
      window.localStorage.removeItem(STORAGE_KEYS.tenant);
    }
  }, []);

  const refresh = useCallback(async () => {
    try {
      const list = await workspacesService.listWorkspaces();
      applyWorkspaces(list);
      setError(null);
      setStatus("ready");
    } catch (err) {
      setError(getApiErrorMessage(err));
      setStatus("error");
    }
  }, [applyWorkspaces]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const selectWorkspace = useCallback(
    (tenantId: string) => {
      const match = workspaces.find((w) => w.tenant_id === tenantId);
      if (!match) return;
      window.localStorage.setItem(STORAGE_KEYS.tenant, tenantId);
      setCurrent(match);
    },
    [workspaces],
  );

  const createWorkspace = useCallback(
    async (name: string) => {
      const tenant = await workspacesService.createWorkspace(name);
      await refresh();
      window.localStorage.setItem(STORAGE_KEYS.tenant, tenant.id);
      return tenant;
    },
    [refresh],
  );

  const value = useMemo(
    () => ({
      status,
      workspaces,
      current,
      error,
      headerTitle,
      setHeaderTitle,
      selectWorkspace,
      refresh,
      createWorkspace,
    }),
    [
      status,
      workspaces,
      current,
      error,
      headerTitle,
      selectWorkspace,
      refresh,
      createWorkspace,
    ],
  );

  return (
    <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>
  );
}

export function useWorkspace(): WorkspaceContextValue {
  const context = useContext(WorkspaceContext);
  if (!context) {
    throw new Error("useWorkspace must be used within a WorkspaceProvider");
  }
  return context;
}
