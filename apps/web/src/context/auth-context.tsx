"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { registerUnauthorizedHandler } from "@/lib/api";
import {
  fetchCurrentUser,
  fetchSession,
  loginUser,
  logoutSession,
  registerUser,
  type AuthStatus,
  type LoginRequest,
  type RegisterRequest,
  type UserPublic,
} from "@/lib/auth";

export interface AuthContextValue {
  status: AuthStatus;
  isLoading: boolean;
  isAuthenticated: boolean;
  isLoggingOut: boolean;
  user: UserPublic | null;
  login: (credentials: LoginRequest) => Promise<UserPublic>;
  register: (payload: RegisterRequest) => Promise<UserPublic>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<UserPublic | null>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [isLoggingOut, setIsLoggingOut] = useState<boolean>(false);
  const [user, setUser] = useState<UserPublic | null>(null);

  const resetLocalSession = useCallback(() => {
    setUser(null);
    setStatus("unauthenticated");
  }, []);

  useEffect(() => {
    return registerUnauthorizedHandler(resetLocalSession);
  }, [resetLocalSession]);

  useEffect(() => {
    let active = true;

    async function restoreSession() {
      try {
        const session = await fetchSession();
        if (!active) {
          return;
        }
        if (session.authenticated && session.user) {
          setIsLoggingOut(false);
          setUser(session.user);
          setStatus("authenticated");
        } else {
          resetLocalSession();
        }
      } catch {
        if (active) {
          resetLocalSession();
        }
      }
    }

    void restoreSession();

    return () => {
      active = false;
    };
  }, [resetLocalSession]);

  const login = useCallback(
    async (credentials: LoginRequest): Promise<UserPublic> => {
      const session = await loginUser(credentials);
      setIsLoggingOut(false);
      setUser(session.user);
      setStatus("authenticated");
      return session.user;
    },
    [],
  );

  const register = useCallback(
    async (payload: RegisterRequest): Promise<UserPublic> => {
      return registerUser(payload);
    },
    [],
  );

  const logout = useCallback(async (): Promise<void> => {
    setIsLoggingOut(true);
    try {
      await logoutSession();
    } catch {
      // Clear local authentication state even if backend revocation fails or is unreachable.
    } finally {
      resetLocalSession();
    }
  }, [resetLocalSession]);

  const refreshUser = useCallback(async (): Promise<UserPublic | null> => {
    try {
      const currentUser = await fetchCurrentUser();
      setIsLoggingOut(false);
      setUser(currentUser);
      setStatus("authenticated");
      return currentUser;
    } catch {
      resetLocalSession();
      return null;
    }
  }, [resetLocalSession]);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      isLoading: status === "loading",
      isAuthenticated: status === "authenticated",
      isLoggingOut,
      user,
      login,
      register,
      logout,
      refreshUser,
    }),
    [isLoggingOut, login, logout, refreshUser, register, status, user],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }
  return context;
}
