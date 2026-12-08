import api from './api';
import type { Lista, ListaWritePayload, VoceListaWritePayload } from '../types';

export async function fetchListe(): Promise<Lista[]> {
  const { data } = await api.get<Lista[]>('/api/liste/');
  return data;
}

export async function fetchLista(id: number): Promise<Lista> {
  const { data } = await api.get<Lista>(`/api/liste/${id}/`);
  return data;
}

export async function createLista(payload: ListaWritePayload): Promise<Lista> {
  const { data } = await api.post<Lista>('/api/liste/', payload);
  return data;
}

export async function updateLista(
  id: number,
  payload: Partial<ListaWritePayload>,
): Promise<Lista> {
  const { data } = await api.patch<Lista>(`/api/liste/${id}/`, payload);
  return data;
}

export async function appendVoceLista(
  listaId: number,
  payload: VoceListaWritePayload,
): Promise<Lista> {
  const { data } = await api.post<Lista>(`/api/liste/${listaId}/voci/`, payload);
  return data;
}

export async function deleteLista(id: number): Promise<void> {
  await api.delete(`/api/liste/${id}/`);
}
