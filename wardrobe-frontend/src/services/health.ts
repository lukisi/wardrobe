import { rawApi } from './http';

export type HealthResponse = {
  status: string;
  deployed_at?: string;
  commit?: string;
};

/** Public liveness probe (PR #15). Uses the same API base URL as the rest of the app. */
export async function checkHealth(timeoutMs = 8000): Promise<HealthResponse> {
  const { data } = await rawApi.get<HealthResponse>('/api/health/', { timeout: timeoutMs });
  return data;
}
