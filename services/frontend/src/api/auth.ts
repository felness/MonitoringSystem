import api from "./client";
import type {
  LoginData,
  RegisterIndividualData,
  RegisterLegalEntityData,
  TokenResponse,
  UpdateProfileData,
  User,
} from "@/types";

export const authApi = {
  registerIndividual: (data: RegisterIndividualData) =>
    api.post<User>("/auth/register/individual", data),

  registerLegalEntity: (data: RegisterLegalEntityData) =>
    api.post<User>("/auth/register/legal-entity", data),

  login: (data: LoginData) =>
    api.post<TokenResponse>("/auth/login", data),

  refresh: (refreshToken: string) =>
    api.post<TokenResponse>("/auth/refresh", { refresh_token: refreshToken }),

  getMe: () =>
    api.get<User>("/auth/me"),

  updateProfile: (data: UpdateProfileData) =>
    api.patch<User>("/auth/me", data),
};
