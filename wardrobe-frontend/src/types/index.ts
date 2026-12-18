export type UserRole = 'amministratore' | 'gestore_costumi' | 'collaboratore';

export interface AuthUser {
  username: string;
  can_manage_costumi?: boolean;
  can_manage_users?: boolean;
  ruolo?: UserRole;
  ruolo_label?: string;
  is_staff?: boolean;
  is_superuser?: boolean;
  id?: number;
  first_name?: string;
  last_name?: string;
  email?: string;
}

export interface MeResponse {
  id: number;
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  is_staff: boolean;
  is_superuser: boolean;
  ruolo: UserRole;
  ruolo_label: string;
  can_manage_costumi: boolean;
  can_manage_users: boolean;
}

export interface Utente {
  id: number;
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  is_active: boolean;
  ruolo: UserRole;
  ruolo_label: string;
  is_staff: boolean;
  is_superuser: boolean;
  is_privileged: boolean;
  date_joined: string;
}

export interface UtenteWritePayload {
  username?: string;
  first_name?: string;
  last_name?: string;
  email?: string;
  ruolo?: UserRole;
  password?: string;
  is_active?: boolean;
}

export interface RuoloLegenda {
  ruolo: UserRole;
  label: string;
  descrizione: string;
}

export interface FotoCostume {
  id: number;
  ordine: number;
  is_principale: boolean;
  caricata_il: string;
}

/** Slug categoria (dinamico via /api/categorie/). */
export type CostumeCategoria = string;

export interface Categoria {
  id: number;
  slug: string;
  nome: string;
  ordine: number;
  count: number;
  can_delete: boolean;
  creata_il: string;
  aggiornata_il: string;
}

export interface CategoriaWritePayload {
  nome: string;
}

export type CostumeTaglia = 'S' | 'M' | 'L' | 'XL';

export interface TagliaStock {
  taglia: CostumeTaglia;
  quantita: number;
}

export type StatoPrestito = 'proprieta' | 'affidato' | 'prestato';

export interface TagBrief {
  id: number;
  nome: string;
}

export interface TagItem extends TagBrief {
  count: number;
  can_delete: boolean;
  creata_il: string;
  aggiornata_il: string;
}

export interface TagWritePayload {
  nome: string;
}

export interface MovimentoPrestito {
  id: number;
  stato: StatoPrestito;
  stato_label: string;
  ente: string;
  data_inizio: string | null;
  data_fine: string | null;
  indeterminato: boolean;
  note: string;
  registrato_da: number;
  registrato_da_username: string;
  registrato_il: string;
}

export interface InventarioItem {
  id: number;
  codice: string;
  /** Due caratteri alfanumerici (AA, AB, A1). Vuoto se non indicato. */
  codice_armadio: string;
  /** Chiesa o altro luogo in cui si trova l'armadio. Vuoto se non indicato. */
  luogo_custodia: string;
  nome: string;
  descrizione: string;
  categoria: CostumeCategoria;
  /** Compatibilità thumbnail: true se esiste almeno una foto (principale in lista). */
  has_immagine: boolean;
  foto?: FotoCostume[];
  taglie_stock: TagliaStock[];
  tags: TagBrief[];
  stato_prestito: StatoPrestito;
  stato_prestito_label: string;
  prestito_ente: string;
  prestito_data_inizio: string | null;
  prestito_data_fine: string | null;
  prestito_indeterminato: boolean;
  prestito_note: string;
  movimenti_prestito?: MovimentoPrestito[];
}

/** Alias esplicito per il dominio costumi (stesso payload API). */
export type Costume = InventarioItem;

export interface CostumeWritePayload {
  nome: string;
  descrizione?: string;
  categoria: CostumeCategoria;
  codice_armadio?: string;
  luogo_custodia?: string;
  taglie_stock?: TagliaStock[];
  tags?: string[];
  stato_prestito?: StatoPrestito;
  prestito_ente?: string;
  prestito_data_inizio?: string | null;
  prestito_data_fine?: string | null;
  prestito_indeterminato?: boolean;
  prestito_note?: string;
}

export interface CostumiListResponse {
  count: number;
  next: string | null;
  previous: string | null;
  results: Costume[];
}

export interface CostumiMetaCategoria {
  categoria: CostumeCategoria;
  label: string;
  count: number;
}

export interface CostumiMetaPrestito {
  stato: StatoPrestito;
  label: string;
  count: number;
}

export interface CostumiMetaTag {
  id: number;
  nome: string;
  count: number;
}

export interface CostumiMeta {
  totale: number;
  categorie: CostumiMetaCategoria[];
  prestito?: CostumiMetaPrestito[];
  tags?: CostumiMetaTag[];
  /** Luoghi di custodia già usati, da proporre nel modulo. */
  luoghi_custodia?: string[];
}

export interface CostumiListParams {
  q?: string;
  categoria?: CostumeCategoria | '';
  taglia?: CostumeTaglia | '';
  prestito?: StatoPrestito | '';
  tag?: number | string;
  dal?: string;
  al?: string;
  page?: number;
  page_size?: number;
}

/** @deprecated Usa CostumeWritePayload */
export type InventarioCreatePayload = CostumeWritePayload;

export interface LoginResponse {
  access: string;
  refresh?: string;
}

export type PrenotazioneStato = 'attiva' | 'annullata';

export interface Prenotazione {
  id: number;
  costume: number;
  costume_codice: string;
  costume_nome: string;
  taglia: CostumeTaglia;
  data_inizio: string;
  data_fine: string;
  stato: PrenotazioneStato;
  note: string;
  creata_da: number;
  creata_da_username: string;
  creata_il: string;
}

export interface PrenotazioneCreatePayload {
  costume: number;
  taglia: CostumeTaglia;
  data_inizio: string;
  data_fine: string;
  note?: string;
}

export interface PrenotazioniListParams {
  dal?: string;
  al?: string;
  costume?: number;
  stato?: PrenotazioneStato | '';
  taglia?: CostumeTaglia | '';
}

export interface TagliaDisponibilita {
  taglia: CostumeTaglia;
  stock: number;
  impegnate: number;
  disponibili: number;
}

export interface CostumeDisponibilita {
  costume: number;
  dal: string;
  al: string;
  taglie: TagliaDisponibilita[];
}

export interface VoceLista {
  id?: number;
  costume: number;
  costume_codice: string;
  costume_nome: string;
  costume_has_immagine: boolean;
  costume_tags?: TagBrief[];
  taglia: CostumeTaglia | '';
  personaggio: string;
  ordine: number;
}

export interface Lista {
  id: number;
  nome: string;
  note: string;
  data_inizio: string | null;
  data_fine: string | null;
  creata_da: number;
  creata_da_username: string;
  creata_il: string;
  aggiornata_il: string;
  voci: VoceLista[];
  voci_count: number;
  can_edit: boolean;
}

export interface VoceListaWritePayload {
  costume: number;
  taglia?: CostumeTaglia | '';
  personaggio?: string;
  ordine?: number;
}

export interface ListaWritePayload {
  nome: string;
  note?: string;
  data_inizio?: string | null;
  data_fine?: string | null;
  voci?: VoceListaWritePayload[];
}
