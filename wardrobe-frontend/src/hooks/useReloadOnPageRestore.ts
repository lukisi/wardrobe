import { useEffect, useRef } from 'react';

/**
 * Safari su iPhone può ripristinare la pagina dalla bfcache senza rifare
 * il mount di React: i dati restano quelli del momento in cui la scheda è stata congelata.
 */
export function useReloadOnPageRestore(reload: () => void) {
  const reloadRef = useRef(reload);

  useEffect(() => {
    reloadRef.current = reload;
  }, [reload]);

  useEffect(() => {
    const onPageShow = (event: PageTransitionEvent) => {
      if (event.persisted) reloadRef.current();
    };
    window.addEventListener('pageshow', onPageShow);
    return () => window.removeEventListener('pageshow', onPageShow);
  }, []);
}
