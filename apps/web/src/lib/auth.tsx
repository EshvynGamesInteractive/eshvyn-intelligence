import { createContext, useContext, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, post } from "./api";

export interface Me { id: number; email: string; name: string; role: string; org_id: number; org_name: string }

interface AuthCtx {
  user: Me | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, name: string) => Promise<void>;
  logout: () => Promise<void>;
  isAdmin: boolean;
}

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      try {
        return await api<Me>("/auth/me");
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
    staleTime: 60_000,
    retry: false,
  });

  const value: AuthCtx = {
    user: data ?? null,
    loading: isLoading,
    isAdmin: !!data && ["admin", "owner"].includes(data.role),
    login: async (email, password) => {
      const me = await post<Me>("/auth/login", { email, password });
      qc.setQueryData(["me"], me);
    },
    register: async (email, password, name) => {
      const me = await post<Me>("/auth/register", { email, password, name });
      qc.setQueryData(["me"], me);
    },
    logout: async () => {
      await post("/auth/logout");
      qc.clear();
      qc.setQueryData(["me"], null);
    },
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}
