import { AxiosError } from 'axios';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AUTH_REFRESH_KEY, AUTH_TOKEN_KEY } from '../constants/auth';

const { post } = vi.hoisted(() => ({ post: vi.fn() }));

vi.mock('./http', () => ({
  rawApi: { post },
  API_BASE_URL: 'http://test',
}));

const store = new Map<string, string>();

function installStorage() {
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => (store.has(key) ? store.get(key)! : null),
    setItem: (key: string, value: string) => {
      store.set(key, value);
    },
    removeItem: (key: string) => {
      store.delete(key);
    },
  });
}

describe('refreshAccessToken', () => {
  beforeEach(() => {
    store.clear();
    post.mockReset();
    installStorage();
  });

  it('returns null without calling the server when no refresh token is stored', async () => {
    const { refreshAccessToken } = await import('./tokenRefresh');
    await expect(refreshAccessToken()).resolves.toBeNull();
    expect(post).not.toHaveBeenCalled();
  });

  it('stores the new access token', async () => {
    store.set(AUTH_REFRESH_KEY, 'refresh-1');
    post.mockResolvedValue({ data: { access: 'access-2' } });
    const { refreshAccessToken } = await import('./tokenRefresh');
    await expect(refreshAccessToken()).resolves.toBe('access-2');
    expect(post).toHaveBeenCalledWith('/api/token/refresh/', { refresh: 'refresh-1' });
    expect(store.get(AUTH_TOKEN_KEY)).toBe('access-2');
  });

  it('shares one refresh between parallel 401s', async () => {
    store.set(AUTH_REFRESH_KEY, 'refresh-1');
    let resolvePost: (value: { data: { access: string } }) => void = () => {};
    post.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolvePost = resolve;
        }),
    );
    const { refreshAccessToken } = await import('./tokenRefresh');
    const first = refreshAccessToken();
    const second = refreshAccessToken();
    expect(post).toHaveBeenCalledTimes(1);
    resolvePost({ data: { access: 'access-shared' } });
    await expect(first).resolves.toBe('access-shared');
    await expect(second).resolves.toBe('access-shared');
  });

  it('returns null when the refresh token is rejected', async () => {
    store.set(AUTH_REFRESH_KEY, 'expired-refresh');
    const response = {
      status: 401,
      data: { detail: 'Token is invalid' },
      statusText: 'Unauthorized',
      headers: {},
      config: {},
    };
    post.mockRejectedValue(new AxiosError('unauthorized', 'ERR_BAD_REQUEST', undefined, undefined, response as never));
    const { refreshAccessToken } = await import('./tokenRefresh');
    await expect(refreshAccessToken()).resolves.toBeNull();
    expect(store.has(AUTH_TOKEN_KEY)).toBe(false);
  });

  it('rethrows a network error so the caller can wait for the server', async () => {
    store.set(AUTH_REFRESH_KEY, 'refresh-1');
    const network = new AxiosError('timeout', 'ECONNABORTED');
    post.mockRejectedValue(network);
    const { refreshAccessToken } = await import('./tokenRefresh');
    await expect(refreshAccessToken()).rejects.toBe(network);
  });
});
