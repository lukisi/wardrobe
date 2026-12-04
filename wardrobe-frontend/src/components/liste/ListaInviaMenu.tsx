import { useMemo, useState } from 'react';
import {
  Button,
  ListItemIcon,
  ListItemText,
  Menu,
  MenuItem,
  Snackbar,
} from '@mui/material';
import ContentCopyIcon from '@mui/icons-material/ContentCopy';
import EmailOutlinedIcon from '@mui/icons-material/EmailOutlined';
import IosShareIcon from '@mui/icons-material/IosShare';
import SendOutlinedIcon from '@mui/icons-material/SendOutlined';
import WhatsAppIcon from '@mui/icons-material/WhatsApp';
import type { ListaShareSource } from '../../utils/listaShare';
import {
  buildListaShareText,
  buildMailtoShareUrl,
  buildWhatsAppShareUrl,
  canUseNativeShare,
  copyTextToClipboard,
  nativeShareLista,
} from '../../utils/listaShare';

type Props = {
  lista: ListaShareSource;
  disabled?: boolean;
};

export default function ListaInviaMenu({ lista, disabled }: Props) {
  const [anchorEl, setAnchorEl] = useState<null | HTMLElement>(null);
  const [toast, setToast] = useState<string | null>(null);
  const open = Boolean(anchorEl);
  const canShare = canUseNativeShare();

  const text = useMemo(() => buildListaShareText(lista), [lista]);
  const title = lista.nome.trim() || 'Lista';

  const handleClose = () => setAnchorEl(null);

  const handleWhatsApp = () => {
    handleClose();
    window.open(buildWhatsAppShareUrl(text), '_blank', 'noopener,noreferrer');
  };

  const handleEmail = () => {
    handleClose();
    window.location.href = buildMailtoShareUrl(title, text);
  };

  const handleNativeShare = async () => {
    handleClose();
    try {
      await nativeShareLista(title, text);
    } catch (err) {
      console.error(err);
      setToast('Condivisione non riuscita');
    }
  };

  const handleCopy = async () => {
    handleClose();
    try {
      await copyTextToClipboard(text);
      setToast('Testo copiato');
    } catch (err) {
      console.error(err);
      setToast('Copia non riuscita');
    }
  };

  return (
    <>
      <Button
        variant="outlined"
        startIcon={<SendOutlinedIcon />}
        disabled={disabled}
        onClick={(e) => setAnchorEl(e.currentTarget)}
        aria-haspopup="menu"
        aria-expanded={open ? 'true' : undefined}
      >
        Invia
      </Button>
      <Menu
        anchorEl={anchorEl}
        open={open}
        onClose={handleClose}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}
        transformOrigin={{ vertical: 'top', horizontal: 'left' }}
      >
        <MenuItem onClick={handleWhatsApp}>
          <ListItemIcon>
            <WhatsAppIcon fontSize="small" />
          </ListItemIcon>
          <ListItemText>WhatsApp</ListItemText>
        </MenuItem>
        <MenuItem onClick={handleEmail}>
          <ListItemIcon>
            <EmailOutlinedIcon fontSize="small" />
          </ListItemIcon>
          <ListItemText>Email</ListItemText>
        </MenuItem>
        {canShare && (
          <MenuItem onClick={() => void handleNativeShare()}>
            <ListItemIcon>
              <IosShareIcon fontSize="small" />
            </ListItemIcon>
            <ListItemText>Condividi</ListItemText>
          </MenuItem>
        )}
        <MenuItem onClick={() => void handleCopy()}>
          <ListItemIcon>
            <ContentCopyIcon fontSize="small" />
          </ListItemIcon>
          <ListItemText>Copia testo</ListItemText>
        </MenuItem>
      </Menu>
      <Snackbar
        open={Boolean(toast)}
        autoHideDuration={2500}
        onClose={() => setToast(null)}
        message={toast}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      />
    </>
  );
}
