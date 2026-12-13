import { useEffect, useState } from 'react';
import {
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormHelperText,
  IconButton,
  Stack,
  TextField,
  Typography,
  CircularProgress,
  MenuItem,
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
  FotoCostume,
  TagliaStock,
} from '../../types';
import { CATEGORIA_LABELS, CATEGORIA_OPTIONS, TAGLIE_OPTIONS } from '../../constants/costumi';
import { IMMAGINE_ACCEPT } from '../../constants/immagine';
import { useCostumeFotoUrl } from '../../hooks/useCostumeFotoUrl';
import { CostumeImageError, prepareCostumeImage } from '../../utils/prepareCostumeImage';
import {
  deleteCostumeFoto,
  fetchCostume,
  setCostumeFotoPrincipale,
  uploadCostumeFoto,
} from '../../services/costumi';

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
}

type StockForm = Record<CostumeTaglia, string>;

interface FormState {
  nome: string;
  descrizione: string;
  categoria: CostumeCategoria;
  stock: StockForm;
}

const emptyStock = (): StockForm => ({ S: '0', M: '1', L: '0', XL: '0' });

const emptyForm = (defaultCategoria: CostumeCategoria = 'presepe_vivente'): FormState => ({
  nome: '',
  descrizione: '',
  categoria: defaultCategoria,
  stock: emptyStock(),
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
    categoria: costume.categoria,
    stock,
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

function extractError(err: unknown): string {
  if (!isAxiosError(err)) return 'Errore durante il salvataggio';
  const data = err.response?.data;
  if (!data) return 'Errore durante il salvataggio';
  if (typeof data.detail === 'string') return data.detail;
  for (const key of ['nome', 'categoria', 'taglie_stock', 'file', 'non_field_errors']) {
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

  const [form, setForm] = useState<FormState>(() => emptyForm(defaultCategoria));
  const [pendingFiles, setPendingFiles] = useState<File[]>([]);
  const [pendingPreviews, setPendingPreviews] = useState<string[]>([]);
  const [foto, setFoto] = useState<FotoCostume[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [processingImage, setProcessingImage] = useState(false);
  const [fotoBusy, setFotoBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setForm(costume ? costumeToForm(costume) : emptyForm(defaultCategoria));
    setPendingFiles([]);
    setError(null);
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

    const payload: CostumeWritePayload = {
      nome: form.nome.trim(),
      descrizione: form.descrizione.trim(),
      categoria: form.categoria,
      taglie_stock: stockToPayload(form.stock),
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
      setError(extractError(err));
    } finally {
      setLoading(false);
    }
  };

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
