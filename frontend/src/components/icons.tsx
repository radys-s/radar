import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement>;

function IconBase({ children, ...props }: IconProps) {
  return (
    <svg
      aria-hidden="true"
      fill="none"
      height="20"
      viewBox="0 0 24 24"
      width="20"
      {...props}
    >
      {children}
    </svg>
  );
}

export function OverviewIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M4 13h6V4H4v9Zm0 7h6v-4H4v4Zm10 0h6v-9h-6v9Zm0-16v4h6V4h-6Z" stroke="currentColor" strokeWidth="1.7" />
    </IconBase>
  );
}

export function DeviceIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <rect x="6" y="3" width="12" height="18" rx="2.5" stroke="currentColor" strokeWidth="1.7" />
      <path d="M10 17h4" stroke="currentColor" strokeLinecap="round" strokeWidth="1.7" />
    </IconBase>
  );
}

export function ZoneIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M4 5.5 10 3l4 2 6-2v15.5L14 21l-4-2-6 2V5.5Z" stroke="currentColor" strokeLinejoin="round" strokeWidth="1.7" />
      <path d="M10 3v16m4-14v16" stroke="currentColor" strokeWidth="1.7" />
    </IconBase>
  );
}

export function HistoryIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M4.6 8A8 8 0 1 1 4 14" stroke="currentColor" strokeLinecap="round" strokeWidth="1.7" />
      <path d="M4 4v4h4M12 7v5l3 2" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.7" />
    </IconBase>
  );
}

export function SourceIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M5 16.5a10 10 0 0 1 14 0M8 13a6 6 0 0 1 8 0m-5.5-3.5a2.5 2.5 0 0 1 3 0" stroke="currentColor" strokeLinecap="round" strokeWidth="1.7" />
      <circle cx="12" cy="19" r="1" fill="currentColor" />
    </IconBase>
  );
}

export function RangeIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <circle cx="12" cy="12" r="2" stroke="currentColor" strokeWidth="1.7" />
      <circle cx="12" cy="12" r="6" stroke="currentColor" strokeWidth="1.7" opacity=".65" />
      <circle cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="1.7" opacity=".35" />
    </IconBase>
  );
}

export function MapIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="1.7" opacity=".5" />
      <circle cx="12" cy="12" r="2" fill="currentColor" />
      <circle cx="17" cy="8" r="1.3" fill="currentColor" />
      <circle cx="7" cy="16" r="1.3" fill="currentColor" />
      <path d="M12 12l5-4M12 12l-5 4" stroke="currentColor" strokeLinecap="round" strokeWidth="1.4" />
    </IconBase>
  );
}

export function RefreshIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M19 7v5h-5M5 17v-5h5" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.7" />
      <path d="M18 12a6.5 6.5 0 0 0-11-4.7L5 9m1 3a6.5 6.5 0 0 0 11 4.7l2-1.7" stroke="currentColor" strokeLinecap="round" strokeWidth="1.7" />
    </IconBase>
  );
}

export function AccuracyIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <circle cx="12" cy="12" r="8" stroke="currentColor" strokeWidth="1.7" />
      <circle cx="12" cy="12" r="3.5" stroke="currentColor" strokeWidth="1.7" />
      <path d="M12 2v3m0 14v3M2 12h3m14 0h3" stroke="currentColor" strokeLinecap="round" strokeWidth="1.7" />
    </IconBase>
  );
}

export function GuideIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M5 4.5h10a3 3 0 0 1 3 3V20H8a3 3 0 0 1-3-3V4.5Z" stroke="currentColor" strokeLinejoin="round" strokeWidth="1.7" />
      <path d="M8 8h7M8 11.5h7M8 15h4" stroke="currentColor" strokeLinecap="round" strokeWidth="1.7" />
    </IconBase>
  );
}

export function AdminIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <circle cx="12" cy="8" r="3.5" stroke="currentColor" strokeWidth="1.7" />
      <path d="M5 20a7 7 0 0 1 14 0" stroke="currentColor" strokeLinecap="round" strokeWidth="1.7" />
    </IconBase>
  );
}

export function LogoutIcon(props: IconProps) {
  return (
    <IconBase {...props}>
      <path d="M10 5H6.5A2.5 2.5 0 0 0 4 7.5v9A2.5 2.5 0 0 0 6.5 19H10M14 8l4 4-4 4m4-4H9" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.7" />
    </IconBase>
  );
}
