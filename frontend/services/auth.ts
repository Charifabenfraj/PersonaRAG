import { api } from "@/services/api";
import type {
  LoginPayload,
  RegisterPayload,
  TokenResponse,
  UserPublic,
} from "@/types/api";

export async function login(payload: LoginPayload): Promise<TokenResponse> {
  const { data } = await api.post<TokenResponse>("/auth/login", payload);
  return data;
}

export async function register(payload: RegisterPayload): Promise<UserPublic> {
  const { data } = await api.post<UserPublic>("/auth/register", payload);
  return data;
}

export async function fetchMe(token?: string): Promise<UserPublic> {
  const { data } = await api.get<UserPublic>("/auth/me", {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  return data;
}
