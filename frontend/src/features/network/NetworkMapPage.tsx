import { useState, type CSSProperties } from "react";
import type { ActiveNetworkV1, DeviceV1, LocationEstimateV1, ZoneV1 } from "../../api/types";
import type { ApiResource } from "../../hooks/useApiResource";
import { AsyncState } from "../../components/AsyncState";
import { PageHeader } from "../../components/PageHeader";
import { Reveal } from "../../motion/Reveal";
import { formatRelativeTime } from "../../utils/format";
import { layoutNetwork } from "./networkLayout";

interface NetworkMapPageProps {
  devices: ApiResource<DeviceV1[]>;
  locations: ApiResource<LocationEstimateV1[]>;
  zones: ApiResource<ZoneV1[]>;
  activeNetwork: ApiResource<ActiveNetworkV1>;
}

const SECTOR_ACCENTS = ["#6f9a1f", "#1f9a82", "#c9801f", "#5864c9", "#c9496a"];

function accent(index: number): CSSProperties {
  return { "--sector-accent": SECTOR_ACCENTS[index % SECTOR_ACCENTS.length] } as CSSProperties;
}

function sectorPath(start: number, end: number): string {
  const point = (angle: number, radius: number) => {
    const radians = ((angle - 90) * Math.PI) / 180;
    return `${50 + radius * Math.cos(radians)} ${50 + radius * Math.sin(radians)}`;
  };
  // A full circle cannot be one arc; split it so a single zone still renders.
  if (end - start >= 360) {
    return `M ${point(0, 48)} A 48 48 0 1 1 ${point(180, 48)} A 48 48 0 1 1 ${point(0, 48)} Z`;
  }
  const large = end - start > 180 ? 1 : 0;
  return `M 50 50 L ${point(start, 48)} A 48 48 0 ${large} 1 ${point(end, 48)} Z`;
}

function deviceLabel(device: DeviceV1): string {
  return device.reported_name || device.mac;
}

// Long names would run over neighbouring nodes; the full name stays in aria-label and detail.
function shortLabel(label: string): string {
  return label.length > 14 ? `${label.slice(0, 13)}…` : label;
}

export function NetworkMapPage({ devices, locations, zones, activeNetwork }: NetworkMapPageProps) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const ownDevice = activeNetwork.data?.network?.scope === "own_device";

  return (
    <div className="page">
      <PageHeader
        eyebrow="Mapa sítě"
        title="Server a zařízení kolem něj"
        description="Střed je tento počítač se serverem. Úhel určuje zóna, vzdálenost od středu relativní blízkost — nejsou to metry."
      />

      {ownDevice && (
        <p className="inline-notice network-map-note" role="note">
          Na cizí síti (např. eduroam) měří Radar jen vlastní Wi-Fi kartu tohoto počítače.
          Ostatní zařízení na mapě nebudou, dokud nepřepnete na vlastní síť.
        </p>
      )}

      <AsyncState resource={devices} loadingLabel="Načítám mapu…">
        {(deviceList) => {
          const { nodes, sectors } = layoutNetwork(
            deviceList,
            locations.data ?? [],
            zones.data ?? [],
          );
          const selected = nodes.find((node) => node.device.id === selectedId) ?? null;

          return (
            <Reveal className="panel network-map-panel" as="section">
              <div className="network-map-layout">
                <svg
                  className="network-map"
                  viewBox="0 0 100 100"
                  role="group"
                  aria-label={`Mapa sítě: server uprostřed a ${nodes.length} zařízení`}
                >
                  {sectors.map((sector, index) => (
                    <path
                      key={sector.zoneId ?? "unknown"}
                      className="network-sector"
                      d={sectorPath(sector.startAngle, sector.endAngle)}
                      style={accent(index)}
                    />
                  ))}
                  {[16, 28, 40].map((radius) => (
                    <circle key={radius} className="network-ring" cx="50" cy="50" r={radius} />
                  ))}
                  {nodes.map((node) => (
                    <line
                      key={`l-${node.device.id}`}
                      className="network-link"
                      x1="50"
                      y1="50"
                      x2={node.x}
                      y2={node.y}
                    />
                  ))}
                  <g className="network-server" aria-hidden="true">
                    <circle cx="50" cy="50" r="5" />
                    <text x="50" y="51.6" textAnchor="middle">S</text>
                  </g>
                  {nodes.map((node) => (
                    <g
                      key={node.device.id}
                      className="network-node"
                      data-active={node.device.active}
                      data-selected={node.device.id === selectedId}
                      transform={`translate(${node.x} ${node.y})`}
                      role="button"
                      tabIndex={0}
                      aria-label={`${deviceLabel(node.device)}${
                        node.proximity === null ? ", bez měření" : `, blízkost ${Math.round(node.proximity)}`
                      }`}
                      onClick={() => setSelectedId(node.device.id)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          setSelectedId(node.device.id);
                        }
                      }}
                    >
                      <circle r="2.6" />
                      <text y="6" aria-hidden="true">{shortLabel(deviceLabel(node.device))}</text>
                    </g>
                  ))}
                </svg>

                <aside className="network-legend" aria-label="Zóny a zařízení">
                  <div className="network-server-card">
                    <strong>Server</strong>
                    <span>tento počítač</span>
                  </div>
                  <ul className="network-sector-list">
                    {sectors.map((sector, index) => (
                      <li key={sector.zoneId ?? "unknown"} style={accent(index)}>
                        <span className="network-swatch" aria-hidden="true" />
                        <strong>{sector.name}</strong>
                        <span>{sector.count}×</span>
                      </li>
                    ))}
                  </ul>
                  {selected ? (
                    <dl className="network-detail" aria-live="polite">
                      <div><dt>Zařízení</dt><dd>{deviceLabel(selected.device)}</dd></div>
                      <div><dt>IP</dt><dd>{selected.device.last_ip ?? "—"}</dd></div>
                      <div>
                        <dt>Blízkost</dt>
                        <dd>{selected.proximity === null ? "bez měření" : `${Math.round(selected.proximity)} / 100`}</dd>
                      </div>
                      <div><dt>Naposledy</dt><dd>{formatRelativeTime(selected.device.last_seen_at)}</dd></div>
                    </dl>
                  ) : (
                    <p className="network-hint">Vyberte zařízení na mapě pro detail.</p>
                  )}
                </aside>
              </div>
              {nodes.length === 0 && (
                <p className="network-hint">Zatím nejsou žádná zařízení; objeví se po prvním měření.</p>
              )}
            </Reveal>
          );
        }}
      </AsyncState>
    </div>
  );
}
