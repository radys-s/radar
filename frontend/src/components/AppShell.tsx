import { motion } from "motion/react";
import { useStaticMotion } from "../motion/useStaticMotion";
import type { ComponentType, ReactNode, SVGProps } from "react";
import type { AuthUserV1 } from "../api/types";
import {
  AccuracyIcon,
  AdminIcon,
  DeviceIcon,
  GuideIcon,
  HistoryIcon,
  LogoutIcon,
  MapIcon,
  OverviewIcon,
  RangeIcon,
  ZoneIcon,
  SourceIcon,
} from "./icons";

export type PageId = "overview" | "map" | "devices" | "range" | "zones" | "history" | "accuracy" | "source" | "guide" | "admin";

interface NavigationItem {
  id: PageId;
  label: string;
  icon: ComponentType<SVGProps<SVGSVGElement>>;
}

const baseNavigation: NavigationItem[] = [
  { id: "overview", label: "Přehled", icon: OverviewIcon },
  { id: "map", label: "Mapa sítě", icon: MapIcon },
  { id: "devices", label: "Zařízení", icon: DeviceIcon },
  { id: "range", label: "Dosah", icon: RangeIcon },
  { id: "zones", label: "Zóny", icon: ZoneIcon },
  { id: "history", label: "Historie", icon: HistoryIcon },
  { id: "accuracy", label: "Přesnost", icon: AccuracyIcon },
  { id: "source", label: "Zdroj dat", icon: SourceIcon },
  { id: "guide", label: "Návod", icon: GuideIcon },
];

interface AppShellProps {
  activePage: PageId;
  banner?: ReactNode;
  children: ReactNode;
  loggingOut: boolean;
  onNavigate: (page: PageId) => void;
  onLogout: () => void;
  user: AuthUserV1;
}

export function AppShell({ activePage, banner, children, loggingOut, onLogout, onNavigate, user }: AppShellProps) {
  const reducedMotion = useStaticMotion();
  const navigation = user.role === "admin"
    ? [...baseNavigation, { id: "admin" as const, label: "Admin", icon: AdminIcon }]
    : baseNavigation;

  return (
    <div className="app-shell" data-page={activePage}>
      <a className="skip-link" href="#main-content">Přeskočit na obsah</a>
      <aside className="sidebar">
        <div className="brand" aria-label="Radar — lokální Wi-Fi přehled">
          <span className="brand-mark" aria-hidden="true">
            <span className="brand-orbit brand-orbit-outer" />
            <span className="brand-orbit brand-orbit-inner" />
            <span className="brand-core" />
          </span>
          <span className="brand-copy">
            <strong>RADAR</strong>
            <small>síťový přehled</small>
          </span>
        </div>

        <nav className="primary-nav" aria-label="Hlavní navigace">
          <span className="nav-label">Navigace</span>
          {navigation.map(({ id, label, icon: Icon }, index) => (
            <button
              className="nav-item"
              data-active={activePage === id}
              key={id}
              onClick={() => onNavigate(id)}
              type="button"
              aria-current={activePage === id ? "page" : undefined}
            >
              {activePage === id && !reducedMotion && (
                <motion.span
                  className="nav-item-indicator"
                  layoutId="nav-indicator"
                  aria-hidden="true"
                  transition={{ type: "spring", stiffness: 420, damping: 38 }}
                />
              )}
              <Icon />
              <span>{label}</span>
              <small>{String(index + 1).padStart(2, "0")}</small>
            </button>
          ))}
        </nav>

      </aside>
      <main className="main-content" id="main-content">
        <div className="ambient-grid" aria-hidden="true" />
        <header className="utility-bar">
          <div className="instance-status">
            <span className="live-dot" aria-hidden="true" />
            <span>Radar běží</span>
            <code>127.0.0.1</code>
          </div>
          <div className="account-control">
            <span className="account-avatar" aria-hidden="true">
              {(user.display_name.trim()[0] || user.username[0] || "?").toUpperCase()}
            </span>
            <span className="account-copy">
              <strong>{user.display_name}</strong>
              <small>{user.role === "admin" ? "Admin" : "Uživatel"}</small>
            </span>
            <button
              aria-label="Odhlásit se"
              className="icon-button"
              disabled={loggingOut}
              onClick={onLogout}
              title="Odhlásit se"
              type="button"
            >
              <LogoutIcon />
            </button>
          </div>
        </header>
        {banner}
        {children}
      </main>
    </div>
  );
}
