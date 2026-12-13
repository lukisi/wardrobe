import api from './api';
import type { TagItem, TagWritePayload } from '../types';

export async function fetchTags(q?: string): Promise<TagItem[]> {
  const { data } = await api.get<TagItem[]>('/api/tags/', {
    params: q?.trim() ? { q: q.trim() } : undefined,
  });
  return data;
}

export async function createTag(payload: TagWritePayload): Promise<TagItem> {
  const { data } = await api.post<TagItem>('/api/tags/', payload);
  return data;
}

export async function renameTag(id: number, payload: TagWritePayload): Promise<TagItem> {
  const { data } = await api.patch<TagItem>(`/api/tags/${id}/`, payload);
  return data;
}

export async function deleteTag(id: number): Promise<void> {
  await api.delete(`/api/tags/${id}/`);
}
