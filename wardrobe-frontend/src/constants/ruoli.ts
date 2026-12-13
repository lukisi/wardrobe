import type { UserRole } from '../types';

export const RUOLO_OPTIONS: { value: UserRole; label: string }[] = [
  { value: 'amministratore', label: 'Amministratore' },
  { value: 'gestore_costumi', label: 'Gestore costumi' },
  { value: 'collaboratore', label: 'Collaboratore' },
];

export const RUOLO_FALLBACK_LEGENDA: Record<UserRole, string> = {
  amministratore:
    'Tutto ciò che può fare un Gestore costumi, più la gestione utenti.',
  gestore_costumi:
    'Gestisce costumi, foto, stock, categorie, tag, prestiti, prenotazioni e liste.',
  collaboratore:
    'Consulta catalogo, categorie, tag e prenotazioni; gestisce solo le proprie liste.',
};
