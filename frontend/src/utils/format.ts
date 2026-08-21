export function normalizeMac(mac: string): string {
  const characters = mac.replace(/[^a-fA-F0-9]/g, "").toUpperCase();
  if (characters.length !== 12) return mac.toUpperCase();
  return characters.match(/.{2}/g)?.join(":") ?? mac.toUpperCase();
}

export function formatDateTime(value: string | null): string {
  if (!value) return "Neznámé";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Neznámé";
  return new Intl.DateTimeFormat("cs-CZ", {
    dateStyle: "short",
    timeStyle: "medium",
  }).format(date);
}

export function formatRelativeTime(value: string | null): string {
  if (!value) return "nikdy";
  const timestamp = new Date(value).getTime();
  if (Number.isNaN(timestamp)) return "neznámo";

  const deltaSeconds = Math.round((timestamp - Date.now()) / 1_000);
  const formatter = new Intl.RelativeTimeFormat("cs-CZ", { numeric: "auto" });

  if (Math.abs(deltaSeconds) < 60) return formatter.format(deltaSeconds, "second");
  const deltaMinutes = Math.round(deltaSeconds / 60);
  if (Math.abs(deltaMinutes) < 60) return formatter.format(deltaMinutes, "minute");
  const deltaHours = Math.round(deltaMinutes / 60);
  if (Math.abs(deltaHours) < 24) return formatter.format(deltaHours, "hour");
  return formatter.format(Math.round(deltaHours / 24), "day");
}

export function formatBand(value: string | null): string {
  if (!value) return "—";
  return value
    .replace(/2\.4_?ghz/gi, "2,4 GHz")
    .replace(/5_?ghz/gi, "5 GHz")
    .replace(/6_?ghz/gi, "6 GHz")
    .replace(/^2\.4$/i, "2,4 GHz");
}

export function formatLinkRate(value: number | null | undefined): string {
  return value == null ? "—" : `${value.toLocaleString("cs-CZ")} Mb/s`;
}
