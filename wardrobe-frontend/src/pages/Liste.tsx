import { useCallback, useEffect, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  CircularProgress,
  Container,
  Stack,
  Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import { isAxiosError } from 'axios';
import { Link as RouterLink, useNavigate } from 'react-router-dom';
import { useReloadOnPageRestore } from '../hooks/useReloadOnPageRestore';
import { fetchListe } from '../services/liste';
import type { Lista } from '../types';
import { formatDateIt, formatListaPeriodo } from '../utils/listaShare';

export default function Liste() {
  const navigate = useNavigate();
  const [items, setItems] = useState<Lista[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchListe();
      setItems(data);
    } catch (err: unknown) {
      console.error(err);
      if (isAxiosError(err) && err.response?.status === 401) {
        setError('Sessione scaduta. Effettua nuovamente il login.');
      } else {
        setError('Errore nel caricamento delle liste');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useReloadOnPageRestore(() => {
    void load();
  });

  return (
    <Container maxWidth="md" sx={{ py: { xs: 3, md: 4 }, mb: 6 }}>
      <Stack
        direction={{ xs: 'column', sm: 'row' }}
        alignItems={{ xs: 'stretch', sm: 'center' }}
        justifyContent="space-between"
        spacing={2}
        sx={{ mb: 3 }}
      >
        <Box>
          <Typography variant="h4" component="h1">
            Liste
          </Typography>
          <Typography variant="body2" color="text.secondary">
            Raggruppa i costumi e indica il personaggio per ciascuno.
          </Typography>
        </Box>
        <Button
          variant="contained"
          startIcon={<AddIcon />}
          onClick={() => navigate('/liste/nuova')}
        >
          Nuova lista
        </Button>
      </Stack>

      {error && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {error}
        </Alert>
      )}

      {loading ? (
        <Box sx={{ display: 'grid', placeItems: 'center', py: 8 }}>
          <CircularProgress />
        </Box>
      ) : error ? null : items.length === 0 ? (
        <Typography color="text.secondary" sx={{ py: 4 }}>
          Nessuna lista salvata. Tocca «Nuova lista» per iniziare.
        </Typography>
      ) : (
        <Stack spacing={1.5}>
          {items.map((lista) => {
            const periodo = formatListaPeriodo(lista.data_inizio, lista.data_fine);
            return (
              <Box
                key={lista.id}
                component={RouterLink}
                to={`/liste/${lista.id}`}
                sx={{
                  display: 'block',
                  textDecoration: 'none',
                  color: 'inherit',
                  border: 1,
                  borderColor: 'divider',
                  borderRadius: 1,
                  px: 2,
                  py: 1.75,
                  bgcolor: 'background.paper',
                  '&:hover': { borderColor: 'primary.main' },
                }}
              >
                <Stack
                  direction="row"
                  justifyContent="space-between"
                  alignItems="flex-start"
                  spacing={1}
                >
                  <Box sx={{ minWidth: 0 }}>
                    <Typography
                      variant="caption"
                      color="text.secondary"
                      sx={{ display: 'block', letterSpacing: 0.2 }}
                    >
                      Titolo
                    </Typography>
                    <Typography variant="subtitle1" fontWeight={600} noWrap>
                      {lista.nome}
                    </Typography>
                    {periodo && (
                      <Typography variant="body2" color="text.secondary">
                        Periodo: {periodo}
                      </Typography>
                    )}
                    <Typography variant="body2" color="text.secondary">
                      {lista.voci_count}{' '}
                      {lista.voci_count === 1 ? 'costume' : 'costumi'}
                      {' · '}
                      aggiornata {formatDateIt(lista.aggiornata_il)}
                    </Typography>
                    <Typography variant="caption" color="text.secondary">
                      di {lista.creata_da_username}
                      {lista.can_edit ? ' · puoi modificare' : ' · sola lettura'}
                    </Typography>
                  </Box>
                </Stack>
              </Box>
            );
          })}
        </Stack>
      )}
    </Container>
  );
}
