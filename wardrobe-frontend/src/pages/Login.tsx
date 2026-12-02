import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { useNavigate, useLocation, Navigate } from 'react-router-dom';
import {
  Container,
  Typography,
  TextField,
  Button,
  Box,
  CircularProgress,
  Alert,
} from '@mui/material';
import { isAxiosError } from 'axios';
import { useAuth } from '../hooks/UseAuth';
import { checkHealth } from '../services/health';

const HEALTH_RETRY_MS = 4000;
const HEALTH_DEADLINE_MS = 105_000;
const WAKE_MESSAGE = 'Il server si sta avviando, può volerci circa un minuto…';
const UNREACHABLE_MESSAGE = 'Il server non risponde, riprova più tardi';

type ServerStatus = 'checking' | 'ready' | 'waking' | 'unreachable';

function isServerUnavailableError(err: unknown): boolean {
  if (!isAxiosError(err)) return false;
  if (!err.response) return true;
  return err.response.status >= 500;
}

export default function Login() {
  const { login, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname || '/';

  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [serverStatus, setServerStatus] = useState<ServerStatus>('checking');
  const [healthEpoch, setHealthEpoch] = useState(0);

  const restartHealthWatch = useCallback(() => {
    setError(null);
    setServerStatus('waking');
    setHealthEpoch((n) => n + 1);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const startedAt = Date.now();
    let timer: ReturnType<typeof setTimeout> | undefined;

    const poll = async () => {
      try {
        await checkHealth();
        if (cancelled) return;
        setServerStatus('ready');
      } catch {
        if (cancelled) return;
        if (Date.now() - startedAt >= HEALTH_DEADLINE_MS) {
          setServerStatus('unreachable');
          return;
        }
        setServerStatus('waking');
        timer = setTimeout(() => {
          void poll();
        }, HEALTH_RETRY_MS);
      }
    };

    void poll();

    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [healthEpoch]);

  if (isAuthenticated) {
    return <Navigate to={from} replace />;
  }

  const serverBusy = serverStatus === 'checking' || serverStatus === 'waking';
  const loginDisabled = loading || serverBusy;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();

    if (serverStatus !== 'ready') {
      restartHealthWatch();
      return;
    }

    if (!username || !password) {
      setError('Username e password obbligatori');
      return;
    }

    setLoading(true);
    setError(null);

    try {
      await login(username, password);
      navigate(from, { replace: true });
    } catch (err: unknown) {
      if (isServerUnavailableError(err)) {
        restartHealthWatch();
      } else if (isAxiosError(err) && (err.response?.status === 400 || err.response?.status === 401)) {
        setError('Credenziali non valide');
      } else if (isAxiosError(err)) {
        setError(err.response?.data?.detail || 'Credenziali non valide');
      } else {
        setError('Credenziali non valide');
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <Container maxWidth="sm" sx={{ mt: 8, mb: 8 }}>
      <Typography variant="h4" gutterBottom align="center" color="primary">
        Wardrobe App
      </Typography>

      <Box
        component="form"
        onSubmit={handleSubmit}
        sx={{
          maxWidth: 400,
          mx: 'auto',
          display: 'flex',
          flexDirection: 'column',
          gap: 3,
          p: 4,
          boxShadow: 3,
          borderRadius: 2,
          bgcolor: 'background.paper',
        }}
      >
        <TextField
          label="Username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          fullWidth
          variant="outlined"
          autoComplete="username"
          disabled={serverBusy}
        />
        <TextField
          label="Password"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          fullWidth
          variant="outlined"
          autoComplete="current-password"
          disabled={serverBusy}
        />

        {serverBusy && (
          <Alert severity="info" icon={<CircularProgress size={20} color="inherit" />}>
            {WAKE_MESSAGE}
          </Alert>
        )}

        {serverStatus === 'unreachable' && (
          <Alert severity="warning">{UNREACHABLE_MESSAGE}</Alert>
        )}

        {error && <Alert severity="error">{error}</Alert>}

        <Button
          type="submit"
          variant="contained"
          color="primary"
          disabled={loginDisabled}
          fullWidth
          size="large"
        >
          {loading ? <CircularProgress size={24} color="inherit" /> : 'Login'}
        </Button>
      </Box>
    </Container>
  );
}
