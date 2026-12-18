import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Autocomplete,
  Box,
  Button,
  Checkbox,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControlLabel,
  FormHelperText,
  IconButton,
  Stack,
  TextField,
  Typography,
  CircularProgress,
  MenuItem,
  createFilterOptions,
} from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import StarIcon from '@mui/icons-material/Star';
import StarBorderIcon from '@mui/icons-material/StarBorder';
import { isAxiosError } from 'axios';
import type {
  Costume,
  CostumeCategoria,
  CostumeTaglia,
  CostumeWritePayload,
  CostumiMetaCategoria,
  CostumiMetaTag,
  FotoCostume,
  StatoPrestito,
  TagliaStock,
} from '../../types';
import {
  CATEGORIA_LABELS,
  CATEGORIA_OPTIONS,
  STATO_PRESTITO_LABELS,
  STATO_PRESTITO_OPTIONS,
  TAGLIE_OPTIONS,
} from '../../constants/costumi';
import { IMMAGINE_ACCEPT } from '../../constants/immagine';
import { useCostumeFotoUrl } from '../../hooks/useCostumeFotoUrl';
import { CostumeImageError, prepareCostumeImage } from '../../utils/prepareCostumeImage';
import {
  deleteCostumeFoto,
  fetchCostume,
  setCostumeFotoPrincipale,
  uploadCostumeFoto,
} from '../../services/costumi';

type TagOption = { inputValue?: string; nome: string };

const filterTagOptions = createFilterOptions<TagOption>();
const SIZE_TAG_NAMES = new Set(['s', 'm', 'l', 'xl']);
const CODICE_ARMADIO_RE = /^[A-Z0-9]{2}$/;
export const CODICE_ARMADIO_NON_VALIDO =
  'Il codice armadio, se indicato, deve essere di esattamente due caratteri alfanumerici (lettere o cifre), ad esempio AA, AB o A1.';

export interface CostumeFormSubmit {
  payload: CostumeWritePayload;
  /** File da caricare dopo create (o in coda su edit se non gestiti live). */
  imageFiles?: File[];
}

interface CostumeFormDialogProps {
  open: boolean;
  costume?: Costume | null;
  onClose: () => void;
  onSubmit: (data: CostumeFormSubmit) => Promise<Costume | void>;
  onCostumeUpdated?: (costume: Costume) => void;
  /** Categorie dinamiche da meta/API; se assenti usa il fallback storico. */
  categorie?: CostumiMetaCategoria[] | null;
  /** Tag disponibili da meta/API (per autocomplete). */
  tagOptions?: CostumiMetaTag[] | null;
  /** Luoghi di custodia già inseriti, proposti mentre si scrive. */
  luoghiCustodia?: string[] | null;
}

type StockForm = Record<CostumeTaglia, string>;

interface FormState {
  nome: string;
  descrizione: string;
  codice_armadio: string;
  luogo_custodia: string;
  categoria: CostumeCategoria;
  stock: StockForm;
  tags: string[];
  stato_prestito: StatoPrestito;
  prestito_ente: string;
  prestito_data_inizio: string;
  prestito_data_fine: string;
  prestito_indeterminato: boolean;
  prestito_note: string;
}

const emptyStock = (): StockForm => ({ S: '0', M: '1', L: '0', XL: '0' });

const emptyForm = (defaultCategoria: CostumeCategoria = 'presepe_vivente'): FormState => ({
  nome: '',
  descrizione: '',
  codice_armadio: '',
  luogo_custodia: '',
  categoria: defaultCategoria,
  stock: emptyStock(),
  tags: [],
  stato_prestito: 'proprieta',
  prestito_ente: '',
  prestito_data_inizio: '',
  prestito_data_fine: '',
  prestito_indeterminato: false,
  prestito_note: '',
});

function costumeToForm(costume: Costume): FormState {
  const stock = emptyStock();
  for (const row of costume.taglie_stock ?? []) {
    if (TAGLIE_OPTIONS.includes(row.taglia)) {
      stock[row.taglia] = String(row.quantita);
    }
  }
  return {
    nome: costume.nome,
    descrizione: costume.descrizione ?? '',
    codice_armadio: costume.codice_armadio ?? '',
    luogo_custodia: costume.luogo_custodia ?? '',
    categoria: costume.categoria,
    stock,
    tags: (costume.tags ?? []).map((t) => t.nome),
    stato_prestito: costume.stato_prestito ?? 'proprieta',
    prestito_ente: costume.prestito_ente ?? '',
    prestito_data_inizio: costume.prestito_data_inizio?.slice(0, 10) ?? '',
    prestito_data_fine: costume.prestito_data_fine?.slice(0, 10) ?? '',
    prestito_indeterminato: Boolean(costume.prestito_indeterminato),
    prestito_note: costume.prestito_note ?? '',
  };
}

function stockToPayload(stock: StockForm): TagliaStock[] {
  const rows: TagliaStock[] = [];
  for (const taglia of TAGLIE_OPTIONS) {
    const qty = Number.parseInt(stock[taglia], 10);
    if (!Number.isNaN(qty) && qty > 0) {
      rows.push({ taglia, quantita: qty });
    }
  }
  return rows;
}

function codiceArmadioServerError(err: unknown): string | null {
  if (!isAxiosError(err)) return null;
  const value = err.response?.data?.codice_armadio;
  if (Array.isArray(value) && value[0]) return String(value[0]);
  if (typeof value === 'string' && value) return value;
  return null;
}

function extractError(err: unknown): string {
  if (!isAxiosError(err)) return 'Errore durante il salvataggio';
  const data = err.response?.data;
  if (!data) return 'Errore durante il salvataggio';
  if (typeof data.detail === 'string') return data.detail;
  for (const key of [
    'nome',
    'codice_armadio',
    'luogo_custodia',
    'categoria',
    'taglie_stock',
    'tags',
    'stato_prestito',
    'prestito_ente',
    'prestito_data_inizio',
    'prestito_data_fine',
    'prestito_indeterminato',
    'prestito_note',
    'file',
    'non_field_errors',
  ]) {
    const value = data[key];
    if (Array.isArray(value) && value[0]) {
      return typeof value[0] === 'object' ? JSON.stringify(value[0]) : String(value[0]);
    }
    if (typeof value === 'string') return value;
  }
  return 'Errore durante il salvataggio';
}

function FotoThumb({
  costumeId,
  foto,
  onDelete,
  onSetPrincipale,
  busy,
}: {
  costumeId: number;
  foto: FotoCostume;
  onDelete: () => void;
  onSetPrincipale: () => void;
  busy: boolean;
}) {
  const { url, loading } = useCostumeFotoUrl(costumeId, foto.id);
  return (
    <Box
      sx={{
        width: 96,
        border: 1,
        borderColor: foto.is_principale ? 'primary.main' : 'divider',
        borderRadius: 1,
        overflow: 'hidden',
        bgcolor: 'grey.100',
      }}
    >
      <Box sx={{ height: 72, display: 'grid', placeItems: 'center' }}>
        {loading || !url ? (
          <CircularProgress size={18} />
        ) : (
          <Box component="img" src={url} alt="" sx={{ width: '100%', height: 72, objectFit: 'cover' }} />
        )}
      </Box>
      <Stack direction="row" justifyContent="space-between" sx={{ px: 0.25 }}>
        <IconButton
          size="small"
          aria-label={foto.is_principale ? 'foto principale' : 'imposta come principale'}
          onClick={onSetPrincipale}
          disabled={busy || foto.is_principale}
          color={foto.is_principale ? 'primary' : 'default'}
        >
          {foto.is_principale ? <StarIcon fontSize="small" /> : <StarBorderIcon fontSize="small" />}
        </IconButton>
        <IconButton
          size="small"
          aria-label="elimina foto"
          color="error"
          onClick={onDelete}
          disabled={busy}
        >
          <DeleteOutlineIcon fontSize="small" />
        </IconButton>
      </Stack>
    </Box>
  );
}

export default function CostumeFormDialog({
  open,
  costume = null,
  onClose,
  onSubmit,
  onCostumeUpdated,
  categorie = null,
  tagOptions = null,
  luoghiCustodia = null,
}: CostumeFormDialogProps) {
  const isEdit = Boolean(costume);
  const categoriaOptions =
    categorie && categorie.length > 0
      ? categorie.map((c) => ({ value: c.categoria, label: c.label }))
      : CATEGORIA_OPTIONS.map((key) => ({
          value: key,
          label: CATEGORIA_LABELS[key] ?? key,
        }));
  const defaultCategoria = categoriaOptions[0]?.value ?? 'presepe_vivente';

  const knownTagOptions = useMemo<TagOption[]>(() => {
    const fromMeta = (tagOptions ?? []).map((t) => ({ nome: t.nome }));
    const fromCostume = (costume?.tags ?? []).map((t) => ({ nome: t.nome }));
    const seen = new Set<string>();
    const merged: TagOption[] = [];
    for (const opt of [...fromMeta, ...fromCostume]) {
      const key = opt.nome.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      merged.push(opt);
    }
    return merged.sort((a, b) => a.nome.localeCompare(b.nome, 'it'));
  }, [tagOptions, costume]);

  const luogoOptions = useMemo(() => {
    const seen = new Set<string>();
    const values: string[] = [];
    const current = costume?.luogo_custodia?.trim();
    for (const raw of [...(luoghiCustodia ?? []), current ?? '']) {
      const luogo = raw.trim();
      if (!luogo) continue;
      const key = luogo.toLocaleLowerCase('it');
      if (seen.has(key)) continue;
      seen.add(key);
      values.push(luogo);
    }
    return values.sort((a, b) => a.localeCompare(b, 'it', { sensitivity: 'base' }));
  }, [luoghiCustodia, costume]);

  const [form, setForm] = useState<FormState>(() => emptyForm(defaultCategoria));
  const [pendingFiles, setPendingFiles] = useState<File[]>([]);
  const [pendingPreviews, setPendingPreviews] = useState<string[]>([]);
  const [foto, setFoto] = useState<FotoCostume[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [codiceArmadioError, setCodiceArmadioError] = useState<string | null>(null);
  const codiceArmadioRef = useRef<HTMLInputElement | null>(null);
  const [loading, setLoading] = useState(false);
  const [processingImage, setProcessingImage] = useState(false);
  const [fotoBusy, setFotoBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setForm(costume ? costumeToForm(costume) : emptyForm(defaultCategoria));
    setPendingFiles([]);
    setError(null);
    setCodiceArmadioError(null);
    setLoading(false);
    setProcessingImage(false);
    setFotoBusy(false);
    setFoto(costume?.foto ? [...costume.foto] : []);
  }, [open, costume, defaultCategoria]);

  useEffect(() => {
    const urls = pendingFiles.map((f) => URL.createObjectURL(f));
    setPendingPreviews(urls);
    return () => {
      for (const u of urls) URL.revokeObjectURL(u);
    };
  }, [pendingFiles]);

  const handleFilesChange = (fileList: FileList | null) => {
    const files = fileList ? Array.from(fileList) : [];
    if (files.length === 0) return;

    setError(null);
    setProcessingImage(true);
    void (async () => {
      try {
        const prepared: File[] = [];
        for (const file of files) {
          prepared.push(await prepareCostumeImage(file));
        }

        if (isEdit && costume) {
          setFotoBusy(true);
          for (const file of prepared) {
            await uploadCostumeFoto(costume.id, file);
          }
          const latest = await fetchCostume(costume.id);
          setFoto(latest.foto ?? []);
          onCostumeUpdated?.(latest);
        } else {
          setPendingFiles((prev) => [...prev, ...prepared]);
        }
      } catch (err: unknown) {
        if (err instanceof CostumeImageError) {
          setError(err.message);
        } else {
          setError('Impossibile elaborare o caricare le immagini.');
        }
      } finally {
        setProcessingImage(false);
        setFotoBusy(false);
      }
    })();
  };

  const handleDeleteFoto = (fotoId: number) => {
    if (!costume) return;
    if (!window.confirm('Eliminare questa foto?')) return;
    setFotoBusy(true);
    setError(null);
    void (async () => {
      try {
        await deleteCostumeFoto(costume.id, fotoId);
        const latest = await fetchCostume(costume.id);
        setFoto(latest.foto ?? []);
        onCostumeUpdated?.(latest);
      } catch (err: unknown) {
        setError(extractError(err));
      } finally {
        setFotoBusy(false);
      }
    })();
  };

  const handleSetPrincipale = (fotoId: number) => {
    if (!costume) return;
    setFotoBusy(true);
    setError(null);
    void (async () => {
      try {
        const latest = await setCostumeFotoPrincipale(costume.id, fotoId);
        setFoto(latest.foto ?? []);
        onCostumeUpdated?.(latest);
      } catch (err: unknown) {
        setError(extractError(err));
      } finally {
        setFotoBusy(false);
      }
    })();
  };

  const handleSubmit = async () => {
    if (!form.nome.trim()) {
      setError('Il nome è obbligatorio');
      return;
    }

    for (const taglia of TAGLIE_OPTIONS) {
      const qty = Number.parseInt(form.stock[taglia], 10);
      if (Number.isNaN(qty) || qty < 0) {
        setError(`Quantità non valida per la taglia ${taglia}`);
        return;
      }
    }

    for (const tagNome of form.tags) {
      if (SIZE_TAG_NAMES.has(tagNome.trim().toLowerCase())) {
        setError('Le taglie (S/M/L/XL) non sono tag: usa lo stock per taglia.');
        return;
      }
    }

    if (form.stato_prestito !== 'proprieta' && !form.prestito_ente.trim()) {
      setError('Indica ente o persona per Affidato / Prestato');
      return;
    }

    if (
      form.prestito_data_inizio &&
      form.prestito_data_fine &&
      !form.prestito_indeterminato &&
      form.prestito_data_fine < form.prestito_data_inizio
    ) {
      setError('La data fine deve essere ≥ data inizio');
      return;
    }

    const codiceArmadio = form.codice_armadio.trim().toUpperCase();
    if (codiceArmadio && !CODICE_ARMADIO_RE.test(codiceArmadio)) {
      setCodiceArmadioError(CODICE_ARMADIO_NON_VALIDO);
      setError(null);
      codiceArmadioRef.current?.focus();
      codiceArmadioRef.current?.scrollIntoView({ block: 'center' });
      return;
    }

    const payload: CostumeWritePayload = {
      nome: form.nome.trim(),
      descrizione: form.descrizione.trim(),
      codice_armadio: codiceArmadio,
      luogo_custodia: form.luogo_custodia.trim(),
      categoria: form.categoria,
      taglie_stock: stockToPayload(form.stock),
      tags: form.tags,
      stato_prestito: form.stato_prestito,
      prestito_ente: form.prestito_ente.trim(),
      prestito_data_inizio: form.prestito_data_inizio || null,
      prestito_data_fine: form.prestito_indeterminato
        ? null
        : form.prestito_data_fine || null,
      prestito_indeterminato: form.prestito_indeterminato,
      prestito_note: form.prestito_note.trim(),
    };

    setLoading(true);
    setError(null);
    try {
      await onSubmit({
        payload,
        imageFiles: isEdit ? [] : pendingFiles,
      });
      onClose();
    } catch (err: unknown) {
      const codiceMessage = codiceArmadioServerError(err);
      if (codiceMessage) {
        setCodiceArmadioError(codiceMessage);
        setError(null);
        codiceArmadioRef.current?.focus();
        codiceArmadioRef.current?.scrollIntoView({ block: 'center' });
      } else {
        setError(extractError(err));
      }
    } finally {
      setLoading(false);
    }
  };

  const showPrestitoDetails = form.stato_prestito !== 'proprieta';
  const selectedTagValues: TagOption[] = form.tags.map((nome) => ({ nome }));

  return (
    <Dialog open={open} onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle sx={{ pr: 6 }}>
        {isEdit ? 'Modifica costume' : 'Nuovo costume'}
        <IconButton aria-label="chiudi" onClick={onClose} sx={{ position: 'absolute', right: 8, top: 8 }}>
          <CloseIcon />
        </IconButton>
      </DialogTitle>

      <DialogContent dividers>
        <Stack spacing={2} sx={{ pt: 0.5 }}>
          <TextField
            autoFocus
            label="Nome"
            fullWidth
            value={form.nome}
            onChange={(e) => setForm((p) => ({ ...p, nome: e.target.value }))}
          />
          <TextField
            select
            label="Categoria"
            fullWidth
            value={
              categoriaOptions.some((c) => c.value === form.categoria)
                ? form.categoria
                : (categoriaOptions[0]?.value ?? '')
            }
            onChange={(e) =>
              setForm((p) => ({ ...p, categoria: e.target.value as CostumeCategoria }))
            }
          >
            {categoriaOptions.map((opt) => (
              <MenuItem key={opt.value} value={opt.value}>
                {opt.label}
              </MenuItem>
            ))}
          </TextField>
          <TextField
            label="Descrizione"
            fullWidth
            multiline
            minRows={3}
            value={form.descrizione}
            onChange={(e) => setForm((p) => ({ ...p, descrizione: e.target.value }))}
          />

          <Box>
            <Typography variant="subtitle2" sx={{ mb: 1 }}>
              Custodia
            </Typography>
            <Stack spacing={2}>
              <TextField
                label="Codice armadio"
                value={form.codice_armadio}
                error={Boolean(codiceArmadioError)}
                onChange={(e) => {
                  setCodiceArmadioError(null);
                  setForm((p) => ({ ...p, codice_armadio: e.target.value.toUpperCase() }));
                }}
                inputRef={codiceArmadioRef}
                slotProps={{
                  htmlInput: {
                    maxLength: 8,
                    autoCapitalize: 'characters',
                    autoComplete: 'off',
                    'aria-label': 'Codice armadio',
                    style: { textTransform: 'uppercase' },
                  },
                  formHelperText: codiceArmadioError ? { role: 'alert' } : undefined,
                }}
                helperText={
                  codiceArmadioError
                    ?? 'Facoltativo. Due caratteri, ad esempio AA, AB o A1. Più costumi possono condividere lo stesso armadio.'
                }
                sx={{ width: { xs: '100%', sm: 280 } }}
              />
              <Autocomplete
                freeSolo
                fullWidth
                options={luogoOptions}
                value={form.luogo_custodia}
                inputValue={form.luogo_custodia}
                onChange={(_, value) =>
                  setForm((p) => ({
                    ...p,
                    luogo_custodia: typeof value === 'string' ? value : '',
                  }))
                }
                onInputChange={(_, value, reason) => {
                  if (reason === 'input' || reason === 'clear' || reason === 'selectOption') {
                    setForm((p) => ({ ...p, luogo_custodia: value }));
                  }
                }}
                renderInput={(params) => (
                  <TextField
                    {...params}
                    label="Luogo di custodia"
                    helperText="Facoltativo. Chiesa o altro luogo, ad esempio casa di Francesco. I suggerimenti sono i luoghi già inseriti; puoi scriverne uno nuovo."
                    inputProps={{
                      ...params.inputProps,
                      autoComplete: 'off',
                      'aria-label': 'Luogo di custodia',
                    }}
                  />
                )}
              />
            </Stack>
          </Box>

          <Autocomplete<TagOption, true, false, true>
            multiple
            freeSolo
            options={knownTagOptions}
            value={selectedTagValues}
            filterOptions={(options, params) => {
              const filtered = filterTagOptions(options, params);
              const input = params.inputValue.trim();
              if (
                input &&
                !SIZE_TAG_NAMES.has(input.toLowerCase()) &&
                !options.some((o) => o.nome.toLowerCase() === input.toLowerCase()) &&
                !form.tags.some((t) => t.toLowerCase() === input.toLowerCase())
              ) {
                filtered.push({ inputValue: input, nome: `Crea «${input}»` });
              }
              return filtered;
            }}
            getOptionLabel={(option) => {
              if (typeof option === 'string') return option;
              return option.inputValue ? `Crea «${option.inputValue}»` : option.nome;
            }}
            isOptionEqualToValue={(a, b) => {
              const an = typeof a === 'string' ? a : a.inputValue || a.nome;
              const bn = typeof b === 'string' ? b : b.inputValue || b.nome;
              return an.toLowerCase() === bn.toLowerCase();
            }}
            onChange={(_, newValue) => {
              const names: string[] = [];
              const seen = new Set<string>();
              for (const item of newValue) {
                let nome = '';
                if (typeof item === 'string') nome = item.trim();
                else if (item.inputValue) nome = item.inputValue.trim();
                else nome = item.nome.trim();
                if (!nome || SIZE_TAG_NAMES.has(nome.toLowerCase())) continue;
                const key = nome.toLowerCase();
                if (seen.has(key)) continue;
                seen.add(key);
                names.push(nome);
              }
              setForm((p) => ({ ...p, tags: names }));
            }}
            renderTags={(value, getTagProps) =>
              value.map((option, index) => {
                const { key, ...tagProps } = getTagProps({ index });
                const label =
                  typeof option === 'string' ? option : option.inputValue || option.nome;
                return <Chip key={key} size="small" label={label} {...tagProps} />;
              })
            }
            renderInput={(params) => (
              <TextField
                {...params}
                label="Tag"
                placeholder="Cerca o crea…"
                helperText="Puoi creare tag al volo. Non usare S/M/L/XL (sono taglie)."
              />
            )}
          />

          <Box>
            <Typography variant="subtitle2" sx={{ mb: 1 }}>
              Provenienza / prestito
            </Typography>
            <TextField
              select
              label="Stato"
              fullWidth
              value={form.stato_prestito}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  stato_prestito: e.target.value as StatoPrestito,
                  ...(e.target.value === 'proprieta'
                    ? {
                        prestito_ente: '',
                        prestito_data_inizio: '',
                        prestito_data_fine: '',
                        prestito_indeterminato: false,
                        prestito_note: '',
                      }
                    : {}),
                }))
              }
              sx={{ mb: showPrestitoDetails ? 2 : 0 }}
            >
              {STATO_PRESTITO_OPTIONS.map((stato) => (
                <MenuItem key={stato} value={stato}>
                  {STATO_PRESTITO_LABELS[stato]}
                </MenuItem>
              ))}
            </TextField>

            {showPrestitoDetails && (
              <Stack spacing={2}>
                <TextField
                  label="Ente / persona"
                  fullWidth
                  required
                  value={form.prestito_ente}
                  onChange={(e) => setForm((p) => ({ ...p, prestito_ente: e.target.value }))}
                />
                <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
                  <TextField
                    label="Data inizio"
                    type="date"
                    fullWidth
                    value={form.prestito_data_inizio}
                    onChange={(e) =>
                      setForm((p) => ({ ...p, prestito_data_inizio: e.target.value }))
                    }
                    slotProps={{ inputLabel: { shrink: true } }}
                  />
                  <TextField
                    label="Data fine"
                    type="date"
                    fullWidth
                    disabled={form.prestito_indeterminato}
                    value={form.prestito_indeterminato ? '' : form.prestito_data_fine}
                    onChange={(e) =>
                      setForm((p) => ({ ...p, prestito_data_fine: e.target.value }))
                    }
                    slotProps={{ inputLabel: { shrink: true } }}
                  />
                </Stack>
                <FormControlLabel
                  control={
                    <Checkbox
                      checked={form.prestito_indeterminato}
                      onChange={(e) =>
                        setForm((p) => ({
                          ...p,
                          prestito_indeterminato: e.target.checked,
                          prestito_data_fine: e.target.checked ? '' : p.prestito_data_fine,
                        }))
                      }
                    />
                  }
                  label="A tempo indeterminato"
                />
                <TextField
                  label="Note prestito"
                  fullWidth
                  multiline
                  minRows={2}
                  value={form.prestito_note}
                  onChange={(e) => setForm((p) => ({ ...p, prestito_note: e.target.value }))}
                />
              </Stack>
            )}
          </Box>

          <Box>
            <Typography variant="subtitle2" sx={{ mb: 1 }}>
              Foto
            </Typography>

            {isEdit && costume && foto.length > 0 && (
              <Stack direction="row" spacing={1} useFlexGap sx={{ flexWrap: 'wrap', mb: 1.5 }}>
                {foto
                  .slice()
                  .sort((a, b) => a.ordine - b.ordine || a.id - b.id)
                  .map((f) => (
                    <FotoThumb
                      key={f.id}
                      costumeId={costume.id}
                      foto={f}
                      busy={fotoBusy || processingImage || loading}
                      onDelete={() => handleDeleteFoto(f.id)}
                      onSetPrincipale={() => handleSetPrincipale(f.id)}
                    />
                  ))}
              </Stack>
            )}

            {!isEdit && pendingPreviews.length > 0 && (
              <Stack direction="row" spacing={1} useFlexGap sx={{ flexWrap: 'wrap', mb: 1.5 }}>
                {pendingPreviews.map((src, i) => (
                  <Box key={`${src}-${i}`} sx={{ position: 'relative' }}>
                    <Box
                      component="img"
                      src={src}
                      alt={`Anteprima ${i + 1}`}
                      sx={{
                        width: 96,
                        height: 72,
                        objectFit: 'cover',
                        borderRadius: 1,
                        bgcolor: 'grey.200',
                      }}
                    />
                    {i === 0 && (
                      <Chip
                        size="small"
                        label="Principale"
                        color="primary"
                        sx={{ position: 'absolute', left: 4, bottom: 4 }}
                      />
                    )}
                    <IconButton
                      size="small"
                      aria-label="rimuovi dalla coda"
                      onClick={() =>
                        setPendingFiles((prev) => prev.filter((_, idx) => idx !== i))
                      }
                      sx={{
                        position: 'absolute',
                        top: -8,
                        right: -8,
                        bgcolor: 'background.paper',
                        boxShadow: 1,
                      }}
                    >
                      <CloseIcon fontSize="small" />
                    </IconButton>
                  </Box>
                ))}
              </Stack>
            )}

            <Stack direction="row" spacing={1.5} alignItems="center" useFlexGap sx={{ flexWrap: 'wrap' }}>
              <Button variant="outlined" component="label" disabled={processingImage || loading || fotoBusy}>
                Aggiungi foto
                <input
                  hidden
                  type="file"
                  accept={IMMAGINE_ACCEPT}
                  multiple
                  onChange={(e) => {
                    handleFilesChange(e.target.files);
                    e.target.value = '';
                  }}
                />
              </Button>
              {processingImage && (
                <Stack direction="row" spacing={1} alignItems="center">
                  <CircularProgress size={18} />
                  <Typography variant="caption" color="text.secondary">
                    Riduzione in corso…
                  </Typography>
                </Stack>
              )}
            </Stack>
            <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.75 }}>
              JPEG, PNG o WebP — puoi selezionare più file; le foto grandi vengono ridimensionate
              automaticamente. La prima è la principale in elenco.
            </Typography>
          </Box>

          <Box>
            <Typography variant="subtitle2" sx={{ mb: 1 }}>
              Quantità per taglia
            </Typography>
            <Stack direction="row" spacing={1.5} useFlexGap sx={{ flexWrap: 'wrap' }}>
              {TAGLIE_OPTIONS.map((taglia) => (
                <TextField
                  key={taglia}
                  label={taglia}
                  type="number"
                  size="small"
                  sx={{ width: 88 }}
                  inputProps={{ min: 0 }}
                  value={form.stock[taglia]}
                  onChange={(e) =>
                    setForm((p) => ({
                      ...p,
                      stock: { ...p.stock, [taglia]: e.target.value },
                    }))
                  }
                />
              ))}
            </Stack>
            <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.75 }}>
              Lascia 0 (o vuoto) se la taglia non è presente in magazzino
            </Typography>
          </Box>

          {error && <FormHelperText error>{error}</FormHelperText>}
        </Stack>
      </DialogContent>

      <DialogActions
        sx={{
          px: 3,
          py: 2,
          flexDirection: { xs: 'column-reverse', sm: 'row' },
          alignItems: 'stretch',
          gap: 1,
          '& > :not(style)': { m: '0 !important', width: { xs: '100%', sm: 'auto' } },
        }}
      >
        <Button onClick={onClose} disabled={loading || processingImage || fotoBusy}>
          Annulla
        </Button>
        <Button
          variant="contained"
          onClick={() => void handleSubmit()}
          disabled={loading || processingImage || fotoBusy}
        >
          {loading ? <CircularProgress size={22} color="inherit" /> : 'Salva'}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
