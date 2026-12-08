import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  api,
  clearTokens,
  getStoredTokens,
  setOnSessionExpired,
  storeTokens,
} from "../api/client";
import type { UserResponse } from "../types/api";

interface AuthContextValue {
  user: UserResponse | null;
  loading: boolean;
  sessionExpired: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, fullName: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [sessionExpired, setSessionExpired] = useState(false);

  useEffect(() => {
    setOnSessionExpired(() => {
      setUser(null);
      setSessionExpired(true);
    });
  }, []);

  useEffect(() => {
    const { accessToken } = getStoredTokens();
    if (!accessToken) {
      setLoading(false);
      return;
    }
    api
      .me()
      .then((u) => setUser(u))
      .catch(() => {
        clearTokens();
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const pair = await api.login(email, password);
    storeTokens(pair.access_token, pair.refresh_token);
    setSessionExpired(false);
    setUser(pair.user);
  }, []);

  const register = useCallback(async (email: string, fullName: string, password: string) => {
    const pair = await api.register(email, fullName, password);
    storeTokens(pair.access_token, pair.refresh_token);
    setSessionExpired(false);
    setUser(pair.user);
  }, []);

  const logout = useCallback(async () => {
    const { refreshToken } = getStoredTokens();
    if (refreshToken) {
      try {
        await api.logout(refreshToken);
      } catch {
        // Ignore network errors on logout
      }
    }
    clearTokens();
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, sessionExpired, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
