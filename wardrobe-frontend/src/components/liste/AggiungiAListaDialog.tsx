import { useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  FormHelperText,
  IconButton,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import PlaylistAddIcon from '@mui/icons-material/PlaylistAdd';
import { isAxiosError } from 'axios';
import { useNavigate } from 'react-router-dom';
import type { Costume, CostumeTaglia, Lista } from '../../types';
import { availableTaglieFromStock } from '../../constants/costumi';
import { appendVoceLista, createLista, fetchListe } from '../../services/liste';

const NUOVA_LISTA = '__nuova__';

interface AggiungiAListaDialogProps {
  open: boolean;
  costume: Costume | null;
  onClose: () => void;
}

function extractError(err: unknown): string {
  if (!isAxiosError(err)) return 'Impossibile aggiungere il costume alla lista';
  const data = err.response?.data;
  if (!data) return 'Impossibile aggiungere il costume alla lista';
  if (typeof data.detail === 'string') return data.detail;
  for (const key of ['costume', 'taglia', 'personaggio', 'nome', 'non_field_errors']) {
    const value = data[key];
    if (Array.isArray(value) && value[0]) return String(value[0]);
    if (typeof value === 'string') return value;
  }
  return 'Impossibile aggiungere il costume alla lista';
}

export default function AggiungiAListaDialog({
  open,
  costume,
  onClose,
}: AggiungiAListaDialogProps) {
  const navigate = useNavigate();
  const [liste, setListe] = useState<Lista[]>([]);
  const [loadingListe, setLoadingListe] = useState(false);
  const [listaId, setListaId] = useState<string>('');
  const [nuovoTitolo, setNuovoTitolo] = useState('');
  const [taglia, setTaglia] = useState<CostumeTaglia | ''>('');
  const [personaggio, setPersonaggio] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [createdLista, setCreatedLista] = useState<Lista | null>(null);

  const taglieOptions = useMemo(
    () => availableTaglieFromStock(costume?.taglie_stock),
    [costume],
  );

  useEffect(() => {
    if (!open) return;
    setListaId('');
    setNuovoTitolo('');
    setTaglia('');
    setPersonaggio('');
    setError(null);
    setCreatedLista(null);
    setSubmitting(false);
    setLoadingListe(true);
    void (async () => {
      try {
        const data = await fetchListe();
        setListe(data.filter((l) => l.can_edit));
      } catch (err: unknown) {
        console.error(err);
        setError('Impossibile caricare le liste modificabili');
      } finally {
        setLoadingListe(false);
      }
    })();
  }, [open]);

  const handleConfirm = async () => {
    if (!costume) return;
    if (!listaId) {
      setError('Scegli una lista o crea una nuova');
      return;
    }
    if (listaId === NUOVA_LISTA && !nuovoTitolo.trim()) {
      setError('Il titolo della nuova lista è obbligatorio');
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      const voce = {
        costume: costume.id,
        taglia,
        personaggio: personaggio.trim(),
      };
      let lista: Lista;
      if (listaId === NUOVA_LISTA) {
        lista = await createLista({
          nome: nuovoTitolo.trim(),
          voci: [{ ...voce, ordine: 0 }],
        });
      } else {
        lista = await appendVoceLista(Number(listaId), voce);
      }
      setCreatedLista(lista);
    } catch (err: unknown) {
      setError(extractError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Dialog open={open} onClose={onClose} maxWidth="xs" fullWidth>
      <DialogTitle sx={{ pr: 6 }}>
        Aggiungi a lista
        <IconButton aria-label="chiudi" onClick={onClose} sx={{ position: 'absolute', right: 8, top: 8 }}>
          <CloseIcon />
        </IconButton>
      </DialogTitle>
      <DialogContent dividers>
        {createdLista ? (
          <Stack spacing={2}>
            <Alert severity="success">
              «{costume?.nome}» aggiunto a «{createdLista.nome}».
            </Alert>
            <Button
              variant="contained"
              startIcon={<PlaylistAddIcon />}
              onClick={() => {
                onClose();
                navigate(`/liste/${createdLista.id}`);
              }}
            >
              Apri lista
            </Button>
          </Stack>
        ) : (
          <Stack spacing={2} sx={{ pt: 0.5 }}>
            {costume && (
              <Typography variant="body2" color="text.secondary">
                Costume: <strong>{costume.nome}</strong> ({costume.codice})
              </Typography>
            )}

            {loadingListe ? (
              <Box sx={{ display: 'flex', justifyContent: 'center', py: 2 }}>
                <CircularProgress size={28} />
              </Box>
            ) : (
              <>
                <FormControl fullWidth size="small">
                  <InputLabel id="aggiungi-lista-label">Lista</InputLabel>
                  <Select
                    labelId="aggiungi-lista-label"
                    label="Lista"
                    value={listaId}
                    onChange={(e) => setListaId(e.target.value)}
                  >
                    <MenuItem value={NUOVA_LISTA}>Nuova lista…</MenuItem>
                    {liste.map((lista) => (
                      <MenuItem key={lista.id} value={String(lista.id)}>
                        {lista.nome}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>

                {listaId === NUOVA_LISTA && (
                  <TextField
                    label="Titolo"
                    fullWidth
                    size="small"
                    autoFocus
                    value={nuovoTitolo}
                    onChange={(e) => setNuovoTitolo(e.target.value)}
                  />
                )}

                <FormControl fullWidth size="small">
                  <InputLabel id="aggiungi-taglia-label">Taglia (opzionale)</InputLabel>
                  <Select
                    labelId="aggiungi-taglia-label"
                    label="Taglia (opzionale)"
                    value={taglia}
                    onChange={(e) => setTaglia(e.target.value as CostumeTaglia | '')}
                  >
                    <MenuItem value="">Nessuna</MenuItem>
                    {(taglieOptions.length ? taglieOptions : ['S', 'M', 'L', 'XL']).map((t) => (
                      <MenuItem key={t} value={t}>
                        {t}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>

                <TextField
                  label="Personaggio (opzionale)"
                  fullWidth
                  size="small"
                  value={personaggio}
                  onChange={(e) => setPersonaggio(e.target.value)}
                />
              </>
            )}

            {error && <FormHelperText error>{error}</FormHelperText>}
          </Stack>
        )}
      </DialogContent>
      <DialogActions
        sx={{
          px: 3,
          py: 2,
          flexDirection: { xs: 'column-reverse', sm: 'row' },
          alignItems: 'stretch',
          '& > :not(style)': { width: { xs: '100%', sm: 'auto' } },
        }}
      >
        {createdLista ? (
          <Button onClick={onClose}>Chiudi</Button>
        ) : (
          <>
            <Button onClick={onClose} disabled={submitting}>
              Annulla
            </Button>
            <Button
              variant="contained"
              onClick={() => void handleConfirm()}
              disabled={submitting || loadingListe || !costume}
            >
              {submitting ? <CircularProgress size={22} color="inherit" /> : 'Conferma'}
            </Button>
          </>
        )}
      </DialogActions>
    </Dialog>
  );
}
