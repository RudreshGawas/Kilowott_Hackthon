"use client";

import { createContext, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";

interface AuthContextType {
  token: string | null;
  userEmail: string | null;
  loading: boolean;
  login: (tokenValue: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within an AuthProvider");
  return context;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(null);
  const [userEmail, setUserEmail] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let mounted = true;
    async function init() {
      try {
        const stored =
          typeof localStorage !== "undefined"
            ? localStorage.getItem("relateiq_token")
            : null;
        if (stored) {
          setToken(stored);
          try {
            const user = await api.me(stored);
            if (mounted) setUserEmail(user.email);
          } catch {
            if (mounted) setToken(null);
          }
        }
      } finally {
        if (mounted) setLoading(false);
      }
    }
    init();
    return () => {
      mounted = false;
    };
  }, []);

  async function login(tokenValue: string) {
    setToken(tokenValue);
    localStorage.setItem("relateiq_token", tokenValue);
    try {
      const user = await api.me(tokenValue);
      setUserEmail(user.email);
    } catch {
      setUserEmail(null);
    }
  }

  function logout() {
    setToken(null);
    setUserEmail(null);
    localStorage.removeItem("relateiq_token");
  }

  return (
    <AuthContext.Provider value={{ token, userEmail, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}
