interface StatusBadgeProps {
  active: boolean | null;
  activeLabel?: string;
  inactiveLabel?: string;
}

export function StatusBadge({
  active,
  activeLabel = "Aktivní",
  inactiveLabel = "Neaktivní",
}: StatusBadgeProps) {
  if (active === null) {
    return (
      <span className="status-badge" data-status="neutral">
        <span aria-hidden="true" />
        Neznámý stav
      </span>
    );
  }

  return (
    <span className="status-badge" data-status={active ? "positive" : "neutral"}>
      <span aria-hidden="true" />
      {active ? activeLabel : inactiveLabel}
    </span>
  );
}
