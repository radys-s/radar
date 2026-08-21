import type { ApiResource } from "../hooks/useApiResource";

export function readyResource<T>(data: T): ApiResource<T> {
  return {
    data,
    error: null,
    loading: false,
    reload: vi.fn(),
    lastRefreshedAt: Date.now(),
  };
}
