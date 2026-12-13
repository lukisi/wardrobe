import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Container,
  FormControl,
  IconButton,
  InputLabel,
  MenuItem,
  Select,
  Stack,
  TextField,
  Typography,
} from '@mui/material';
import ArrowBackIcon from '@mui/icons-material/ArrowBack';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import { isAxiosError } from 'axios';
import { useNavigate, useParams } from 'react-router-dom';
import ListaInviaMenu from '../components/liste/ListaInviaMenu';
import { TAGLIE_OPTIONS } from '../constants/costumi';
import { PLACEHOLDER_IMAGE } from '../constants/immagine';
import { useCostumeImageUrl } from '../hooks/useCostumeImageUrl';
import { useDebouncedValue } from '../hooks/useDebouncedValue';
import { fetchCostumi } from '../services/costumi';
import {
  createLista,
  deleteLista,
  fetchLista,
  updateLista,
} from '../services/liste';
import type { Costume, CostumeTaglia, Lista, TagBrief, VoceLista } from '../types';
import { formatDateIt, formatListaPeriodo } from '../utils/listaShare';

type DraftVoce = Omit<VoceLista, 'id'> & { key: string; id?: number };

function toDraftVoci(voci: VoceLista[]): DraftVoce[] {
  return voci.map((v, index) => ({
    key: `saved-${v.id ?? index}`,
    id: v.id,
    costume: v.costume,
    costume_codice: v.costume_codice,
    costume_nome: v.costume_nome,
    costume_has_immagine: v.costume_has_immagine,
    costume_tags: v.costume_tags ?? [],
    taglia: v.taglia || '',
    personaggio: v.personaggio || '',
    ordine: v.ordine ?? index,
  }));
}

function snapshotOf(
  nome: string,
  note: string,
  dataInizio: string,
  dataFine: string,
  voci: DraftVoce[],
): string {
  return JSON.stringify({
    nome,
    note,
    data_inizio: dataInizio || null,
    data_fine: dataFine || null,
    voci: voci.map((v) => ({
      costume: v.costume,
      taglia: v.taglia || '',
      personaggio: v.personaggio,
      ordine: v.ordine,
    })),
  });
}

function VoceThumb({
  costumeId,
  hasImmagine,
  alt,
}: {
  costumeId: number;
  hasImmagine: boolean;
  alt: string;
}) {
  const { url, loading } = useCostumeImageUrl(costumeId, hasImmagine);
  return (
    <Box
      component="img"
      src={loading && hasImmagine ? PLACEHOLDER_IMAGE : url || PLACEHOLDER_IMAGE}
      alt={alt}
      sx={{
        width: 56,
        height: 56,
        objectFit: 'cover',
        borderRadius: 1,
        bgcolor: 'grey.200',
        flexShrink: 0,
      }}
    />
  );
}

export default function ListaEditor() {
  const { id } = useParams();
  const navigate = useNavigate();
  const isNew = !id || id === 'nuova';
  const listaId = !isNew && id ? Number(id) : null;

  const [loading, setLoading] = useState(!isNew);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [canEdit, setCanEdit] = useState(true);
  const [meta, setMeta] = useState<Pick<Lista, 'creata_da_username' | 'creata_il' | 'aggiornata_il'> | null>(null);

  const [nome, setNome] = useState('');
  const [note, setNote] = useState('');
  const [dataInizio, setDataInizio] = useState('');
  const [dataFine, setDataFine] = useState('');
  const [voci, setVoci] = useState<DraftVoce[]>([]);
  const [savedSnapshot, setSavedSnapshot] = useState(() => snapshotOf('', '', '', '', []));

  const [search, setSearch] = useState('');
  const debouncedSearch = useDebouncedValue(search, 300);
  const [searchResults, setSearchResults] = useState<Costume[]>([]);
  const [searching, setSearching] = useState(false);

  const dirty = useMemo(
    () => snapshotOf(nome, note, dataInizio, dataFine, voci) !== savedSnapshot,
    [nome, note, dataInizio, dataFine, voci, savedSnapshot],
  );

  const applyLista = useCallback((lista: Lista) => {
    const nextVoci = toDraftVoci(lista.voci);
    const nextInizio = lista.data_inizio ? lista.data_inizio.slice(0, 10) : '';
    const nextFine = lista.data_fine ? lista.data_fine.slice(0, 10) : '';
    setNome(lista.nome);
    setNote(lista.note || '');
    setDataInizio(nextInizio);
    setDataFine(nextFine);
    setVoci(nextVoci);
    setCanEdit(lista.can_edit);
    setMeta({
      creata_da_username: lista.creata_da_username,
      creata_il: lista.creata_il,
      aggiornata_il: lista.aggiornata_il,
    });
    setSavedSnapshot(snapshotOf(lista.nome, lista.note || '', nextInizio, nextFine, nextVoci));
  }, []);

  useEffect(() => {
    if (isNew || !listaId || !Number.isFinite(listaId)) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    void fetchLista(listaId)
      .then((lista) => {
        if (!cancelled) applyLista(lista);
      })
      .catch((err: unknown) => {
        console.error(err);
        if (!cancelled) {
          if (isAxiosError(err) && err.response?.status === 404) {
            setError('Lista non trovata');
          } else {
            setError('Errore nel caricamento della lista');
          }
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [applyLista, isNew, listaId]);

  useEffect(() => {
    if (!canEdit) {
      setSearchResults([]);
      return;
    }
    const q = debouncedSearch.trim();
    if (q.length < 1) {
      setSearchResults([]);
      return;
    }
    let cancelled = false;
    setSearching(true);
    void fetchCostumi({ q, page: 1, page_size: 8 })
      .then((res) => {
        if (!cancelled) setSearchResults(res.results);
      })
      .catch((err) => {
        console.error(err);
        if (!cancelled) setSearchResults([]);
      })
      .finally(() => {
        if (!cancelled) setSearching(false);
      });
    return () => {
      cancelled = true;
    };
  }, [canEdit, debouncedSearch]);

  const addCostume = (costume: Costume) => {
    if (!canEdit) return;
    setVoci((prev) => {
      if (prev.some((v) => v.costume === costume.id)) return prev;
      return [
        ...prev,
        {
          key: `local-${costume.id}-${Date.now()}`,
          costume: costume.id,
          costume_codice: costume.codice,
          costume_nome: costume.nome,
          costume_has_immagine: costume.has_immagine,
          costume_tags: costume.tags ?? [],
          taglia: '',
          personaggio: '',
          ordine: prev.length,
        },
      ];
    });
    setSearch('');
    setSearchResults([]);
  };

  const updateVoce = (key: string, patch: Partial<DraftVoce>) => {
    setVoci((prev) => prev.map((v) => (v.key === key ? { ...v, ...patch } : v)));
  };

  const removeVoce = (key: string) => {
    setVoci((prev) =>
      prev.filter((v) => v.key !== key).map((v, index) => ({ ...v, ordine: index })),
    );
  };

  const handleAnnullaInserimento = () => {
    if (isNew) {
      if (dirty && !window.confirm('Annullare l’inserimento e tornare alle liste?')) {
        return;
      }
      navigate('/liste');
      return;
    }
    if (!dirty) return;
    if (!window.confirm('Annullare le modifiche non salvate?')) return;
    if (listaId) {
      setLoading(true);
      void fetchLista(listaId)
        .then(applyLista)
        .catch((err) => {
          console.error(err);
          setError('Impossibile ripristinare la lista salvata');
        })
        .finally(() => setLoading(false));
    }
  };

  const handleSvuota = () => {
    if (!canEdit || voci.length === 0) return;
    if (!window.confirm('Svuotare la lista di tutti i costumi?')) return;
    setVoci([]);
  };

  const handleSalva = async () => {
    if (!canEdit) return;
    const trimmedNome = nome.trim();
    if (!trimmedNome) {
      setError('Inserisci un titolo per la lista');
      return;
    }
    if (dataInizio && dataFine && dataInizio > dataFine) {
      setError('La data fine deve essere uguale o successiva alla data inizio');
      return;
    }
    setSaving(true);
    setError(null);
    const payload = {
      nome: trimmedNome,
      note: note.trim(),
      data_inizio: dataInizio || null,
      data_fine: dataFine || null,
      voci: voci.map((v, index) => ({
        costume: v.costume,
        taglia: (v.taglia || '') as CostumeTaglia | '',
        personaggio: v.personaggio.trim(),
        ordine: index,
      })),
    };
    try {
      if (isNew) {
        const created = await createLista(payload);
        navigate(`/liste/${created.id}`, { replace: true });
        applyLista(created);
      } else if (listaId) {
        const updated = await updateLista(listaId, payload);
        applyLista(updated);
      }
    } catch (err: unknown) {
      console.error(err);
      if (isAxiosError(err) && err.response?.status === 403) {
        setError('Non hai i permessi per salvare questa lista');
      } else if (isAxiosError(err) && err.response?.status === 400) {
        const data = err.response.data as { data_fine?: string | string[] } | undefined;
        const fineMsg = data?.data_fine;
        setError(
          Array.isArray(fineMsg)
            ? fineMsg[0]
            : typeof fineMsg === 'string'
              ? fineMsg
              : 'Salvataggio non riuscito',
        );
      } else {
        setError('Salvataggio non riuscito');
      }
    } finally {
      setSaving(false);
    }
  };

  const handleElimina = async () => {
    if (!canEdit || isNew || !listaId) return;
    if (!window.confirm('Eliminare definitivamente questa lista?')) return;
    setSaving(true);
    try {
      await deleteLista(listaId);
      navigate('/liste', { replace: true });
    } catch (err: unknown) {
      console.error(err);
      setError('Eliminazione non riuscita');
      setSaving(false);
    }
  };

  const periodoLabel = formatListaPeriodo(dataInizio || null, dataFine || null);
  const shareSource = useMemo(
    () => ({
      nome,
      note,
      data_inizio: dataInizio || null,
      data_fine: dataFine || null,
      voci,
    }),
    [nome, note, dataInizio, dataFine, voci],
  );

  if (loading) {
    return (
      <Box sx={{ display: 'grid', placeItems: 'center', py: 10 }}>
        <CircularProgress />
      </Box>
    );
  }

  return (
    <Container maxWidth="md" sx={{ py: { xs: 3, md: 4 }, mb: 8 }}>
      <Stack direction="row" alignItems="center" spacing={1} sx={{ mb: 2 }}>
        <IconButton aria-label="Torna alle liste" onClick={() => navigate('/liste')}>
          <ArrowBackIcon />
        </IconButton>
        <Typography variant="h5" component="h1" sx={{ flexGrow: 1, minWidth: 0 }} noWrap>
          {isNew ? 'Nuova lista' : nome || 'Lista'}
        </Typography>
        {!isNew && (
          <ListaInviaMenu lista={shareSource} disabled={saving || dirty} />
        )}
      </Stack>

      {meta && !isNew && (
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          Creata da {meta.creata_da_username} il {formatDateIt(meta.creata_il)}
          {' · '}
          aggiornata {formatDateIt(meta.aggiornata_il)}
          {periodoLabel ? ` · periodo ${periodoLabel}` : ''}
        </Typography>
      )}

      {error && (
        <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>
          {error}
        </Alert>
      )}

      {!canEdit && (
        <Alert severity="info" sx={{ mb: 2 }}>
          Puoi consultare questa lista, ma solo il creatore o lo staff possono modificarla.
        </Alert>
      )}

      {!isNew && dirty && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          Salva le modifiche prima di inviare la lista.
        </Alert>
      )}

      <Stack spacing={2} sx={{ mb: 3 }}>
        <TextField
          label="Titolo"
          value={nome}
          onChange={(e) => setNome(e.target.value)}
          disabled={!canEdit}
          required
          fullWidth
          inputProps={{ 'aria-label': 'Titolo' }}
        />
        <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
          <TextField
            label="Data inizio"
            type="date"
            value={dataInizio}
            onChange={(e) => setDataInizio(e.target.value)}
            disabled={!canEdit}
            fullWidth
            helperText="Opzionale · formato gg/mm/aaaa"
            slotProps={{ inputLabel: { shrink: true } }}
          />
          <TextField
            label="Data fine"
            type="date"
            value={dataFine}
            onChange={(e) => setDataFine(e.target.value)}
            disabled={!canEdit}
            fullWidth
            helperText="Opzionale · formato gg/mm/aaaa"
            slotProps={{ inputLabel: { shrink: true } }}
          />
        </Stack>
        <TextField
          label="Note (opzionale)"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          disabled={!canEdit}
          fullWidth
          multiline
          minRows={2}
        />
      </Stack>

      {canEdit && (
        <Box sx={{ mb: 3 }}>
          <Typography variant="subtitle1" fontWeight={600} sx={{ mb: 1 }}>
            Aggiungi costume
          </Typography>
          <TextField
            label="Cerca per nome, descrizione o tag"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            fullWidth
            size="small"
          />
          {searching && (
            <Typography variant="caption" color="text.secondary" sx={{ mt: 1, display: 'block' }}>
              Ricerca…
            </Typography>
          )}
          {searchResults.length > 0 && (
            <Stack spacing={1} sx={{ mt: 1.5 }}>
              {searchResults.map((c) => {
                const already = voci.some((v) => v.costume === c.id);
                const tags = c.tags ?? [];
                return (
                  <Box
                    key={c.id}
                    sx={{
                      display: 'flex',
                      gap: 1.5,
                      alignItems: 'center',
                      border: 1,
                      borderColor: 'divider',
                      borderRadius: 1,
                      p: 1,
                    }}
                  >
                    <VoceThumb
                      costumeId={c.id}
                      hasImmagine={c.has_immagine}
                      alt={c.nome}
                    />
                    <Box sx={{ flexGrow: 1, minWidth: 0 }}>
                      <Typography variant="body2" fontWeight={600} noWrap>
                        {c.codice} · {c.nome}
                      </Typography>
                      {tags.length > 0 && (
                        <Stack direction="row" spacing={0.5} useFlexGap sx={{ flexWrap: 'wrap', mt: 0.5 }}>
                          {tags.map((tag: TagBrief) => (
                            <Chip key={tag.id} size="small" label={tag.nome} variant="outlined" />
                          ))}
                        </Stack>
                      )}
                    </Box>
                    <Button
                      size="small"
                      variant="outlined"
                      disabled={already}
                      onClick={() => addCostume(c)}
                    >
                      {already ? 'Già in lista' : 'Aggiungi'}
                    </Button>
                  </Box>
                );
              })}
            </Stack>
          )}
        </Box>
      )}

      <Typography variant="subtitle1" fontWeight={600} sx={{ mb: 1 }}>
        Costumi in lista ({voci.length})
      </Typography>

      {voci.length === 0 ? (
        <Typography color="text.secondary" sx={{ mb: 3 }}>
          Nessun costume. Usa la ricerca per aggiungerne.
        </Typography>
      ) : (
        <Stack spacing={1.5} sx={{ mb: 3 }}>
          {voci.map((voce) => (
            <Box
              key={voce.key}
              sx={{
                border: 1,
                borderColor: 'divider',
                borderRadius: 1,
                p: 1.5,
              }}
            >
              <Stack direction="row" spacing={1.5} alignItems="flex-start">
                <VoceThumb
                  costumeId={voce.costume}
                  hasImmagine={voce.costume_has_immagine}
                  alt={voce.costume_nome}
                />
                <Box sx={{ flexGrow: 1, minWidth: 0 }}>
                  <Typography variant="body2" fontWeight={600}>
                    {voce.costume_codice}
                  </Typography>
                  <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
                    {voce.costume_nome}
                  </Typography>
                  {(voce.costume_tags?.length ?? 0) > 0 && (
                    <Stack
                      direction="row"
                      spacing={0.5}
                      useFlexGap
                      sx={{ flexWrap: 'wrap', mb: 1 }}
                    >
                      {voce.costume_tags!.map((tag) => (
                        <Chip key={tag.id} size="small" label={tag.nome} variant="outlined" />
                      ))}
                    </Stack>
                  )}
                  <Stack
                    direction={{ xs: 'column', sm: 'row' }}
                    spacing={1.5}
                    useFlexGap
                  >
                    <TextField
                      label="Personaggio"
                      size="small"
                      value={voce.personaggio}
                      onChange={(e) =>
                        updateVoce(voce.key, { personaggio: e.target.value })
                      }
                      disabled={!canEdit}
                      fullWidth
                    />
                    <FormControl size="small" sx={{ minWidth: 110 }}>
                      <InputLabel id={`taglia-${voce.key}`}>Taglia</InputLabel>
                      <Select
                        labelId={`taglia-${voce.key}`}
                        label="Taglia"
                        value={voce.taglia}
                        onChange={(e) =>
                          updateVoce(voce.key, {
                            taglia: e.target.value as CostumeTaglia | '',
                          })
                        }
                        disabled={!canEdit}
                      >
                        <MenuItem value="">—</MenuItem>
                        {TAGLIE_OPTIONS.map((t) => (
                          <MenuItem key={t} value={t}>
                            {t}
                          </MenuItem>
                        ))}
                      </Select>
                    </FormControl>
                  </Stack>
                </Box>
                {canEdit && (
                  <IconButton
                    aria-label="Rimuovi costume"
                    color="error"
                    onClick={() => removeVoce(voce.key)}
                  >
                    <DeleteOutlineIcon />
                  </IconButton>
                )}
              </Stack>
            </Box>
          ))}
        </Stack>
      )}

      <Stack
        direction={{ xs: 'column', sm: 'row' }}
        spacing={1.5}
        useFlexGap
        flexWrap="wrap"
      >
        {canEdit && (
          <>
            <Button variant="contained" disabled={saving || !dirty} onClick={() => void handleSalva()}>
              Salva
            </Button>
            <Button
              variant="outlined"
              disabled={saving || (!dirty && !isNew)}
              onClick={handleAnnullaInserimento}
            >
              Annulla inserimento
            </Button>
            <Button
              variant="outlined"
              color="warning"
              disabled={saving || voci.length === 0}
              onClick={handleSvuota}
            >
              Svuota lista
            </Button>
            {!isNew && (
              <Button
                variant="outlined"
                color="error"
                disabled={saving}
                onClick={() => void handleElimina()}
              >
                Elimina lista
              </Button>
            )}
          </>
        )}
      </Stack>
    </Container>
  );
}
