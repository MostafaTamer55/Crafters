import { useCallback, useEffect, useRef, useState } from 'react';

/** Loads data on mount and on an interval; keeps the last good value on transient errors. */
export function usePoll<T>(fn: () => Promise<T>, ms = 15000) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const fnRef = useRef(fn);
  fnRef.current = fn;

  const reload = useCallback(async () => {
    try {
      setData(await fnRef.current());
      setError(null);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void reload();
    const id = window.setInterval(() => { if (!document.hidden) void reload(); }, ms);
    return () => window.clearInterval(id);
  }, [reload, ms]);

  return { data, error, loading, reload };
}
