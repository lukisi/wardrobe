import type { Lista, TagBrief, VoceLista } from '../types';

/** Format ISO yyyy-mm-dd (or datetime) as dd/mm/yyyy for Italian UI. */
export function formatDateIt(value: string | null | undefined): string {
  if (!value) return '';
  const datePart = value.slice(0, 10);
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(datePart);
  if (match) {
    return `${match[3]}/${match[2]}/${match[1]}`;
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString('it-IT');
}

export function formatListaPeriodo(
  dataInizio: string | null | undefined,
  dataFine: string | null | undefined,
): string {
  const inizio = formatDateIt(dataInizio);
  const fine = formatDateIt(dataFine);
  if (inizio && fine) {
    if (inizio === fine) return inizio;
    return `${inizio} – ${fine}`;
  }
  if (inizio) return `dal ${inizio}`;
  if (fine) return `fino al ${fine}`;
  return '';
}

function formatTags(tags: TagBrief[] | undefined): string {
  if (!tags || tags.length === 0) return '';
  return tags.map((t) => t.nome).join(', ');
}

function formatVoceLine(
  voce: Pick<VoceLista, 'costume_nome' | 'taglia' | 'personaggio' | 'costume_tags'>,
  index: number,
): string {
  const parts = [voce.costume_nome];
  if (voce.taglia) parts.push(`taglia ${voce.taglia}`);
  const tagsLabel = formatTags(voce.costume_tags);
  if (tagsLabel) parts.push(`tag: ${tagsLabel}`);
  if (voce.personaggio?.trim()) parts.push(voce.personaggio.trim());
  return `${index + 1}. ${parts.join(' — ')}`;
}

export type ListaShareSource = Pick<Lista, 'nome' | 'data_inizio' | 'data_fine' | 'note'> & {
  voci: Array<
    Pick<VoceLista, 'costume_nome' | 'taglia' | 'personaggio' | 'ordine' | 'costume_tags'>
  >;
};

/** Build plain-text body for WhatsApp / email / clipboard / Web Share. */
export function buildListaShareText(lista: ListaShareSource): string {
  const lines: string[] = [lista.nome.trim() || 'Lista'];
  const periodo = formatListaPeriodo(lista.data_inizio, lista.data_fine);
  if (periodo) {
    lines.push(`Periodo: ${periodo}`);
  }
  if (lista.note?.trim()) {
    lines.push(`Note: ${lista.note.trim()}`);
  }
  lines.push('');
  const voci = [...lista.voci].sort((a, b) => (a.ordine ?? 0) - (b.ordine ?? 0));
  if (voci.length === 0) {
    lines.push('(nessun costume)');
  } else {
    lines.push('Costumi:');
    voci.forEach((voce, index) => {
      lines.push(formatVoceLine(voce, index));
    });
  }
  return lines.join('\n');
}

export function buildWhatsAppShareUrl(text: string): string {
  return `https://wa.me/?text=${encodeURIComponent(text)}`;
}

export function buildMailtoShareUrl(subject: string, body: string): string {
  const params = new URLSearchParams();
  params.set('subject', subject);
  params.set('body', body);
  return `mailto:?${params.toString()}`;
}

export function canUseNativeShare(): boolean {
  return typeof navigator !== 'undefined' && typeof navigator.share === 'function';
}

export async function nativeShareLista(title: string, text: string): Promise<boolean> {
  if (!canUseNativeShare()) return false;
  try {
    await navigator.share({ title, text });
    return true;
  } catch (err) {
    // User cancelled or share failed — treat AbortError as soft cancel
    if (err instanceof DOMException && err.name === 'AbortError') {
      return false;
    }
    throw err;
  }
}

export async function copyTextToClipboard(text: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.setAttribute('readonly', '');
  ta.style.position = 'fixed';
  ta.style.left = '-9999px';
  document.body.appendChild(ta);
  ta.select();
  document.execCommand('copy');
  document.body.removeChild(ta);
}
