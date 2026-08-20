"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  fetchSessionUser,
  loginApi,
  logoutApi,
  signupApi,
} from "@/lib/api/client";
import type { AuthResult, SessionUser, UserRole } from "@/types/user";

interface AuthContextValue {
  user: SessionUser | null;
  isAuthenticated: boolean;
  role: UserRole | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<AuthResult>;
  signup: (name: string, email: string, password: string) => Promise<AuthResult>;
  logout: () => Promise<void>;
  refreshSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<SessionUser | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshSession = useCallback(async () => {
    const sessionUser = await fetchSessionUser();
    setUser(sessionUser);
  }, []);

  useEffect(() => {
    refreshSession().finally(() => setLoading(false));
  }, [refreshSession]);

  const login = useCallback(
    async (email: string, password: string): Promise<AuthResult> => {
      const result = await loginApi(email, password);

      if (result.success) {
        await refreshSession();
      }

      return result;
    },
    [refreshSession],
  );

  const signup = useCallback(
    async (name: string, email: string, password: string): Promise<AuthResult> => {
      const result = await signupApi(name, email, password);

      if (result.success) {
        await refreshSession();
      }

      return result;
    },
    [refreshSession],
  );

  const logout = useCallback(async () => {
    await logoutApi();
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({
      user,
      isAuthenticated: Boolean(user),
      role: user?.role ?? null,
      loading,
      login,
      signup,
      logout,
      refreshSession,
    }),
    [user, loading, login, signup, logout, refreshSession],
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
