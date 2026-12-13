import { useEffect, useState } from 'react';
import { fetchCostumeFotoBlob } from '../services/costumi';

/** Object URL for a single FotoCostume blob; revoked on cleanup. */
export function useCostumeFotoUrl(
  costumeId: number | null | undefined,
  fotoId: number | null | undefined,
): { url: string | null; loading: boolean } {
  const [url, setUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!costumeId || !fotoId) {
      setUrl(null);
      setLoading(false);
      return;
    }

    let cancelled = false;
    let objectUrl: string | undefined;
    setLoading(true);
    setUrl(null);

    void fetchCostumeFotoBlob(costumeId, fotoId)
      .then((blob) => {
        const next = URL.createObjectURL(blob);
        if (cancelled) {
          URL.revokeObjectURL(next);
          return;
        }
        objectUrl = next;
        setUrl(next);
      })
      .catch((err: unknown) => {
        console.error('Errore caricamento foto costume', err);
        if (!cancelled) setUrl(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [costumeId, fotoId]);

  return { url, loading };
}
