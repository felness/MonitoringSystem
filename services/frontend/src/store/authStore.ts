import { create } from "zustand";
import { authApi } from "@/api/auth";
import type {
  LoginData,
  RegisterIndividualData,
  RegisterLegalEntityData,
  User,
} from "@/types";

interface AuthState {
  user: User | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  error: string | null;

  login: (data: LoginData) => Promise<void>;
  registerIndividual: (data: RegisterIndividualData) => Promise<void>;
  registerLegalEntity: (data: RegisterLegalEntityData) => Promise<void>;
  fetchUser: () => Promise<void>;
  logout: () => void;
  clearError: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  isLoading: false,
  isAuthenticated: !!localStorage.getItem("access_token"),
  error: null,

  login: async (data) => {
    set({ isLoading: true, error: null });
    try {
      const res = await authApi.login(data);
      localStorage.setItem("access_token", res.data.access_token);
      localStorage.setItem("refresh_token", res.data.refresh_token);
      const userRes = await authApi.getMe();
      set({ user: userRes.data, isAuthenticated: true, isLoading: false });
    } catch (err: any) {
      const message =
        err.response?.data?.detail || "Ошибка при входе";
      set({ error: message, isLoading: false });
      throw err;
    }
  },

  registerIndividual: async (data) => {
    set({ isLoading: true, error: null });
    try {
      await authApi.registerIndividual(data);
      set({ isLoading: false });
    } catch (err: any) {
      const message =
        err.response?.data?.detail || "Ошибка при регистрации";
      set({ error: message, isLoading: false });
      throw err;
    }
  },

  registerLegalEntity: async (data) => {
    set({ isLoading: true, error: null });
    try {
      await authApi.registerLegalEntity(data);
      set({ isLoading: false });
    } catch (err: any) {
      const message =
        err.response?.data?.detail || "Ошибка при регистрации";
      set({ error: message, isLoading: false });
      throw err;
    }
  },

  fetchUser: async () => {
    set({ isLoading: true });
    try {
      const res = await authApi.getMe();
      set({ user: res.data, isAuthenticated: true, isLoading: false });
    } catch {
      set({ user: null, isAuthenticated: false, isLoading: false });
      localStorage.removeItem("access_token");
      localStorage.removeItem("refresh_token");
    }
  },

  logout: () => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
    set({ user: null, isAuthenticated: false, error: null });
  },

  clearError: () => set({ error: null }),
}));
