import { isAxiosError, type InternalAxiosRequestConfig } from 'axios';
import { isServerUnavailableError } from './serverWake';

export type RecoverableConfig = InternalAxiosRequestConfig & {
  _retryAuth?: boolean;
  _retryWake?: boolean;
};

const SKIP_RECOVERY = ['/api/login/', '/api/token/refresh/', '/api/health/'];

export function skipsSessionRecovery(url: string | undefined): boolean {
  if (!url) return false;
  return SKIP_RECOVERY.some((part) => url.includes(part));
}

export type RequestRecoveryDeps = {
  /** Deve salvare il nuovo access token prima di risolvere, così il retry lo userà. */
  refreshAccess: () => Promise<string | null>;
  ensureServerAwake: () => Promise<void>;
  forceLogout: () => void;
};

/**
 * Recupera una chiamata fallita senza buttare l'utente fuori a vuoto.
 * Il backend su Render spesso non risponde per decine di secondi: quel caso non è un 401,
 * e un 401 successivo si risolve rinnovando il refresh token.
 */
export async function recoverFailedRequest(
  error: unknown,
  deps: RequestRecoveryDeps,
): Promise<RecoverableConfig> {
  if (!isAxiosError(error) || !error.config) {
    throw error;
  }

  const config = error.config as RecoverableConfig;
  if (skipsSessionRecovery(config.url)) {
    throw error;
  }

  if (error.response?.status === 401) {
    if (config._retryAuth) {
      deps.forceLogout();
      throw error;
    }

    let access: string | null;
    try {
      access = await deps.refreshAccess();
    } catch (refreshErr) {
      if (!isServerUnavailableError(refreshErr)) throw refreshErr;
      try {
        await deps.ensureServerAwake();
      } catch {
        throw error;
      }
      try {
        access = await deps.refreshAccess();
      } catch {
        throw error;
      }
    }

    if (!access) {
      deps.forceLogout();
      throw error;
    }

    config._retryAuth = true;
    return config;
  }

  if (isServerUnavailableError(error) && !config._retryWake) {
    try {
      await deps.ensureServerAwake();
    } catch {
      throw error;
    }
    config._retryWake = true;
    return config;
  }

  throw error;
}
