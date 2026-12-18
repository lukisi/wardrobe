import {
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  IconButton,
  Stack,
  Typography,
} from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import EditIcon from '@mui/icons-material/Edit';
import DeleteOutlineIcon from '@mui/icons-material/DeleteOutline';
import EventAvailableIcon from '@mui/icons-material/EventAvailable';
import type { Costume, MovimentoPrestito } from '../../types';
import {
  categoriaLabel,
  formatTaglieStock,
  hasStockInMagazzino,
  prestitoBadgeLabel,
  statoPrestitoLabel,
} from '../../constants/costumi';
import CostumeFotoCarousel from './CostumeFotoCarousel';

interface CostumeDetailDialogProps {
  costume: Costume | null;
  open: boolean;
  onClose: () => void;
  onEdit?: (costume: Costume) => void;
  onDelete?: (costume: Costume) => void;
  onPrenota?: (costume: Costume) => void;
  deleting?: boolean;
  canManage?: boolean;
  categoriaLabels?: Record<string, string> | null;
}

function formatDateIt(value: string | null | undefined): string {
  if (!value) return '—';
  const datePart = value.slice(0, 10);
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(datePart);
  if (match) return `${match[3]}/${match[2]}/${match[1]}`;
  return value;
}

function formatPeriodo(
  inizio: string | null | undefined,
  fine: string | null | undefined,
  indeterminato: boolean,
): string {
  const start = inizio ? formatDateIt(inizio) : null;
  if (indeterminato) {
    return start && start !== '—' ? `dal ${start} · a tempo indeterminato` : 'A tempo indeterminato';
  }
  const end = fine ? formatDateIt(fine) : null;
  if (start && end && start !== '—' && end !== '—') return `${start} – ${end}`;
  if (start && start !== '—') return `dal ${start}`;
  if (end && end !== '—') return `fino al ${end}`;
  return '—';
}

function MovimentoRow({ row }: { row: MovimentoPrestito }) {
  return (
    <Box
      sx={{
        borderBottom: 1,
        borderColor: 'divider',
        py: 1,
        '&:last-of-type': { borderBottom: 0 },
      }}
    >
      <Typography variant="body2" fontWeight={600}>
        {row.stato_label || statoPrestitoLabel(row.stato)}
        {row.ente ? ` · ${row.ente}` : ''}
      </Typography>
      <Typography variant="caption" color="text.secondary" display="block">
        {formatPeriodo(row.data_inizio, row.data_fine, row.indeterminato)}
      </Typography>
      {row.note?.trim() && (
        <Typography variant="caption" display="block" sx={{ mt: 0.25 }}>
          {row.note.trim()}
        </Typography>
      )}
      <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.25 }}>
        Registrato da {row.registrato_da_username} il {formatDateIt(row.registrato_il)}
      </Typography>
    </Box>
  );
}

export default function CostumeDetailDialog({
  costume,
  open,
  onClose,
  onEdit,
  onDelete,
  onPrenota,
  deleting = false,
  canManage = false,
  categoriaLabels,
}: CostumeDetailDialogProps) {
  if (!costume) return null;

  const taglieLabel = formatTaglieStock(costume.taglie_stock);
  const foto = costume.foto ?? [];
  const tags = costume.tags ?? [];
  const prestitoBadge = prestitoBadgeLabel(costume.stato_prestito);
  const movimenti = costume.movimenti_prestito ?? [];

  return (
    <Dialog open={open} onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle sx={{ pr: 6 }}>
        {costume.nome}
        <IconButton aria-label="chiudi" onClick={onClose} sx={{ position: 'absolute', right: 8, top: 8 }}>
          <CloseIcon />
        </IconButton>
      </DialogTitle>
      <DialogContent dividers>
        <Stack
          direction={{ xs: 'column', sm: 'row' }}
          spacing={3}
          alignItems={{ xs: 'stretch', sm: 'flex-start' }}
        >
          <Box sx={{ width: { xs: '100%', sm: 280 }, flexShrink: 0 }}>
            {costume.has_immagine || foto.length > 0 ? (
              <CostumeFotoCarousel
                costumeId={costume.id}
                foto={foto}
                costumeNome={costume.nome}
              />
            ) : (
              <Box
                sx={{
                  width: '100%',
                  height: 260,
                  borderRadius: 2,
                  bgcolor: 'grey.200',
                  display: 'grid',
                  placeItems: 'center',
                  color: 'text.secondary',
                }}
              >
                Nessuna immagine
              </Box>
            )}
          </Box>

          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
              Codice {costume.codice}
            </Typography>
            <Box sx={{ mb: 2 }}>
              <Typography variant="subtitle2" sx={{ mb: 0.75 }}>
                Custodia
              </Typography>
              <Typography variant="body2">
                Codice armadio: {costume.codice_armadio?.trim() || '—'}
              </Typography>
              <Typography variant="body2" sx={{ mt: 0.5 }}>
                Luogo di custodia: {costume.luogo_custodia?.trim() || '—'}
              </Typography>
            </Box>
            <Stack direction="row" spacing={1} useFlexGap sx={{ flexWrap: 'wrap', mb: 2 }}>
              <Chip
                size="small"
                label={categoriaLabel(costume.categoria, categoriaLabels)}
                color="primary"
                variant="outlined"
              />
              {prestitoBadge && (
                <Chip
                  size="small"
                  label={prestitoBadge}
                  color={costume.stato_prestito === 'prestato' ? 'warning' : 'secondary'}
                />
              )}
              {tags.map((tag) => (
                <Chip key={tag.id} size="small" label={tag.nome} variant="outlined" />
              ))}
            </Stack>

            <Typography variant="body1" sx={{ mb: 2, whiteSpace: 'pre-wrap' }}>
              {costume.descrizione?.trim() || 'Nessuna descrizione.'}
            </Typography>

            <Typography variant="body2" sx={{ mb: 2 }}>
              <strong>Taglie in magazzino:</strong>{' '}
              {taglieLabel ? (
                taglieLabel
              ) : (
                <Box component="span" sx={{ color: 'error.main' }}>
                  Non disponibile
                </Box>
              )}
            </Typography>

            <Box sx={{ mb: 2 }}>
              <Typography variant="subtitle2" sx={{ mb: 0.75 }}>
                Provenienza / prestito
              </Typography>
              <Typography variant="body2">
                {costume.stato_prestito_label || statoPrestitoLabel(costume.stato_prestito)}
              </Typography>
              {costume.stato_prestito !== 'proprieta' && (
                <>
                  {costume.prestito_ente?.trim() && (
                    <Typography variant="body2" sx={{ mt: 0.5 }}>
                      Ente / persona: {costume.prestito_ente.trim()}
                    </Typography>
                  )}
                  <Typography variant="body2" sx={{ mt: 0.5 }}>
                    Periodo:{' '}
                    {formatPeriodo(
                      costume.prestito_data_inizio,
                      costume.prestito_data_fine,
                      costume.prestito_indeterminato,
                    )}
                  </Typography>
                  {costume.prestito_note?.trim() && (
                    <Typography variant="body2" sx={{ mt: 0.5, whiteSpace: 'pre-wrap' }}>
                      Note: {costume.prestito_note.trim()}
                    </Typography>
                  )}
                </>
              )}
            </Box>

            {movimenti.length > 0 && (
              <Box>
                <Typography variant="subtitle2" sx={{ mb: 0.75 }}>
                  Storico movimenti
                </Typography>
                <Stack>
                  {movimenti.map((row) => (
                    <MovimentoRow key={row.id} row={row} />
                  ))}
                </Stack>
              </Box>
            )}
          </Box>
        </Stack>
      </DialogContent>
      <DialogActions
        sx={{
          px: 3,
          py: 2,
          flexDirection: { xs: 'column', sm: 'row' },
          alignItems: 'stretch',
          justifyContent: { sm: 'flex-start' },
          gap: 1,
          '& > :not(style)': {
            m: '0 !important',
            width: { xs: '100%', sm: 'auto' },
          },
        }}
      >
        {canManage && onDelete && (
          <Button
            color="error"
            startIcon={<DeleteOutlineIcon />}
            onClick={() => onDelete(costume)}
            disabled={deleting}
          >
            Elimina
          </Button>
        )}
        <Box sx={{ display: { xs: 'none', sm: 'block' }, flex: 1 }} />
        <Button onClick={onClose}>Chiudi</Button>
        {canManage && onPrenota && (
          <Button
            variant="outlined"
            startIcon={<EventAvailableIcon />}
            onClick={() => onPrenota(costume)}
            disabled={!hasStockInMagazzino(costume.taglie_stock)}
          >
            Prenota
          </Button>
        )}
        {canManage && onEdit && (
          <Button variant="contained" startIcon={<EditIcon />} onClick={() => onEdit(costume)}>
            Modifica
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
}
