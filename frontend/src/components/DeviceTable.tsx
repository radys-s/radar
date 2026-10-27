import type { DeviceV1 } from "../api/types";
import {
  formatBand,
  formatLinkRate,
  formatRelativeTime,
  normalizeMac,
} from "../utils/format";
import { StatusBadge } from "./StatusBadge";

interface DeviceTableProps {
  devices: DeviceV1[];
  onMerge?: (device: DeviceV1) => void;
}

export function DeviceTable({ devices, onMerge }: DeviceTableProps) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Zařízení</th>
            <th>IP adresa</th>
            <th>Pásmo</th>
            <th>Rychlosti spojení</th>
            <th>Stav</th>
            <th>Naposledy viděno</th>
            {onMerge && <th><span className="visually-hidden">Akce</span></th>}
          </tr>
        </thead>
        <tbody>
          {devices.map((device) => (
            <tr key={device.id}>
              <td>
                <div className="device-identity">
                  <span className="device-avatar" aria-hidden="true">
                    {(device.reported_name?.trim()[0] ?? "?").toUpperCase()}
                  </span>
                  <span>
                    <strong>{device.reported_name || "Neznámé zařízení"}</strong>
                    <code>{normalizeMac(device.mac)}</code>
                  </span>
                </div>
              </td>
              <td><span className="mono-value">{device.last_ip ?? "—"}</span></td>
              <td>{formatBand(device.last_band)}</td>
              <td>
                <span className="rate-stack">
                  <strong>{formatLinkRate(device.last_link_rate_mbps)}</strong>
                  <small>RX {formatLinkRate(device.last_rx_rate_mbps)} · TX {formatLinkRate(device.last_tx_rate_mbps)}</small>
                </span>
              </td>
              <td><StatusBadge active={device.active} /></td>
              <td>{formatRelativeTime(device.last_seen_at)}</td>
              {onMerge && (
                <td>
                  <button className="button button-secondary" onClick={() => onMerge(device)} type="button">
                    Stejné zařízení…
                  </button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
