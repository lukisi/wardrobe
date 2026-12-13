import type { CostumeCategoria, CostumeTaglia, StatoPrestito } from '../types';

/** Fallback etichette storiche se meta/API non ancora caricate. */
export const CATEGORIA_LABELS: Record<string, string> = {
  presepe_vivente: 'Presepe Vivente',
  profeti: 'Profeti',
  santi: 'Santi',
  apostoli: 'Apostoli',
};

/** @deprecated Preferisci le categorie da meta/API. */
export const CATEGORIA_OPTIONS = Object.keys(CATEGORIA_LABELS) as CostumeCategoria[];

export const TAGLIE_OPTIONS: CostumeTaglia[] = ['S', 'M', 'L', 'XL'];

export const STATO_PRESTITO_LABELS: Record<StatoPrestito, string> = {
  proprieta: 'Di proprietà',
  affidato: 'Affidato a noi',
  prestato: 'Prestato ad altri',
};

export const STATO_PRESTITO_OPTIONS: StatoPrestito[] = [
  'proprieta',
  'affidato',
  'prestato',
];

export const PAGE_SIZE = 12;

export function statoPrestitoLabel(stato: StatoPrestito | string | undefined): string {
  if (!stato) return STATO_PRESTITO_LABELS.proprieta;
  return STATO_PRESTITO_LABELS[stato as StatoPrestito] ?? stato;
}

/** Badge breve per card: Affidato / In prestito (null se di proprietà). */
export function prestitoBadgeLabel(
  stato: StatoPrestito | string | undefined,
): string | null {
  if (stato === 'affidato') return 'Affidato';
  if (stato === 'prestato') return 'In prestito';
  return null;
}

export function categoriaLabel(
  slug: string,
  labels?: Record<string, string> | null,
): string {
  return labels?.[slug] ?? CATEGORIA_LABELS[slug] ?? slug;
}

/** Formatta stock per taglia, es. "S×1 · M×2". Stringa vuota se nessuna quantità > 0. */
export function formatTaglieStock(
  stock: { taglia: string; quantita: number }[] | undefined | null,
): string {
  const rows = (stock ?? []).filter((r) => r.quantita > 0);
  if (!rows.length) return '';
  return rows.map((r) => `${r.taglia}×${r.quantita}`).join(' · ');
}

/** True se esiste almeno una taglia con quantità > 0 in magazzino. */
export function hasStockInMagazzino(
  stock: { taglia: string; quantita: number }[] | undefined | null,
): boolean {
  return (stock ?? []).some((r) => r.quantita > 0);
}

/** Taglie con quantità > 0, per select «Aggiungi a lista». */
export function availableTaglieFromStock(
  stock: { taglia: string; quantita: number }[] | undefined | null,
): CostumeTaglia[] {
  const present = new Set(
    (stock ?? [])
      .filter((r) => r.quantita > 0)
      .map((r) => r.taglia.toUpperCase()),
  );
  return TAGLIE_OPTIONS.filter((t) => present.has(t));
}
