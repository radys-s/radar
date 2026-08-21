import { formatRelativeTime } from "../utils/format";
import type { ReactNode } from "react";

interface PageHeaderProps {
  eyebrow?: string;
  title: string;
  description: string;
  action?: ReactNode;
  lastRefreshedAt?: number | null;
}

export function PageHeader({ eyebrow, title, description, action, lastRefreshedAt }: PageHeaderProps) {
  return (
    <header className="page-header">
      <div>
        {eyebrow && <span className="eyebrow">{eyebrow}</span>}
        <h1>{title}</h1>
        <p>{description}</p>
        {lastRefreshedAt && (
          <p className="last-refreshed">Poslední obnova {formatRelativeTime(new Date(lastRefreshedAt).toISOString())}</p>
        )}
      </div>
      {action && <div className="page-actions">{action}</div>}
    </header>
  );
}
