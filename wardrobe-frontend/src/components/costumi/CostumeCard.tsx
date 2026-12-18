import {
  Button,
  Card,
  CardActionArea,
  CardActions,
  CardContent,
  CardMedia,
  Chip,
  Stack,
  Typography,
  Box,
  Skeleton,
} from '@mui/material';
import PlaylistAddIcon from '@mui/icons-material/PlaylistAdd';
import type { Costume } from '../../types';
import {
  categoriaLabel,
  formatTaglieStock,
  prestitoBadgeLabel,
} from '../../constants/costumi';
import { PLACEHOLDER_IMAGE } from '../../constants/immagine';
import { useCostumeImageUrl } from '../../hooks/useCostumeImageUrl';

interface CostumeCardProps {
  costume: Costume;
  onClick: (costume: Costume) => void;
  onAggiungiALista?: (costume: Costume) => void;
  categoriaLabels?: Record<string, string> | null;
}

export default function CostumeCard({
  costume,
  onClick,
  onAggiungiALista,
  categoriaLabels,
}: CostumeCardProps) {
  const { url, loading } = useCostumeImageUrl(costume.id, costume.has_immagine);
  const taglieLabel = formatTaglieStock(costume.taglie_stock);
  const prestitoBadge = prestitoBadgeLabel(costume.stato_prestito);
  const tags = costume.tags ?? [];
  const custodia = [
    costume.codice_armadio?.trim() ? `Armadio ${costume.codice_armadio.trim()}` : '',
    costume.luogo_custodia?.trim() ?? '',
  ]
    .filter(Boolean)
    .join(' · ');

  return (
    <Card
      elevation={0}
      sx={{
        height: '100%',
        border: 1,
        borderColor: 'divider',
        display: 'flex',
        flexDirection: 'column',
        transition: 'transform 0.2s ease, box-shadow 0.2s ease',
        '&:hover': {
          transform: 'translateY(-2px)',
          boxShadow: 3,
        },
      }}
    >
      <CardActionArea
        onClick={() => onClick(costume)}
        sx={{ flexGrow: 1, alignItems: 'stretch', display: 'flex', flexDirection: 'column' }}
      >
        {loading && costume.has_immagine ? (
          <Skeleton variant="rectangular" height={220} animation="wave" />
        ) : (
          <CardMedia
            component="img"
            height="220"
            image={url || PLACEHOLDER_IMAGE}
            alt={costume.nome}
            sx={{ objectFit: 'cover', bgcolor: 'grey.200' }}
            onError={(e) => {
              const img = e.currentTarget;
              if (img.src !== PLACEHOLDER_IMAGE) img.src = PLACEHOLDER_IMAGE;
            }}
          />
        )}
        <CardContent sx={{ flexGrow: 1, width: '100%' }}>
          <Typography variant="overline" color="text.secondary" sx={{ letterSpacing: 0.6 }}>
            {costume.codice}
          </Typography>
          <Typography variant="h6" component="h2" sx={{ lineHeight: 1.25, mb: 1 }}>
            {costume.nome}
          </Typography>
          <Stack direction="row" spacing={0.75} useFlexGap sx={{ flexWrap: 'wrap', mb: 1.5 }}>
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
            {tags.slice(0, 3).map((tag) => (
              <Chip key={tag.id} size="small" label={tag.nome} variant="outlined" />
            ))}
            {tags.length > 3 && (
              <Chip size="small" label={`+${tags.length - 3}`} variant="outlined" />
            )}
          </Stack>
          <Box>
            <Typography variant="caption" color="text.secondary" component="span">
              Taglie in magazzino:{' '}
            </Typography>
            {taglieLabel ? (
              <Typography variant="caption" color="text.secondary" component="span">
                {taglieLabel}
              </Typography>
            ) : (
              <Typography variant="caption" color="error" component="span">
                Non disponibile
              </Typography>
            )}
          </Box>
          {custodia && (
            <Typography
              variant="body2"
              color="text.secondary"
              sx={{
                mt: 1,
                lineHeight: 1.35,
                display: '-webkit-box',
                WebkitLineClamp: 2,
                WebkitBoxOrient: 'vertical',
                overflow: 'hidden',
              }}
            >
              {custodia}
            </Typography>
          )}
        </CardContent>
      </CardActionArea>
      {onAggiungiALista && (
        <CardActions sx={{ px: 1.5, pb: 1.5, pt: 0 }}>
          <Button
            size="small"
            startIcon={<PlaylistAddIcon />}
            onClick={(e) => {
              e.stopPropagation();
              onAggiungiALista(costume);
            }}
            fullWidth
            sx={{ justifyContent: { xs: 'center', sm: 'flex-start' } }}
          >
            Aggiungi a lista
          </Button>
        </CardActions>
      )}
    </Card>
  );
}
