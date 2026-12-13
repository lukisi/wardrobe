import { createContext, useCallback, useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import api from '../services/api';
import { fetchMe } from '../services/auth';
import type { AuthUser, LoginResponse } from '../types';
import { AUTH_LOGOUT_EVENT, AUTH_TOKEN_KEY, AUTH_USER_KEY } from '../constants/auth';

interface AuthState {
  isAuthenticated: boolean;
  token: string | null;
  user: AuthUser | null;
  canManageCostumi: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  refreshMe: () => Promise<void>;
}

export const AuthContext = createContext<AuthState | undefined>(undefined);

function readStoredUser(): AuthUser | null {
  const raw = localStorage.getItem(AUTH_USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

function persistUser(next: AuthUser | null) {
  if (!next) {
    localStorage.removeItem(AUTH_USER_KEY);
    return;
  }
  localStorage.setItem(AUTH_USER_KEY, JSON.stringify(next));
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(AUTH_TOKEN_KEY));
  const [user, setUser] = useState<AuthUser | null>(() => readStoredUser());

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
    localStorage.removeItem(AUTH_TOKEN_KEY);
    persistUser(null);
  }, []);

  const applyMe = useCallback(async () => {
    const me = await fetchMe();
    const nextUser: AuthUser = {
      id: me.id,
      username: me.username,
      is_staff: me.is_staff,
      is_superuser: me.is_superuser,
      can_manage_costumi: me.can_manage_costumi,
    };
    setUser(nextUser);
    persistUser(nextUser);
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const response = await api.post<LoginResponse>('/api/login/', { username, password });
    const newToken = response.data.access;

    setToken(newToken);
    localStorage.setItem(AUTH_TOKEN_KEY, newToken);

    // Placeholder until /api/me resolves (keeps username visible immediately).
    const provisional: AuthUser = { username, can_manage_costumi: false };
    setUser(provisional);
    persistUser(provisional);

    try {
      const me = await fetchMe();
      const nextUser: AuthUser = {
        id: me.id,
        username: me.username,
        is_staff: me.is_staff,
        is_superuser: me.is_superuser,
        can_manage_costumi: me.can_manage_costumi,
      };
      setUser(nextUser);
      persistUser(nextUser);
    } catch (err) {
      console.error('Errore /api/me dopo login', err);
    }
  }, []);

  const refreshMe = useCallback(async () => {
    if (!localStorage.getItem(AUTH_TOKEN_KEY)) return;
    await applyMe();
  }, [applyMe]);

  useEffect(() => {
    const onForcedLogout = () => logout();
    window.addEventListener(AUTH_LOGOUT_EVENT, onForcedLogout);
    return () => window.removeEventListener(AUTH_LOGOUT_EVENT, onForcedLogout);
  }, [logout]);

  useEffect(() => {
    if (!token) return;
    void applyMe().catch((err: unknown) => {
      console.error('Errore refresh /api/me', err);
    });
  }, [token, applyMe]);

  const value: AuthState = {
    token,
    user,
    isAuthenticated: !!token,
    canManageCostumi: Boolean(user?.can_manage_costumi),
    login,
    logout,
    refreshMe,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
