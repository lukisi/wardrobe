import { createContext, useCallback, useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import api, { removeStoredSession } from '../services/api';
import { fetchMe, meToAuthUser } from '../services/auth';
import { ensureServerAwake } from '../services/serverWake';
import type { AuthUser, LoginResponse } from '../types';
import { AUTH_LOGOUT_EVENT, AUTH_REFRESH_KEY, AUTH_TOKEN_KEY, AUTH_USER_KEY } from '../constants/auth';

interface AuthState {
  isAuthenticated: boolean;
  token: string | null;
  user: AuthUser | null;
  canManageCostumi: boolean;
  canManageUsers: boolean;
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
    removeStoredSession();
  }, []);

  const applyMe = useCallback(async () => {
    const me = await fetchMe();
    const nextUser = meToAuthUser(me);
    setUser(nextUser);
    persistUser(nextUser);
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const response = await api.post<LoginResponse>('/api/login/', { username, password });
    const newToken = response.data.access;

    setToken(newToken);
    localStorage.setItem(AUTH_TOKEN_KEY, newToken);
    if (response.data.refresh) {
      localStorage.setItem(AUTH_REFRESH_KEY, response.data.refresh);
    }

    // Placeholder until /api/me resolves (keeps username visible immediately).
    const provisional: AuthUser = {
      username,
      can_manage_costumi: false,
      can_manage_users: false,
    };
    setUser(provisional);
    persistUser(provisional);

    try {
      const me = await fetchMe();
      const nextUser = meToAuthUser(me);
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
    // Parte subito: se Render dorme, il banner di avvio compare senza aspettare il timeout da 10s.
    void ensureServerAwake().catch(() => {
      // Le pagine che caricano i dati mostrano l'errore se il backend non si sveglia.
    });
    void applyMe().catch((err: unknown) => {
      console.error('Errore refresh /api/me', err);
    });
  }, [token, applyMe]);

  const value: AuthState = {
    token,
    user,
    isAuthenticated: !!token,
    canManageCostumi: Boolean(user?.can_manage_costumi),
    canManageUsers: Boolean(user?.can_manage_users),
    login,
    logout,
    refreshMe,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
