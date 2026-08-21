import { useCallback, useEffect, useState } from "react";

export interface ApiResource<T> {
  data: T | null;
  error: Error | null;
  loading: boolean;
  reload: () => void;
  lastRefreshedAt: number | null;
}

export function useApiResource<T>(
  loader: (signal: AbortSignal) => Promise<T>,
): ApiResource<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState(true);
  const [reloadToken, setReloadToken] = useState(0);
  const [lastRefreshedAt, setLastRefreshedAt] = useState<number | null>(null);

  const reload = useCallback(() => {
    setReloadToken((value) => value + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      await Promise.resolve();
      if (controller.signal.aborted) return;
      setLoading(true);
      setError(null);

      try {
        const value = await loader(controller.signal);
        if (!controller.signal.aborted) {
          setData(value);
          setLastRefreshedAt(Date.now());
        }
      } catch (caught: unknown) {
        if (!controller.signal.aborted) {
          setError(
            caught instanceof Error
              ? caught
              : new Error("Při načítání dat nastala neznámá chyba."),
          );
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    void load();

    return () => controller.abort();
  }, [loader, reloadToken]);

  return { data, error, loading, reload, lastRefreshedAt };
}
