import api from './api';
import type { RuoloLegenda, Utente, UtenteWritePayload } from '../types';

export async function fetchUtenti(): Promise<Utente[]> {
  const { data } = await api.get<Utente[]>('/api/utenti/');
  return data;
}

export async function createUtente(
  payload: UtenteWritePayload,
): Promise<Utente & { password?: string }> {
  const { data } = await api.post<Utente & { password?: string }>('/api/utenti/', payload);
  return data;
}

export async function updateUtente(
  id: number,
  payload: UtenteWritePayload,
): Promise<Utente> {
  const { data } = await api.patch<Utente>(`/api/utenti/${id}/`, payload);
  return data;
}

export async function reimpostaPassword(
  id: number,
  password?: string,
): Promise<{ password: string; user: Utente }> {
  const { data } = await api.post<{ password: string; user: Utente }>(
    `/api/utenti/${id}/reimposta-password/`,
    password ? { password } : {},
  );
  return data;
}

export async function generaPassword(): Promise<string> {
  const { data } = await api.post<{ password: string }>('/api/utenti/genera-password/');
  return data.password;
}

export async function fetchRuoliLegenda(): Promise<RuoloLegenda[]> {
  const { data } = await api.get<RuoloLegenda[]>('/api/utenti/ruoli/');
  return data;
}

export async function cambiaPassword(
  currentPassword: string,
  newPassword: string,
): Promise<void> {
  await api.post('/api/me/cambia-password/', {
    current_password: currentPassword,
    new_password: newPassword,
  });
}
