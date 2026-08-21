import type { ReactNode } from "react";
import type { ApiResource } from "../hooks/useApiResource";
import { RefreshIcon } from "./icons";

interface AsyncStateProps<T> {
  resource: ApiResource<T>;
  children: (data: T) => ReactNode;
  loadingLabel?: string;
}

export function AsyncState<T>({
  resource,
  children,
  loadingLabel = "Načítám data…",
}: AsyncStateProps<T>) {
  if (resource.loading && resource.data === null) {
    return (
      <div className="state-panel" aria-live="polite">
        <span className="spinner" aria-hidden="true" />
        <p>{loadingLabel}</p>
      </div>
    );
  }

  if (resource.error && resource.data === null) {
    return (
      <div className="state-panel state-panel-error" role="alert">
        <span className="state-symbol">!</span>
        <div>
          <strong>Data se nepodařilo načíst</strong>
          <p>{resource.error.message}</p>
        </div>
        <button className="button button-secondary" onClick={resource.reload} type="button">
          <RefreshIcon /> Zkusit znovu
        </button>
      </div>
    );
  }

  if (resource.data === null) return null;
  return <>{children(resource.data)}</>;
}

interface EmptyStateProps {
  title: string;
  description: string;
  action?: ReactNode;
}

export function EmptyState({ title, description, action }: EmptyStateProps) {
  return (
    <div className="empty-state">
      <span className="empty-orbit" aria-hidden="true"><span /></span>
      <h3>{title}</h3>
      <p>{description}</p>
      {action}
    </div>
  );
}
