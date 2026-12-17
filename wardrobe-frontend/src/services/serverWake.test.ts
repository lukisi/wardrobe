import { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios';
import { describe, expect, it } from 'vitest';
import {
  SERVER_WAKE_DEADLINE_MS,
  SERVER_WAKE_RETRY_MS,
  ServerUnreachableError,
  createServerWakeController,
  isServerUnavailableError,
} from './serverWake';

function config(): InternalAxiosRequestConfig {
  return { url: '/api/costumi/', headers: {} } as InternalAxiosRequestConfig;
}

function withStatus(status: number): AxiosError {
  const cfg = config();
  const response = {
    status,
    data: {},
    statusText: String(status),
    headers: {},
    config: cfg,
  } as AxiosResponse;
  return new AxiosError('status', 'ERR_BAD_REQUEST', cfg, undefined, response);
}

describe('isServerUnavailableError', () => {
  it('treats a timeout, a network failure, and a 5xx as a server that is not up yet', () => {
    const cfg = config();
    expect(isServerUnavailableError(new AxiosError('timeout', 'ECONNABORTED', cfg))).toBe(true);
    expect(isServerUnavailableError(new AxiosError('down', 'ERR_NETWORK', cfg))).toBe(true);
    expect(isServerUnavailableError(withStatus(502))).toBe(true);
    expect(isServerUnavailableError(withStatus(503))).toBe(true);
  });

  it('does not treat 401, 404, or a canceled request as a sleeping server', () => {
    const cfg = config();
    expect(isServerUnavailableError(withStatus(401))).toBe(false);
    expect(isServerUnavailableError(withStatus(404))).toBe(false);
    expect(isServerUnavailableError(new AxiosError('cancel', 'ERR_CANCELED', cfg))).toBe(false);
    expect(isServerUnavailableError(new Error('other'))).toBe(false);
  });
});

describe('createServerWakeController', () => {
  it('keeps the login page budget of about 105 seconds', () => {
    expect(SERVER_WAKE_DEADLINE_MS).toBe(105_000);
    expect(SERVER_WAKE_RETRY_MS).toBe(4_000);
  });

  it('resolves without announcing a wake when the first probe succeeds', async () => {
    const phases: string[] = [];
    const controller = createServerWakeController({
      probe: async () => ({ status: 'ok' }),
      sleep: async () => {},
      now: () => 0,
    });
    controller.subscribe((phase) => phases.push(phase));
    await controller.ensure();
    expect(phases).toEqual(['idle', 'ready']);
  });

  it('shares one probe between concurrent callers', async () => {
    let probes = 0;
    let release: () => void = () => {};
    const controller = createServerWakeController({
      probe: () => {
        probes += 1;
        return new Promise((resolve) => {
          release = () => resolve({ status: 'ok' });
        });
      },
    });
    const first = controller.ensure();
    const second = controller.ensure();
    expect(probes).toBe(1);
    release();
    await Promise.all([first, second]);
    expect(controller.getPhase()).toBe('ready');
  });

  it('retries until the probe succeeds', async () => {
    let clock = 0;
    let attempts = 0;
    const sleeps: number[] = [];
    const phases: string[] = [];
    const controller = createServerWakeController({
      probe: async () => {
        clock += 8_000;
        attempts += 1;
        if (attempts < 3) throw new Error('asleep');
      },
      sleep: async (ms) => {
        sleeps.push(ms);
        clock += ms;
      },
      now: () => clock,
      deadlineMs: 105_000,
      retryMs: 4_000,
    });
    controller.subscribe((phase) => phases.push(phase));
    await controller.ensure();
    expect(attempts).toBe(3);
    expect(sleeps).toEqual([4_000, 4_000]);
    expect(phases).toEqual(['idle', 'waking', 'ready']);
  });

  it('rejects when the server stays down past the deadline', async () => {
    let clock = 0;
    const controller = createServerWakeController({
      probe: async () => {
        clock += 8_000;
        throw new Error('asleep');
      },
      sleep: async (ms) => {
        clock += ms;
      },
      now: () => clock,
      deadlineMs: 20_000,
      retryMs: 4_000,
    });
    await expect(controller.ensure()).rejects.toBeInstanceOf(ServerUnreachableError);
    expect(controller.getPhase()).toBe('unreachable');
  });
});
