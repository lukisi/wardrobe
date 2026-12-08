import api from './api';
import type { Categoria, CategoriaWritePayload } from '../types';

export async function fetchCategorie(): Promise<Categoria[]> {
  const { data } = await api.get<Categoria[]>('/api/categorie/');
  return data;
}

export async function createCategoria(payload: CategoriaWritePayload): Promise<Categoria> {
  const { data } = await api.post<Categoria>('/api/categorie/', payload);
  return data;
}

export async function renameCategoria(
  slug: string,
  payload: CategoriaWritePayload,
): Promise<Categoria> {
  const { data } = await api.patch<Categoria>(`/api/categorie/${slug}/`, payload);
  return data;
}

export async function deleteCategoria(slug: string): Promise<void> {
  await api.delete(`/api/categorie/${slug}/`);
}
