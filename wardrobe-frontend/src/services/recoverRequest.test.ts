import { AxiosError, type AxiosResponse } from 'axios';
import { describe, expect, it, vi } from 'vitest';
import { recoverFailedRequest, type RecoverableConfig, type RequestRecoveryDeps } from './recoverRequest';

function requestConfig(url = '/api/costumi/', extra: Partial<RecoverableConfig> = {}): RecoverableConfig {
  return { url, headers: {}, ...extra } as RecoverableConfig;
}

function networkError(url = '/api/costumi/', config = requestConfig(url)): AxiosError {
  config.url = url;
  return new AxiosError('timeout', 'ECONNABORTED', config);
}

function statusError(status: number, url = '/api/costumi/', config = requestConfig(url)): AxiosError {
  config.url = url;
  const response = {
    status,
    data: {},
    statusText: String(status),
    headers: {},
    config,
  } as AxiosResponse;
  return new AxiosError('status', 'ERR_BAD_REQUEST', config, undefined, response);
}

function deps(overrides: Partial<RequestRecoveryDeps> = {}): RequestRecoveryDeps {
  return {
    refreshAccess: vi.fn().mockResolvedValue('new-access'),
    ensureServerAwake: vi.fn().mockResolvedValue(undefined),
    forceLogout: vi.fn(),
    ...overrides,
  };
}

describe('recoverFailedRequest', () => {
  it('waits for the server and retries once when the catalog request times out', async () => {
    const toolkit = deps();
    const error = networkError();
    const config = await recoverFailedRequest(error, toolkit);
    expect(toolkit.ensureServerAwake).toHaveBeenCalledTimes(1);
    expect(toolkit.refreshAccess).not.toHaveBeenCalled();
    expect(toolkit.forceLogout).not.toHaveBeenCalled();
    expect(config._retryWake).toBe(true);
  });

  it('does not wait a second time on the same request', async () => {
    const config = requestConfig('/api/costumi/', { _retryWake: true });
    const toolkit = deps();
    await expect(recoverFailedRequest(networkError('/api/costumi/', config), toolkit)).rejects.toBeInstanceOf(
      AxiosError,
    );
    expect(toolkit.ensureServerAwake).not.toHaveBeenCalled();
  });

  it('keeps the session when the backend never wakes', async () => {
    const error = networkError();
    const toolkit = deps({
      ensureServerAwake: vi.fn().mockRejectedValue(new Error('asleep')),
    });
    await expect(recoverFailedRequest(error, toolkit)).rejects.toBe(error);
    expect(toolkit.forceLogout).not.toHaveBeenCalled();
  });

  it('renews the session when the server answers 401 after waking up', async () => {
    const toolkit = deps();
    const config = await recoverFailedRequest(networkError(), toolkit);
    const renewed = await recoverFailedRequest(statusError(401, '/api/costumi/', config), toolkit);
    expect(toolkit.ensureServerAwake).toHaveBeenCalledTimes(1);
    expect(toolkit.refreshAccess).toHaveBeenCalledTimes(1);
    expect(toolkit.forceLogout).not.toHaveBeenCalled();
    expect(renewed._retryAuth).toBe(true);
    expect(renewed).toBe(config);
  });

  it('logs out when the access token is expired and there is no refresh token', async () => {
    const toolkit = deps({ refreshAccess: vi.fn().mockResolvedValue(null) });
    const error = statusError(401);
    await expect(recoverFailedRequest(error, toolkit)).rejects.toBe(error);
    expect(toolkit.forceLogout).toHaveBeenCalledTimes(1);
  });

  it('wakes the server when the refresh call itself cannot connect', async () => {
    const refreshAccess = vi
      .fn()
      .mockRejectedValueOnce(networkError('/api/token/refresh/'))
      .mockResolvedValueOnce('new-access');
    const toolkit = deps({ refreshAccess });
    const config = await recoverFailedRequest(statusError(401), toolkit);
    expect(toolkit.ensureServerAwake).toHaveBeenCalledTimes(1);
    expect(refreshAccess).toHaveBeenCalledTimes(2);
    expect(toolkit.forceLogout).not.toHaveBeenCalled();
    expect(config._retryAuth).toBe(true);
  });

  it('does not log the user out for a wrong password', async () => {
    const toolkit = deps();
    const error = statusError(401, '/api/login/');
    await expect(recoverFailedRequest(error, toolkit)).rejects.toBe(error);
    expect(toolkit.refreshAccess).not.toHaveBeenCalled();
    expect(toolkit.forceLogout).not.toHaveBeenCalled();
  });

  it('does not recover the health probe, so the wake loop cannot call itself', async () => {
    const toolkit = deps();
    const error = networkError('/api/health/');
    await expect(recoverFailedRequest(error, toolkit)).rejects.toBe(error);
    expect(toolkit.ensureServerAwake).not.toHaveBeenCalled();
  });

  it('leaves an ordinary client error alone', async () => {
    const toolkit = deps();
    const error = statusError(400);
    await expect(recoverFailedRequest(error, toolkit)).rejects.toBe(error);
    expect(toolkit.ensureServerAwake).not.toHaveBeenCalled();
    expect(toolkit.refreshAccess).not.toHaveBeenCalled();
  });
});
