import { useEffect, useState } from 'react';
import {
  Box,
  Button,
  Checkbox,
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
} from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import { isAxiosError } from 'axios';
import type {
  Costume,
  CostumeCategoria,
  CostumeTaglia,
  CostumeWritePayload,
  CostumiMetaCategoria,
  TagliaStock,
} from '../../types';
import { CATEGORIA_LABELS, CATEGORIA_OPTIONS, TAGLIE_OPTIONS } from '../../constants/costumi';
import { IMMAGINE_ACCEPT } from '../../constants/immagine';
import { useCostumeImageUrl } from '../../hooks/useCostumeImageUrl';
import { CostumeImageError, prepareCostumeImage } from '../../utils/prepareCostumeImage';

export interface CostumeFormSubmit {
  payload: CostumeWritePayload;
  imageFile?: File | null;
  removeImage?: boolean;
}

interface CostumeFormDialogProps {
  open: boolean;
  costume?: Costume | null;
  onClose: () => void;
  onSubmit: (data: CostumeFormSubmit) => Promise<void>;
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

export default function CostumeFormDialog({
  open,
  costume = null,
  onClose,
  onSubmit,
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
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [removeImage, setRemoveImage] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [processingImage, setProcessingImage] = useState(false);

  const { url: existingUrl } = useCostumeImageUrl(
    open && isEdit && !removeImage && !imageFile ? costume?.id : null,
    Boolean(open && isEdit && costume?.has_immagine && !removeImage && !imageFile),
  );

  useEffect(() => {
    if (!open) return;
    setForm(costume ? costumeToForm(costume) : emptyForm(defaultCategoria));
    setImageFile(null);
    setPreviewUrl(null);
    setRemoveImage(false);
    setError(null);
    setLoading(false);
    setProcessingImage(false);
  }, [open, costume, defaultCategoria]);

  useEffect(() => {
    if (!imageFile) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(imageFile);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [imageFile]);

  const handleFileChange = (fileList: FileList | null) => {
    const file = fileList?.[0] ?? null;
    if (!file) {
      setImageFile(null);
      return;
    }

    setError(null);
    setProcessingImage(true);
    void (async () => {
      try {
        const prepared = await prepareCostumeImage(file);
        setRemoveImage(false);
        setImageFile(prepared);
      } catch (err: unknown) {
        setImageFile(null);
        if (err instanceof CostumeImageError) {
          setError(err.message);
        } else {
          setError('Impossibile elaborare l’immagine.');
        }
      } finally {
        setProcessingImage(false);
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
        imageFile,
        removeImage: isEdit && removeImage && !imageFile,
      });
      onClose();
    } catch (err: unknown) {
      setError(extractError(err));
    } finally {
      setLoading(false);
    }
  };

  const shownPreview = previewUrl || existingUrl;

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
              Immagine
            </Typography>
            {shownPreview && (
              <Box
                component="img"
                src={shownPreview}
                alt="Anteprima"
                sx={{
                  display: 'block',
                  maxHeight: 160,
                  maxWidth: '100%',
                  objectFit: 'cover',
                  borderRadius: 1,
                  mb: 1.5,
                  bgcolor: 'grey.200',
                }}
              />
            )}
            <Stack direction="row" spacing={1.5} alignItems="center" useFlexGap sx={{ flexWrap: 'wrap' }}>
              <Button variant="outlined" component="label" disabled={processingImage || loading}>
                {imageFile ? 'Cambia file' : 'Carica file'}
                <input
                  hidden
                  type="file"
                  accept={IMMAGINE_ACCEPT}
                  onChange={(e) => {
                    handleFileChange(e.target.files);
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
            {imageFile && !processingImage && (
              <Typography variant="caption" display="block" sx={{ mt: 0.75 }} color="text.secondary">
                {imageFile.name} ({Math.round(imageFile.size / 1024)} KB)
              </Typography>
            )}
            {isEdit && costume?.has_immagine && !imageFile && (
              <FormControlLabel
                sx={{ mt: 1, display: 'flex' }}
                control={
                  <Checkbox
                    checked={removeImage}
                    onChange={(e) => setRemoveImage(e.target.checked)}
                    disabled={processingImage || loading}
                  />
                }
                label="Rimuovi immagine attuale"
              />
            )}
            <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.75 }}>
              JPEG, PNG o WebP — le foto grandi vengono ridimensionate automaticamente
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
        <Button onClick={onClose} disabled={loading || processingImage}>
          Annulla
        </Button>
        <Button
          variant="contained"
          onClick={() => void handleSubmit()}
          disabled={loading || processingImage}
        >
          {loading ? <CircularProgress size={22} color="inherit" /> : 'Salva'}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
