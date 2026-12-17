import { useEffect, useState } from 'react';
import { Alert, Box } from '@mui/material';
import { useLocation } from 'react-router-dom';
import {
  SERVER_WAKE_MESSAGE,
  subscribeServerWake,
  type ServerWakePhase,
} from '../../services/serverWake';

export default function ServerWakeBanner() {
  const location = useLocation();
  const [phase, setPhase] = useState<ServerWakePhase>('idle');

  useEffect(() => subscribeServerWake(setPhase), []);

  if (phase !== 'waking' || location.pathname === '/login') return null;

  return (
    <Box sx={{ px: { xs: 2, sm: 3 }, pt: 2 }}>
      <Alert severity="info">{SERVER_WAKE_MESSAGE}</Alert>
    </Box>
  );
}
