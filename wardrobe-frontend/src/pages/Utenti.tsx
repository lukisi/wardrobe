import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Box,
  Button,
  Chip,
  CircularProgress,
  Container,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Divider,
  FormControlLabel,
  IconButton,
  MenuItem,
  Stack,
  Switch,
  TextField,
  Typography,
} from '@mui/material';
import AddIcon from '@mui/icons-material/Add';
import CloseIcon from '@mui/icons-material/Close';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import EditOutlinedIcon from '@mui/icons-material/EditOutlined';
import KeyOutlinedIcon from '@mui/icons-material/KeyOutlined';
import { isAxiosError } from 'axios';
import { Navigate } from 'react-router-dom';
import { RUOLO_FALLBACK_LEGENDA, RUOLO_OPTIONS } from '../constants/ruoli';
import { useReloadOnPageRestore } from '../hooks/useReloadOnPageRestore';
import { useAuth } from '../hooks/UseAuth';
import {
  createUtente,
  fetchRuoliLegenda,
  fetchUtenti,
  generaPassword,
  reimpostaPassword,
  updateUtente,
} from '../services/utenti';
import type { RuoloLegenda, UserRole, Utente } from '../types';

interface FormState {
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  ruolo: UserRole;
  password: string;
  is_active: boolean;
}

const emptyForm = (): FormState => ({
  username: '',
  first_name: '',
  last_name: '',
  email: '',
  ruolo: 'collaboratore',
  password: '',
  is_active: true,
});

function apiErrorMessage(err: unknown): string {
  if (isAxiosError(err)) {
    const data = err.response?.data as Record<string, unknown> | undefined;
    if (!data) return 'Operazione non riuscita.';
    if (typeof data.detail === 'string') return data.detail;
    if (Array.isArray(data.non_field_errors)) return String(data.non_field_errors[0]);
    for (const key of Object.keys(data)) {
      const value = data[key];
      if (Array.isArray(value) && value.length) return String(value[0]);
      if (typeof value === 'string') return value;
    }
  }
  return 'Operazione non riuscita.';
}

export default function Utenti() {
  const { canManageUsers, user: me } = useAuth();
  const [items, setItems] = useState<Utente[]>([]);
  const [legend, setLegend] = useState<RuoloLegenda[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Utente | null>(null);
  const [form, setForm] = useState<FormState>(emptyForm);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [revealedPassword, setRevealedPassword] = useState<string | null>(null);
  const [passwordDialogTitle, setPasswordDialogTitle] = useState('Password');
  const [copied, setCopied] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [users, ruoli] = await Promise.all([fetchUtenti(), fetchRuoliLegenda()]);
      setItems(users);
      setLegend(ruoli);
    } catch (err: unknown) {
      console.error(err);
      if (isAxiosError(err) && err.response?.status === 403) {
        setError('Non hai il permesso di gestire gli utenti.');
      } else if (isAxiosError(err) && err.response?.status === 401) {
        setError('Sessione scaduta. Effettua nuovamente il login.');
      } else {
        setError('Errore nel caricamento degli utenti.');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!canManageUsers) return;
    void load();
  }, [canManageUsers, load]);

  useReloadOnPageRestore(() => {
    if (canManageUsers) void load();
  });

  const legendByRole = useMemo(() => {
    const map = { ...RUOLO_FALLBACK_LEGENDA } as Record<UserRole, string>;
    for (const row of legend) {
      map[row.ruolo] = row.descrizione;
    }
    return map;
  }, [legend]);

  if (!canManageUsers) {
    return <Navigate to="/" replace />;
  }

  const openCreate = () => {
    setEditing(null);
    setForm(emptyForm());
    setFormError(null);
    setFormOpen(true);
  };

  const openEdit = (utente: Utente) => {
    if (utente.is_privileged) return;
    setEditing(utente);
    setForm({
      username: utente.username,
      first_name: utente.first_name,
      last_name: utente.last_name,
      email: utente.email,
      ruolo: utente.ruolo,
      password: '',
      is_active: utente.is_active,
    });
    setFormError(null);
    setFormOpen(true);
  };

  const closeForm = () => {
    setFormOpen(false);
    setEditing(null);
    setFormError(null);
  };

  const handleGeneraPassword = async () => {
    try {
      const password = await generaPassword();
      setForm((prev) => ({ ...prev, password }));
    } catch (err) {
      setFormError(apiErrorMessage(err));
    }
  };

  const handleSave = async () => {
    setSaving(true);
    setFormError(null);
    try {
      if (editing) {
        await updateUtente(editing.id, {
          username: form.username.trim(),
          first_name: form.first_name.trim(),
          last_name: form.last_name.trim(),
          email: form.email.trim(),
          ruolo: form.ruolo,
          is_active: form.is_active,
        });
        closeForm();
        await load();
      } else {
        const created = await createUtente({
          username: form.username.trim(),
          first_name: form.first_name.trim(),
          last_name: form.last_name.trim(),
          email: form.email.trim(),
          ruolo: form.ruolo,
          password: form.password.trim() || undefined,
          is_active: form.is_active,
        });
        closeForm();
        await load();
        if (created.password) {
          setPasswordDialogTitle('Password iniziale');
          setRevealedPassword(created.password);
          setCopied(false);
        }
      }
    } catch (err) {
      setFormError(apiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const handleReimposta = async (utente: Utente) => {
    if (utente.is_privileged) return;
    const ok = window.confirm(
      `Reimpostare la password di ${utente.username}? Verrà generata una nuova password leggibile.`,
    );
    if (!ok) return;
    try {
      const result = await reimpostaPassword(utente.id);
      setPasswordDialogTitle(`Nuova password per ${utente.username}`);
      setRevealedPassword(result.password);
      setCopied(false);
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  };

  const handleToggleActive = async (utente: Utente) => {
    if (utente.is_privileged) return;
    if (me?.id === utente.id && utente.is_active) {
      setError('Non puoi disattivare il tuo stesso account.');
      return;
    }
    try {
      await updateUtente(utente.id, { is_active: !utente.is_active });
      await load();
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  };

  const copyPassword = async () => {
    if (!revealedPassword) return;
    try {
      await navigator.clipboard.writeText(revealedPassword);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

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
            Utenti
          </Typography>
          <Typography variant="body2" color="text.secondary">
            Crea account, assegna un ruolo e reimposta le password.
          </Typography>
        </Box>
        <Button variant="contained" startIcon={<AddIcon />} onClick={openCreate}>
          Nuovo utente
        </Button>
      </Stack>

      <Box
        sx={{
          mb: 3,
          p: 2,
          borderRadius: 2,
          border: 1,
          borderColor: 'divider',
          bgcolor: 'background.paper',
        }}
      >
        <Typography variant="subtitle1" sx={{ mb: 1, fontWeight: 600 }}>
          Legenda ruoli
        </Typography>
        <Stack spacing={1.25}>
          {RUOLO_OPTIONS.map((role) => (
            <Box key={role.value}>
              <Typography variant="body2" fontWeight={600}>
                {role.label}
              </Typography>
              <Typography variant="body2" color="text.secondary">
                {legendByRole[role.value]}
              </Typography>
            </Box>
          ))}
        </Stack>
      </Box>

      {error && (
        <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>
          {error}
        </Alert>
      )}

      {loading ? (
        <Box sx={{ display: 'grid', placeItems: 'center', py: 8 }}>
          <CircularProgress />
        </Box>
      ) : (
        <Stack spacing={1.5}>
          {items.map((utente) => (
            <Box
              key={utente.id}
              sx={{
                p: 2,
                borderRadius: 2,
                border: 1,
                borderColor: 'divider',
                bgcolor: utente.is_active ? 'background.paper' : 'action.hover',
              }}
            >
              <Stack
                direction={{ xs: 'column', sm: 'row' }}
                spacing={1.5}
                justifyContent="space-between"
                alignItems={{ xs: 'stretch', sm: 'flex-start' }}
              >
                <Box sx={{ minWidth: 0 }}>
                  <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                    <Typography variant="subtitle1" fontWeight={600}>
                      {[utente.first_name, utente.last_name].filter(Boolean).join(' ') ||
                        utente.username}
                    </Typography>
                    <Chip
                      size="small"
                      label={utente.ruolo_label}
                      color={
                        utente.ruolo === 'amministratore'
                          ? 'primary'
                          : utente.ruolo === 'gestore_costumi'
                            ? 'secondary'
                            : 'default'
                      }
                    />
                    {!utente.is_active && <Chip size="small" label="Disattivato" />}
                    {utente.is_privileged && (
                      <Chip size="small" variant="outlined" label="Staff" />
                    )}
                  </Stack>
                  <Typography variant="body2" color="text.secondary">
                    @{utente.username}
                    {utente.email ? ` · ${utente.email}` : ''}
                  </Typography>
                  <Typography variant="caption" color="text.secondary" display="block">
                    Nome: {utente.first_name || '—'} · Cognome: {utente.last_name || '—'}
                  </Typography>
                </Box>

                <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
                  <Button
                    size="small"
                    startIcon={<EditOutlinedIcon />}
                    disabled={utente.is_privileged}
                    onClick={() => openEdit(utente)}
                  >
                    Modifica
                  </Button>
                  <Button
                    size="small"
                    startIcon={<KeyOutlinedIcon />}
                    disabled={utente.is_privileged}
                    onClick={() => void handleReimposta(utente)}
                  >
                    Reimposta password
                  </Button>
                  <Button
                    size="small"
                    color={utente.is_active ? 'warning' : 'success'}
                    disabled={utente.is_privileged || me?.id === utente.id}
                    onClick={() => void handleToggleActive(utente)}
                  >
                    {utente.is_active ? 'Disattiva' : 'Riattiva'}
                  </Button>
                </Stack>
              </Stack>
            </Box>
          ))}
        </Stack>
      )}

      <Dialog open={formOpen} onClose={closeForm} fullWidth maxWidth="sm">
        <DialogTitle sx={{ pr: 6 }}>
          {editing ? 'Modifica utente' : 'Nuovo utente'}
          <IconButton
            aria-label="Chiudi"
            onClick={closeForm}
            sx={{ position: 'absolute', right: 8, top: 8 }}
          >
            <CloseIcon />
          </IconButton>
        </DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            {formError && <Alert severity="error">{formError}</Alert>}
            <TextField
              label="Username"
              value={form.username}
              onChange={(e) => setForm((p) => ({ ...p, username: e.target.value }))}
              required
              fullWidth
              autoComplete="off"
            />
            <Stack direction={{ xs: 'column', sm: 'row' }} spacing={2}>
              <TextField
                label="Nome"
                value={form.first_name}
                onChange={(e) => setForm((p) => ({ ...p, first_name: e.target.value }))}
                fullWidth
              />
              <TextField
                label="Cognome"
                value={form.last_name}
                onChange={(e) => setForm((p) => ({ ...p, last_name: e.target.value }))}
                fullWidth
              />
            </Stack>
            <TextField
              label="Email (opzionale)"
              type="email"
              value={form.email}
              onChange={(e) => setForm((p) => ({ ...p, email: e.target.value }))}
              fullWidth
            />
            <TextField
              select
              label="Ruolo"
              value={form.ruolo}
              onChange={(e) => setForm((p) => ({ ...p, ruolo: e.target.value as UserRole }))}
              fullWidth
              helperText={legendByRole[form.ruolo]}
            >
              {RUOLO_OPTIONS.map((opt) => (
                <MenuItem key={opt.value} value={opt.value}>
                  {opt.label}
                </MenuItem>
              ))}
            </TextField>
            {!editing && (
              <Stack spacing={1}>
                <TextField
                  label="Password iniziale"
                  value={form.password}
                  onChange={(e) => setForm((p) => ({ ...p, password: e.target.value }))}
                  fullWidth
                  helperText="Lascia vuoto per generarne una automaticamente al salvataggio."
                />
                <Button onClick={() => void handleGeneraPassword()} sx={{ alignSelf: 'flex-start' }}>
                  Genera password leggibile
                </Button>
              </Stack>
            )}
            <FormControlLabel
              control={
                <Switch
                  checked={form.is_active}
                  onChange={(e) => setForm((p) => ({ ...p, is_active: e.target.checked }))}
                  disabled={Boolean(editing && me?.id === editing.id)}
                />
              }
              label="Account attivo"
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={closeForm}>Annulla</Button>
          <Button variant="contained" onClick={() => void handleSave()} disabled={saving}>
            {editing ? 'Salva' : 'Crea'}
          </Button>
        </DialogActions>
      </Dialog>

      <Dialog
        open={Boolean(revealedPassword)}
        onClose={() => setRevealedPassword(null)}
        fullWidth
        maxWidth="xs"
      >
        <DialogTitle>{passwordDialogTitle}</DialogTitle>
        <DialogContent>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
            Copiala ora: non verrà più mostrata.
          </Typography>
          <Divider sx={{ mb: 1.5 }} />
          <Stack direction="row" spacing={1} alignItems="center">
            <Typography
              component="code"
              sx={{
                flex: 1,
                fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace',
                fontSize: '1.05rem',
                wordBreak: 'break-all',
              }}
            >
              {revealedPassword}
            </Typography>
            <IconButton aria-label="Copia password" onClick={() => void copyPassword()}>
              <ContentCopyIcon />
            </IconButton>
          </Stack>
          {copied && (
            <Alert severity="success" sx={{ mt: 2 }}>
              Copiata negli appunti.
            </Alert>
          )}
        </DialogContent>
        <DialogActions>
          <Button variant="contained" onClick={() => setRevealedPassword(null)}>
            Ho copiato
          </Button>
        </DialogActions>
      </Dialog>
    </Container>
  );
}
