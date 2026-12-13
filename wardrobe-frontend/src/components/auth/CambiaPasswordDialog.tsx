import { useState } from 'react';
import {
  Alert,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  IconButton,
  Stack,
  TextField,
} from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import { isAxiosError } from 'axios';
import { cambiaPassword } from '../../services/utenti';

interface CambiaPasswordDialogProps {
  open: boolean;
  onClose: () => void;
}

function errorMessage(err: unknown): string {
  if (isAxiosError(err)) {
    const data = err.response?.data as Record<string, unknown> | undefined;
    if (data?.current_password) {
      const v = data.current_password;
      return Array.isArray(v) ? String(v[0]) : String(v);
    }
    if (data?.new_password) {
      const v = data.new_password;
      return Array.isArray(v) ? String(v[0]) : String(v);
    }
    if (data?.detail) return String(data.detail);
  }
  return 'Impossibile aggiornare la password.';
}

export default function CambiaPasswordDialog({ open, onClose }: CambiaPasswordDialogProps) {
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const reset = () => {
    setCurrentPassword('');
    setNewPassword('');
    setConfirmPassword('');
    setError(null);
    setSuccess(false);
    setSaving(false);
  };

  const handleClose = () => {
    reset();
    onClose();
  };

  const handleSubmit = async () => {
    setError(null);
    if (!currentPassword || !newPassword) {
      setError('Compila tutti i campi.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('La nuova password e la conferma non coincidono.');
      return;
    }
    setSaving(true);
    try {
      await cambiaPassword(currentPassword, newPassword);
      setSuccess(true);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onClose={handleClose} fullWidth maxWidth="xs">
      <DialogTitle sx={{ pr: 6 }}>
        Cambia password
        <IconButton
          aria-label="Chiudi"
          onClick={handleClose}
          sx={{ position: 'absolute', right: 8, top: 8 }}
        >
          <CloseIcon />
        </IconButton>
      </DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          {success && <Alert severity="success">Password aggiornata.</Alert>}
          <TextField
            label="Password attuale"
            type="password"
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
            fullWidth
            autoComplete="current-password"
          />
          <TextField
            label="Nuova password"
            type="password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            fullWidth
            autoComplete="new-password"
          />
          <TextField
            label="Conferma nuova password"
            type="password"
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
            fullWidth
            autoComplete="new-password"
          />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={handleClose}>Annulla</Button>
        <Button variant="contained" onClick={() => void handleSubmit()} disabled={saving}>
          Salva
        </Button>
      </DialogActions>
    </Dialog>
  );
}
