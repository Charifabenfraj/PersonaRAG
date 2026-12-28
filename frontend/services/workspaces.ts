import { api } from "@/services/api";
import type { MembershipPublic, TenantPublic, WorkspaceSummary } from "@/types/api";

export async function listWorkspaces(): Promise<WorkspaceSummary[]> {
  const { data } = await api.get<WorkspaceSummary[]>("/tenants");
  return data;
}

export async function createWorkspace(name: string, description?: string): Promise<TenantPublic> {
  const { data } = await api.post<TenantPublic>("/tenants", {
    name,
    ...(description ? { description } : {}),
  });
  return data;
}

export async function getWorkspace(tenantId: string): Promise<TenantPublic> {
  const { data } = await api.get<TenantPublic>(`/tenants/${tenantId}`);
  return data;
}

export async function listMembers(tenantId: string): Promise<MembershipPublic[]> {
  const { data } = await api.get<MembershipPublic[]>(`/tenants/${tenantId}/members`);
  return data;
}
