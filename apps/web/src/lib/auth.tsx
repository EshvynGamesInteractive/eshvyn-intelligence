import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, post } from "./api";
import { firebaseAuth, firebaseEnabled } from "./firebase";
import {
  createUserWithEmailAndPassword, GoogleAuthProvider, onIdTokenChanged, sendEmailVerification, sendPasswordResetEmail,
  signInWithEmailAndPassword, signInWithPopup, signOut, type User as FbUser,
} from "firebase/auth";

export interface Me { id: number; email: string; name: string; role: string; org_id: number; org_name: string }

interface AuthCtx {
  user: Me | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  /** Firebase mode: the signed-in Firebase account (may be unapproved or unverified), and why the dashboard refused it. */
  firebaseUser: FbUser | null;
  denied: string;
  signInGoogle: () => Promise<void>;
  signUpEmail: (email: string, password: string) => Promise<void>;
  resetPassword: (email: string) => Promise<void>;
  resendVerification: () => Promise<void>;
  register: (email: string, password: string, name: string) => Promise<void>;
  logout: () => Promise<void>;
  isAdmin: boolean;
  /** member or higher: may create/change organization records (viewers are read-only) */
  canWrite: boolean;
}

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [fbUser, setFbUser] = useState<FbUser | null>(null);
  const [fbReady, setFbReady] = useState(!firebaseEnabled);
  const [denied, setDenied] = useState("");
  useEffect(() => {
    const a = firebaseAuth();
    if (!a) return;
    let last: string | null | undefined;
    return onIdTokenChanged(a, (u) => {
      setFbUser(u);
      setFbReady(true);
      if (u?.uid !== last) { last = u?.uid ?? null; setDenied(""); qc.invalidateQueries({ queryKey: ["me"] }); }
    });
  }, [qc]);
  const { data, isLoading } = useQuery({
    queryKey: ["me", fbUser?.uid ?? null],
    enabled: fbReady,
    queryFn: async () => {
      if (firebaseEnabled && !fbUser) return null;
      try {
        return await api<Me>("/auth/me");
      } catch (e) {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) {
          if (firebaseEnabled) setDenied(e.message);
          return null;
        }
        throw e;
      }
    },
    staleTime: 60_000,
    retry: false,
  });

  const value: AuthCtx = {
    user: data ?? null,
    loading: !fbReady || isLoading,
    firebaseUser: fbUser,
    denied,
    isAdmin: !!data && ["admin", "owner"].includes(data.role),
    canWrite: !!data && data.role !== "viewer",
    login: async (email, password) => {
      const a = firebaseAuth();
      if (a) {
        const cred = await signInWithEmailAndPassword(a, email, password);
        await cred.user.reload();  // pick up a just-completed email verification
        await cred.user.getIdToken(true);
        return;
      }
      const me = await post<Me>("/auth/login", { email, password });
      qc.setQueryData(["me", null], me);
    },
    register: async (email, password, name) => {
      const me = await post<Me>("/auth/register", { email, password, name });
      qc.setQueryData(["me", null], me);
    },
    signInGoogle: async () => {
      await signInWithPopup(firebaseAuth()!, new GoogleAuthProvider());
    },
    signUpEmail: async (email, password) => {
      const cred = await createUserWithEmailAndPassword(firebaseAuth()!, email, password);
      await sendEmailVerification(cred.user);
    },
    resetPassword: async (email) => {
      await sendPasswordResetEmail(firebaseAuth()!, email);
    },
    resendVerification: async () => {
      const u = firebaseAuth()?.currentUser;
      if (u) await sendEmailVerification(u);
    },
    logout: async () => {
      const a = firebaseAuth();
      if (a) await signOut(a);
      else await post("/auth/logout");
      qc.clear();
      qc.setQueryData(["me", null], null);
    },
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}
