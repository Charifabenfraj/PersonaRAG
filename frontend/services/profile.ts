import axios from "axios";

import { api } from "@/services/api";
import type {
  ProfessionalProfilePayload,
  ProfessionalProfilePublic,
} from "@/types/api";

/**
 * Fetch the current user's professional profile for a workspace.
 * Returns `null` when no profile exists yet (backend responds 404).
 */
export async function getProfessionalProfile(
  tenantId: string,
): Promise<ProfessionalProfilePublic | null> {
  try {
    const { data } = await api.get<ProfessionalProfilePublic>(
      `/tenants/${tenantId}/professional-profile`,
    );
    return data;
  } catch (error) {
    if (axios.isAxiosError(error) && error.response?.status === 404) {
      return null;
    }
    throw error;
  }
}

export async function createProfessionalProfile(
  tenantId: string,
  payload: ProfessionalProfilePayload,
): Promise<ProfessionalProfilePublic> {
  const { data } = await api.post<ProfessionalProfilePublic>(
    `/tenants/${tenantId}/professional-profile`,
    payload,
  );
  return data;
}

export async function updateProfessionalProfile(
  tenantId: string,
  payload: ProfessionalProfilePayload,
): Promise<ProfessionalProfilePublic> {
  const { data } = await api.patch<ProfessionalProfilePublic>(
    `/tenants/${tenantId}/professional-profile`,
    payload,
  );
  return data;
}
