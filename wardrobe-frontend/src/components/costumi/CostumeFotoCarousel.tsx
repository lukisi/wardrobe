import { useEffect, useRef, useState } from 'react';
import { Box, CircularProgress, IconButton, Stack, Typography } from '@mui/material';
import ChevronLeftIcon from '@mui/icons-material/ChevronLeft';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import type { FotoCostume } from '../../types';
import { useCostumeFotoUrl } from '../../hooks/useCostumeFotoUrl';

interface CostumeFotoCarouselProps {
  costumeId: number;
  foto: FotoCostume[];
  costumeNome: string;
  height?: number | { xs?: number; sm?: number };
}

function Slide({
  costumeId,
  fotoId,
  alt,
  active,
}: {
  costumeId: number;
  fotoId: number;
  alt: string;
  active: boolean;
}) {
  const { url, loading } = useCostumeFotoUrl(active ? costumeId : null, active ? fotoId : null);

  return (
    <Box
      sx={{
        flex: '0 0 100%',
        scrollSnapAlign: 'start',
        minHeight: '100%',
        display: 'grid',
        placeItems: 'center',
        bgcolor: 'grey.200',
      }}
    >
      {loading || !url ? (
        <CircularProgress size={28} />
      ) : (
        <Box
          component="img"
          src={url}
          alt={alt}
          sx={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            display: 'block',
          }}
        />
      )}
    </Box>
  );
}

/**
 * Gallery with CSS scroll-snap (native swipe on mobile) + prev/next on desktop.
 */
export default function CostumeFotoCarousel({
  costumeId,
  foto,
  costumeNome,
  height = { xs: 280, sm: 320 },
}: CostumeFotoCarouselProps) {
  const scrollerRef = useRef<HTMLDivElement | null>(null);
  const [index, setIndex] = useState(0);
  const ordered = [...foto].sort((a, b) => a.ordine - b.ordine || a.id - b.id);

  const fotoKey = ordered.map((f) => f.id).join(',');
  useEffect(() => {
    setIndex(0);
    const el = scrollerRef.current;
    if (el) el.scrollTo({ left: 0 });
  }, [costumeId, fotoKey]);

  const syncIndex = () => {
    const el = scrollerRef.current;
    if (!el || ordered.length === 0) return;
    const next = Math.round(el.scrollLeft / Math.max(el.clientWidth, 1));
    setIndex(Math.min(Math.max(next, 0), ordered.length - 1));
  };

  const goTo = (next: number) => {
    const el = scrollerRef.current;
    if (!el) return;
    const clamped = Math.min(Math.max(next, 0), ordered.length - 1);
    el.scrollTo({ left: clamped * el.clientWidth, behavior: 'smooth' });
    setIndex(clamped);
  };

  if (ordered.length === 0) {
    return (
      <Box
        sx={{
          width: '100%',
          height,
          borderRadius: 2,
          bgcolor: 'grey.200',
          display: 'grid',
          placeItems: 'center',
          color: 'text.secondary',
        }}
      >
        Nessuna immagine
      </Box>
    );
  }

  return (
    <Box sx={{ width: '100%', position: 'relative' }}>
      <Box
        ref={scrollerRef}
        onScroll={syncIndex}
        sx={{
          display: 'flex',
          overflowX: 'auto',
          scrollSnapType: 'x mandatory',
          WebkitOverflowScrolling: 'touch',
          scrollbarWidth: 'none',
          '&::-webkit-scrollbar': { display: 'none' },
          height,
          borderRadius: 2,
          bgcolor: 'grey.200',
        }}
      >
        {ordered.map((f, i) => (
          <Slide
            key={f.id}
            costumeId={costumeId}
            fotoId={f.id}
            alt={`${costumeNome} — foto ${i + 1}`}
            active={Math.abs(i - index) <= 1}
          />
        ))}
      </Box>

      {ordered.length > 1 && (
        <>
          <IconButton
            aria-label="foto precedente"
            size="small"
            onClick={() => goTo(index - 1)}
            disabled={index <= 0}
            sx={{
              display: { xs: 'none', sm: 'inline-flex' },
              position: 'absolute',
              left: 4,
              top: '50%',
              transform: 'translateY(-50%)',
              bgcolor: 'background.paper',
              boxShadow: 1,
              '&:hover': { bgcolor: 'background.paper' },
            }}
          >
            <ChevronLeftIcon />
          </IconButton>
          <IconButton
            aria-label="foto successiva"
            size="small"
            onClick={() => goTo(index + 1)}
            disabled={index >= ordered.length - 1}
            sx={{
              display: { xs: 'none', sm: 'inline-flex' },
              position: 'absolute',
              right: 4,
              top: '50%',
              transform: 'translateY(-50%)',
              bgcolor: 'background.paper',
              boxShadow: 1,
              '&:hover': { bgcolor: 'background.paper' },
            }}
          >
            <ChevronRightIcon />
          </IconButton>
          <Stack
            direction="row"
            spacing={0.75}
            justifyContent="center"
            sx={{ mt: 1 }}
          >
            {ordered.map((f, i) => (
              <Box
                key={f.id}
                component="button"
                type="button"
                aria-label={`vai alla foto ${i + 1}`}
                onClick={() => goTo(i)}
                sx={{
                  width: 8,
                  height: 8,
                  borderRadius: '50%',
                  border: 0,
                  p: 0,
                  cursor: 'pointer',
                  bgcolor: i === index ? 'primary.main' : 'grey.400',
                }}
              />
            ))}
          </Stack>
          <Typography variant="caption" color="text.secondary" display="block" textAlign="center">
            {index + 1} / {ordered.length}
            {ordered[index]?.is_principale ? ' · principale' : ''}
          </Typography>
        </>
      )}
    </Box>
  );
}
