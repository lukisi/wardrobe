import { AUTH_REFRESH_KEY, AUTH_TOKEN_KEY } from '../constants/auth';
import { rawApi } from './http';
import { isServerUnavailableError } from './serverWake';

type RefreshResponse = {
  access: string;
  refresh?: string;
};

let inFlight: Promise<string | null> | null = null;

async function requestNewAccess(): Promise<string | null> {
  const refresh = localStorage.getItem(AUTH_REFRESH_KEY);
  if (!refresh) return null;

  try {
    const { data } = await rawApi.post<RefreshResponse>('/api/token/refresh/', { refresh });
    if (!data?.access) return null;
    localStorage.setItem(AUTH_TOKEN_KEY, data.access);
    if (data.refresh) localStorage.setItem(AUTH_REFRESH_KEY, data.refresh);
    return data.access;
  } catch (err) {
    if (isServerUnavailableError(err)) throw err;
    return null;
  }
}

/** Un solo refresh anche se più chiamate ricevono 401 insieme. */
export function refreshAccessToken(): Promise<string | null> {
  if (!inFlight) {
    inFlight = requestNewAccess().finally(() => {
      inFlight = null;
    });
  }
  return inFlight;
}
