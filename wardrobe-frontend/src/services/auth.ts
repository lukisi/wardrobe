import api from './api';
import type { AuthUser, MeResponse } from '../types';

export async function fetchMe(): Promise<MeResponse> {
  const { data } = await api.get<MeResponse>('/api/me/');
  return data;
}

export function meToAuthUser(me: MeResponse): AuthUser {
  return {
    id: me.id,
    username: me.username,
    first_name: me.first_name,
    last_name: me.last_name,
    email: me.email,
    is_staff: me.is_staff,
    is_superuser: me.is_superuser,
    ruolo: me.ruolo,
    ruolo_label: me.ruolo_label,
    can_manage_costumi: me.can_manage_costumi,
    can_manage_users: me.can_manage_users,
  };
}
