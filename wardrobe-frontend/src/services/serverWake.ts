import { isAxiosError } from 'axios';
import { checkHealth } from './health';

/** Stesso budget della pagina di login: il piano gratuito di Render può metterci ~un minuto. */
export const SERVER_WAKE_RETRY_MS = 4000;
export const SERVER_WAKE_DEADLINE_MS = 105_000;
export const SERVER_WAKE_PROBE_TIMEOUT_MS = 8000;

export const SERVER_WAKE_MESSAGE = 'Il server si sta avviando, può volerci circa un minuto…';
export const SERVER_UNREACHABLE_MESSAGE = 'Il server non risponde, riprova più tardi';

export type ServerWakePhase = 'idle' | 'waking' | 'ready' | 'unreachable';

export class ServerUnreachableError extends Error {
  constructor() {
    super('server-unreachable');
    this.name = 'ServerUnreachableError';
  }
}

type WakeListener = (phase: ServerWakePhase) => void;

export type ServerWakeController = {
  ensure: () => Promise<void>;
  subscribe: (listener: WakeListener) => () => void;
  getPhase: () => ServerWakePhase;
};

/**
 * Timeout, rete assente, oppure 5xx (Render risponde 502/503 mentre il processo si avvia).
 * Un 401 non passa di qui: è una risposta del backend già sveglio.
 */
export function isServerUnavailableError(err: unknown): boolean {
  if (!isAxiosError(err)) return false;
  if (err.code === 'ERR_CANCELED') return false;
  if (!err.response) return true;
  return err.response.status >= 500;
}

export function createServerWakeController(options: {
  probe: () => Promise<unknown>;
  sleep?: (ms: number) => Promise<void>;
  now?: () => number;
  deadlineMs?: number;
  retryMs?: number;
}): ServerWakeController {
  const sleep = options.sleep ?? ((ms: number) => new Promise((resolve) => setTimeout(resolve, ms)));
  const now = options.now ?? (() => Date.now());
  const deadlineMs = options.deadlineMs ?? SERVER_WAKE_DEADLINE_MS;
  const retryMs = options.retryMs ?? SERVER_WAKE_RETRY_MS;

  let phase: ServerWakePhase = 'idle';
  let inFlight: Promise<void> | null = null;
  const listeners = new Set<WakeListener>();

  const setPhase = (next: ServerWakePhase) => {
    if (phase === next) return;
    phase = next;
    for (const listener of listeners) listener(next);
  };

  const ensure = () => {
    if (inFlight) return inFlight;
    const startedAt = now();
    inFlight = (async () => {
      for (;;) {
        try {
          await options.probe();
          setPhase('ready');
          return;
        } catch {
          setPhase('waking');
          if (now() - startedAt >= deadlineMs) {
            setPhase('unreachable');
            throw new ServerUnreachableError();
          }
          await sleep(retryMs);
        }
      }
    })().finally(() => {
      inFlight = null;
    });
    return inFlight;
  };

  return {
    ensure,
    subscribe(listener) {
      listeners.add(listener);
      listener(phase);
      return () => listeners.delete(listener);
    },
    getPhase: () => phase,
  };
}

const serverWake = createServerWakeController({
  probe: () => checkHealth(SERVER_WAKE_PROBE_TIMEOUT_MS),
});

export function ensureServerAwake(): Promise<void> {
  return serverWake.ensure();
}

export function subscribeServerWake(listener: WakeListener): () => void {
  return serverWake.subscribe(listener);
}
