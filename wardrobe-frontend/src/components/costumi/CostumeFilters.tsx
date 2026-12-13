import { useState } from 'react';
import {
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  FormControlLabel,
  FormHelperText,
  FormLabel,
  IconButton,
  Radio,
  RadioGroup,
  Stack,
  TextField,
  Typography,
  InputAdornment,
} from '@mui/material';
import SearchIcon from '@mui/icons-material/Search';
import AddIcon from '@mui/icons-material/Add';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import { isAxiosError } from 'axios';
import type { CostumeCategoria, CostumeTaglia, CostumiMeta } from '../../types';
import { TAGLIE_OPTIONS, categoriaLabel } from '../../constants/costumi';
import {
  createCategoria,
  deleteCategoria,
  renameCategoria,
} from '../../services/categorie';

export type CatalogoFilterMode = 'tutti' | 'periodo';

export interface CostumeFiltersState {
  q: string;
  categoria: CostumeCategoria | '';
  mode: CatalogoFilterMode;
  dal: string;
  al: string;
  taglia: CostumeTaglia | '';
}

export const INITIAL_COSTUME_FILTERS: CostumeFiltersState = {
  q: '',
  categoria: '',
  mode: 'tutti',
  dal: '',
  al: '',
  taglia: '',
};

export function parseCostumeFiltersFromSearch(
  params: URLSearchParams,
): { filters: CostumeFiltersState; page: number } {
  const categoria = (params.get('categoria') ?? '').trim();
  const tagliaRaw = (params.get('taglia') ?? '').toUpperCase();
  const taglia = (TAGLIE_OPTIONS as string[]).includes(tagliaRaw)
    ? (tagliaRaw as CostumeTaglia)
    : '';
  const mode: CatalogoFilterMode = params.get('mode') === 'periodo' ? 'periodo' : 'tutti';
  const pageRaw = Number.parseInt(params.get('page') || '1', 10);
  const page = Number.isFinite(pageRaw) && pageRaw > 0 ? pageRaw : 1;

  return {
    filters: {
      q: params.get('q') ?? '',
      categoria,
      mode,
      dal: mode === 'periodo' ? (params.get('dal') ?? '') : '',
      al: mode === 'periodo' ? (params.get('al') ?? '') : '',
      taglia,
    },
    page,
  };
}

export function costumeFiltersToSearchParams(
  filters: CostumeFiltersState,
  page: number,
): URLSearchParams {
  const params = new URLSearchParams();
  if (filters.q.trim()) params.set('q', filters.q.trim());
  if (filters.categoria) params.set('categoria', filters.categoria);
  if (filters.taglia) params.set('taglia', filters.taglia);
  if (filters.mode === 'periodo') {
    params.set('mode', 'periodo');
    if (filters.dal) params.set('dal', filters.dal);
    if (filters.al) params.set('al', filters.al);
  }
  if (page > 1) params.set('page', String(page));
  return params;
}

interface CostumeFiltersProps {
  value: CostumeFiltersState;
  meta: CostumiMeta | null;
  onChange: (next: CostumeFiltersState) => void;
  onCategorieChanged?: () => void | Promise<void>;
  /** Mostra Nuova categoria / rinomina / elimina solo ai gestori. */
  canManage?: boolean;
}

type CatDialogMode = 'create' | 'rename' | null;

export default function CostumeFilters({
  value,
  meta,
  onChange,
  onCategorieChanged,
  canManage = false,
}: CostumeFiltersProps) {
  const categorie = meta?.categorie ?? [];
  const labels = Object.fromEntries(categorie.map((c) => [c.categoria, c.label]));

  const [dialogMode, setDialogMode] = useState<CatDialogMode>(null);
  const [dialogNome, setDialogNome] = useState('');
  const [dialogError, setDialogError] = useState<string | null>(null);
  const [dialogBusy, setDialogBusy] = useState(false);
  const [renameSlug, setRenameSlug] = useState<string | null>(null);

  const openCreate = () => {
    setDialogMode('create');
    setDialogNome('');
    setDialogError(null);
    setRenameSlug(null);
  };

  const openRename = (slug: string) => {
    setDialogMode('rename');
    setRenameSlug(slug);
    setDialogNome(categoriaLabel(slug, labels));
    setDialogError(null);
  };

  const closeDialog = () => {
    if (dialogBusy) return;
    setDialogMode(null);
    setRenameSlug(null);
    setDialogError(null);
  };

  const handleDialogSubmit = async () => {
    const nome = dialogNome.trim();
    if (!nome) {
      setDialogError('Il nome è obbligatorio');
      return;
    }
    setDialogBusy(true);
    setDialogError(null);
    try {
      if (dialogMode === 'create') {
        const created = await createCategoria({ nome });
        await onCategorieChanged?.();
        onChange({ ...value, categoria: created.slug });
      } else if (dialogMode === 'rename' && renameSlug) {
        await renameCategoria(renameSlug, { nome });
        await onCategorieChanged?.();
      }
      setDialogMode(null);
      setRenameSlug(null);
    } catch (err: unknown) {
      if (isAxiosError(err) && err.response?.data) {
        const data = err.response.data as Record<string, unknown>;
        if (typeof data.detail === 'string') setDialogError(data.detail);
        else if (Array.isArray(data.nome) && data.nome[0]) setDialogError(String(data.nome[0]));
        else setDialogError('Operazione non riuscita');
      } else {
        setDialogError('Operazione non riuscita');
      }
    } finally {
      setDialogBusy(false);
    }
  };

  const handleDelete = async (slug: string, label: string) => {
    if (!window.confirm(`Eliminare la categoria «${label}»?`)) return;
    try {
      await deleteCategoria(slug);
      if (value.categoria === slug) {
        onChange({ ...value, categoria: '' });
      }
      await onCategorieChanged?.();
    } catch (err: unknown) {
      const message =
        isAxiosError(err) && typeof err.response?.data?.detail === 'string'
          ? err.response.data.detail
          : 'Impossibile eliminare la categoria';
      window.alert(message);
    }
  };

  return (
    <Stack spacing={3}>
      <Box>
        <Typography variant="subtitle2" sx={{ mb: 1 }}>
          Cerca
        </Typography>
        <TextField
          fullWidth
          size="small"
          placeholder="Nome o descrizione…"
          value={value.q}
          onChange={(e) => onChange({ ...value, q: e.target.value })}
          InputProps={{
            startAdornment: (
              <InputAdornment position="start">
                <SearchIcon fontSize="small" color="action" />
              </InputAdornment>
            ),
          }}
        />
      </Box>

      <Box>
        <Stack
          direction="row"
          alignItems="center"
          justifyContent="space-between"
          spacing={1}
          sx={{ mb: 1 }}
        >
          <Typography variant="subtitle2">Categorie</Typography>
          {canManage && (
            <Button size="small" startIcon={<AddIcon />} onClick={openCreate}>
              Nuova categoria
            </Button>
          )}
        </Stack>
        <Stack direction="row" spacing={0.75} useFlexGap sx={{ flexWrap: 'wrap' }}>
          <Chip
            label={`Tutte${meta ? ` (${meta.totale})` : ''}`}
            color={value.categoria === '' ? 'primary' : 'default'}
            variant={value.categoria === '' ? 'filled' : 'outlined'}
            onClick={() => onChange({ ...value, categoria: '' })}
          />
          {categorie.map((cat) => {
            const selected = value.categoria === cat.categoria;
            return (
              <Chip
                key={cat.categoria}
                label={`${cat.label} (${cat.count})`}
                color={selected ? 'primary' : 'default'}
                variant={selected ? 'filled' : 'outlined'}
                onClick={() => onChange({ ...value, categoria: cat.categoria })}
                onDelete={
                  canManage && selected ? () => openRename(cat.categoria) : undefined
                }
                deleteIcon={
                  canManage && selected ? (
                    <EditOutlinedIcon fontSize="small" aria-label="rinomina categoria" />
                  ) : undefined
                }
              />
            );
          })}
        </Stack>
        {canManage && value.categoria && (
          <Stack direction="row" spacing={0.5} sx={{ mt: 1 }} useFlexGap flexWrap="wrap">
            <IconButton
              size="small"
              aria-label="rinomina categoria"
              onClick={() => openRename(value.categoria)}
            >
              <EditOutlinedIcon fontSize="small" />
            </IconButton>
            <IconButton
              size="small"
              aria-label="elimina categoria"
              color="error"
              onClick={() =>
                void handleDelete(value.categoria, categoriaLabel(value.categoria, labels))
              }
            >
              <DeleteOutlineIcon fontSize="small" />
            </IconButton>
            <Typography variant="caption" color="text.secondary" sx={{ alignSelf: 'center' }}>
              Rinomina o elimina la categoria selezionata
            </Typography>
          </Stack>
        )}
      </Box>

      <Box>
        <Typography variant="subtitle2" sx={{ mb: 1 }}>
          Taglia
        </Typography>
        <Stack direction="row" spacing={0.75} useFlexGap sx={{ flexWrap: 'wrap' }}>
          <Chip
            label="Tutte"
            color={value.taglia === '' ? 'primary' : 'default'}
            variant={value.taglia === '' ? 'filled' : 'outlined'}
            onClick={() => onChange({ ...value, taglia: '' })}
          />
          {TAGLIE_OPTIONS.map((taglia) => (
            <Chip
              key={taglia}
              label={taglia}
              color={value.taglia === taglia ? 'primary' : 'default'}
              variant={value.taglia === taglia ? 'filled' : 'outlined'}
              onClick={() => onChange({ ...value, taglia })}
            />
          ))}
        </Stack>
      </Box>

      <FormControl>
        <FormLabel id="catalogo-mode-label" sx={{ typography: 'subtitle2', mb: 0.5, color: 'text.primary' }}>
          Visualizzazione
        </FormLabel>
        <RadioGroup
          aria-labelledby="catalogo-mode-label"
          value={value.mode}
          onChange={(e) =>
            onChange({ ...value, mode: e.target.value as CatalogoFilterMode })
          }
        >
          <FormControlLabel value="tutti" control={<Radio size="small" />} label="Tutto il catalogo" />
          <FormControlLabel
            value="periodo"
            control={<Radio size="small" />}
            label="Disponibili nel periodo"
          />
        </RadioGroup>
      </FormControl>

      {value.mode === 'periodo' && (
        <Stack spacing={1.5}>
          <TextField
            label="Dal"
            type="date"
            size="small"
            fullWidth
            InputLabelProps={{ shrink: true }}
            value={value.dal}
            onChange={(e) => onChange({ ...value, dal: e.target.value })}
          />
          <TextField
            label="Al"
            type="date"
            size="small"
            fullWidth
            InputLabelProps={{ shrink: true }}
            value={value.al}
            onChange={(e) => onChange({ ...value, al: e.target.value })}
            error={Boolean(value.dal && value.al && value.al < value.dal)}
            helperText={
              value.dal && value.al && value.al < value.dal
                ? 'La data fine deve essere ≥ data inizio'
                : 'Mostra solo costumi con almeno una taglia libera nel periodo'
            }
          />
        </Stack>
      )}

      <Dialog open={dialogMode !== null} onClose={closeDialog} maxWidth="xs" fullWidth>
        <DialogTitle>
          {dialogMode === 'create' ? 'Nuova categoria' : 'Rinomina categoria'}
        </DialogTitle>
        <DialogContent>
          <TextField
            autoFocus
            fullWidth
            size="small"
            label="Nome"
            value={dialogNome}
            onChange={(e) => setDialogNome(e.target.value)}
            sx={{ mt: 1 }}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                void handleDialogSubmit();
              }
            }}
          />
          {dialogError && (
            <FormHelperText error sx={{ mt: 1 }}>
              {dialogError}
            </FormHelperText>
          )}
        </DialogContent>
        <DialogActions
          sx={{
            px: 3,
            py: 2,
            flexDirection: { xs: 'column-reverse', sm: 'row' },
            '& > :not(style)': { width: { xs: '100%', sm: 'auto' }, m: '0 !important' },
            gap: 1,
          }}
        >
          <Button onClick={closeDialog} disabled={dialogBusy}>
            Annulla
          </Button>
          <Button
            variant="contained"
            onClick={() => void handleDialogSubmit()}
            disabled={dialogBusy}
          >
            {dialogMode === 'create' ? 'Crea' : 'Salva'}
          </Button>
        </DialogActions>
      </Dialog>
    </Stack>
  );
}
