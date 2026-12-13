import api from './api';
import type { MeResponse } from '../types';

export async function fetchMe(): Promise<MeResponse> {
  const { data } = await api.get<MeResponse>('/api/me/');
  return data;
}
