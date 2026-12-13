import { useState } from 'react';
import {
  AppBar,
  Toolbar,
  Typography,
  Button,
  Box,
  Stack,
  IconButton,
  Menu,
  MenuItem,
  ListItemIcon,
  ListItemText,
  Divider,
} from '@mui/material';
import AccountCircleOutlinedIcon from '@mui/icons-material/AccountCircleOutlined';
import KeyOutlinedIcon from '@mui/icons-material/KeyOutlined';
import LogoutIcon from '@mui/icons-material/Logout';
import { Link as RouterLink, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../../hooks/UseAuth';
import CambiaPasswordDialog from '../auth/CambiaPasswordDialog';

const navLinkSx = (active: boolean) => ({
  color: active ? 'primary.main' : 'text.primary',
  fontWeight: active ? 600 : 500,
  textTransform: 'none' as const,
});

export default function Navbar() {
  const { user, logout, isAuthenticated, canManageUsers } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [menuAnchor, setMenuAnchor] = useState<null | HTMLElement>(null);
  const [passwordOpen, setPasswordOpen] = useState(false);

  if (!isAuthenticated) {
    return null;
  }

  const handleLogout = () => {
    setMenuAnchor(null);
    logout();
    navigate('/login', { replace: true });
  };

  return (
    <>
      <AppBar
        position="sticky"
        color="inherit"
        elevation={0}
        sx={{ borderBottom: 1, borderColor: 'divider', bgcolor: 'background.paper' }}
      >
        <Toolbar sx={{ gap: 2, flexWrap: 'wrap' }}>
          <Typography
            variant="h6"
            component={RouterLink}
            to="/"
            sx={{
              color: 'primary.main',
              textDecoration: 'none',
              fontFamily: '"Libre Baskerville", Georgia, serif',
              fontWeight: 700,
              mr: 1,
            }}
          >
            Wardrobe
          </Typography>

          <Stack direction="row" spacing={1} sx={{ flexGrow: 1 }} useFlexGap flexWrap="wrap">
            <Button component={RouterLink} to="/" sx={navLinkSx(location.pathname === '/')}>
              Home
            </Button>
            <Button
              component={RouterLink}
              to="/costumi"
              sx={navLinkSx(location.pathname.startsWith('/costumi'))}
            >
              Database Costumi
            </Button>
            <Button
              component={RouterLink}
              to="/prenotazioni"
              sx={navLinkSx(location.pathname.startsWith('/prenotazioni'))}
            >
              Prenotazioni
            </Button>
            <Button
              component={RouterLink}
              to="/liste"
              sx={navLinkSx(location.pathname.startsWith('/liste'))}
            >
              Liste
            </Button>
            <Button
              component={RouterLink}
              to="/guida"
              sx={navLinkSx(location.pathname.startsWith('/guida'))}
            >
              Guida
            </Button>
            {canManageUsers && (
              <Button
                component={RouterLink}
                to="/utenti"
                sx={navLinkSx(location.pathname.startsWith('/utenti'))}
              >
                Utenti
              </Button>
            )}
          </Stack>

          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
            <IconButton
              aria-label="Menu profilo"
              onClick={(e) => setMenuAnchor(e.currentTarget)}
              size="small"
            >
              <AccountCircleOutlinedIcon />
            </IconButton>
            {user && (
              <Typography
                variant="body2"
                color="text.secondary"
                sx={{ display: { xs: 'none', sm: 'block' } }}
              >
                {user.username}
              </Typography>
            )}
            <Menu
              anchorEl={menuAnchor}
              open={Boolean(menuAnchor)}
              onClose={() => setMenuAnchor(null)}
              anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
              transformOrigin={{ vertical: 'top', horizontal: 'right' }}
            >
              {user && (
                <MenuItem disabled sx={{ opacity: 1 }}>
                  <ListItemText
                    primary={user.username}
                    secondary={user.ruolo_label || undefined}
                  />
                </MenuItem>
              )}
              <Divider />
              <MenuItem
                onClick={() => {
                  setMenuAnchor(null);
                  setPasswordOpen(true);
                }}
              >
                <ListItemIcon>
                  <KeyOutlinedIcon fontSize="small" />
                </ListItemIcon>
                <ListItemText>Cambia password</ListItemText>
              </MenuItem>
              <MenuItem onClick={handleLogout}>
                <ListItemIcon>
                  <LogoutIcon fontSize="small" />
                </ListItemIcon>
                <ListItemText>Logout</ListItemText>
              </MenuItem>
            </Menu>
          </Box>
        </Toolbar>
      </AppBar>

      <CambiaPasswordDialog open={passwordOpen} onClose={() => setPasswordOpen(false)} />
    </>
  );
}
