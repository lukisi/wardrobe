import axios, { type AxiosInstance, type InternalAxiosRequestConfig } from 'axios';
import { AUTH_LOGOUT_EVENT, AUTH_REFRESH_KEY, AUTH_TOKEN_KEY, AUTH_USER_KEY } from '../constants/auth';
import { API_BASE_URL } from './http';
import { recoverFailedRequest } from './recoverRequest';
import { ensureServerAwake } from './serverWake';
import { refreshAccessToken } from './tokenRefresh';

const api: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 10000,
});

export function removeStoredSession() {
  localStorage.removeItem(AUTH_TOKEN_KEY);
  localStorage.removeItem(AUTH_REFRESH_KEY);
  localStorage.removeItem(AUTH_USER_KEY);
}

export function clearStoredSession() {
  removeStoredSession();
  window.dispatchEvent(new Event(AUTH_LOGOUT_EVENT));
}

api.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    const token = localStorage.getItem(AUTH_TOKEN_KEY);

    if (token) {
      config.headers = config.headers ?? {};
      config.headers.Authorization = `Bearer ${token}`;
    }

    // Lascia che il browser imposti il boundary multipart.
    if (typeof FormData !== 'undefined' && config.data instanceof FormData) {
      if (config.headers && 'Content-Type' in config.headers) {
        delete config.headers['Content-Type'];
      }
    }

    return config;
  },
  (error) => Promise.reject(error),
);

api.interceptors.response.use(
  (response) => response,
  async (error: unknown) => {
    try {
      const config = await recoverFailedRequest(error, {
        refreshAccess: refreshAccessToken,
        ensureServerAwake,
        forceLogout: clearStoredSession,
      });
      return api(config);
    } catch (err) {
      return Promise.reject(err);
    }
  },
);

export default api;
