import { useCallback, useMemo, useState } from "react";
import { api } from "../../api/client";
import type { DeviceV1 } from "../../api/types";
import type { ApiResource } from "../../hooks/useApiResource";
import { useApiResource } from "../../hooks/useApiResource";
import { AsyncState, EmptyState } from "../../components/AsyncState";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { formatBand, formatDateTime, formatLinkRate } from "../../utils/format";
import { Reveal } from "../../motion/Reveal";

interface HistoryPageProps {
  devices: ApiResource<DeviceV1[]>;
}

const SPARKLINE_WIDTH = 140;
const SPARKLINE_HEIGHT = 32;

function Sparkline({ values, color }: { values: (number | null)[]; color: string }) {
  const validValues = values.filter((v): v is number => v !== null && Number.isFinite(v));
  const lastValue = validValues.at(-1);
  if (validValues.length < 2 || lastValue === undefined) {
    return <span className="sparkline-empty">—</span>;
  }

  const min = Math.min(...validValues);
  const max = Math.max(...validValues);
  const range = max - min || 1;
  const stepX = SPARKLINE_WIDTH / (validValues.length - 1);

  const points = validValues
    .map((value, index) => {
      const x = index * stepX;
      const y = SPARKLINE_HEIGHT - ((value - min) / range) * (SPARKLINE_HEIGHT - 4) - 2;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <svg className="sparkline" width={SPARKLINE_WIDTH} height={SPARKLINE_HEIGHT} viewBox={`0 0 ${SPARKLINE_WIDTH} ${SPARKLINE_HEIGHT}`} aria-label={`Link rate sparkline: min ${min}, max ${max} Mb/s`}>
      <polyline fill="none" stroke={color} strokeWidth="1.5" points={points} />
      <circle cx={SPARKLINE_WIDTH - 2} cy={SPARKLINE_HEIGHT - ((lastValue - min) / range) * (SPARKLINE_HEIGHT - 4) - 2} r="2.5" fill={color} />
    </svg>
  );
}

export function HistoryPage({ devices }: HistoryPageProps) {
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>("");
  const effectiveDeviceId = selectedDeviceId || devices.data?.[0]?.id || "";
  const loadHistory = useCallback(
    (signal: AbortSignal) =>
      effectiveDeviceId
        ? api.getDeviceHistory(effectiveDeviceId, signal)
        : Promise.resolve([]),
    [effectiveDeviceId],
  );
  const history = useApiResource(loadHistory);

  const sparklineData = useMemo(() => {
    if (!history.data) return { link: [] as (number | null)[], rx: [] as (number | null)[], tx: [] as (number | null)[] };
    // History is newest first, reverse for chronological sparkline (oldest left)
    const chronological = [...history.data].reverse();
    return {
      link: chronological.map((item) => item.link_rate_mbps),
      rx: chronological.map((item) => item.rx_rate_mbps),
      tx: chronological.map((item) => item.tx_rate_mbps),
    };
  }, [history.data]);

  return (
    <div className="page">
      <PageHeader
        eyebrow="Časová osa snapshotů"
        title="Historie"
        description="Kdy bylo zařízení viditelné, v jakém pásmu a s jakou linkovou rychlostí."
      />

      <Reveal as="section" className="panel" aria-labelledby="history-title">
        <div className="panel-heading responsive-heading">
          <div>
            <h2 id="history-title">Pozorování zařízení</h2>
            <p>Historie neobsahuje zachycený obsah komunikace.</p>
          </div>
          <label className="select-label">
            <span>Zařízení</span>
            <select
              disabled={!devices.data?.length}
              onChange={(event) => setSelectedDeviceId(event.target.value)}
              value={effectiveDeviceId}
            >
              {(devices.data ?? []).map((device) => (
                <option key={device.id} value={device.id}>
                  {device.reported_name || device.mac}
                </option>
              ))}
            </select>
          </label>
        </div>

        <AsyncState resource={devices} loadingLabel="Načítám seznam zařízení…">
          {(deviceItems) => deviceItems.length === 0 ? (
            <EmptyState
              title="Historie je zatím prázdná"
              description="Nejdřív odešlete alespoň jeden snapshot klientů."
            />
          ) : (
            <AsyncState resource={history} loadingLabel="Načítám historii…">
              {(items) => items.length === 0 ? (
                <EmptyState
                  title="Bez uložených pozorování"
                  description="Pro toto zařízení zatím není dostupný žádný historický záznam."
                />
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Čas</th>
                        <th>Stav</th>
                        <th>IP adresa</th>
                        <th>Pásmo</th>
                        <th>Rychlosti spojení</th>
                        <th>Link rate trend</th>
                      </tr>
                    </thead>
                    <tbody>
                      {items.map((item) => (
                        <tr key={item.id}>
                          <td>{formatDateTime(item.captured_at)}</td>
                          <td><StatusBadge active={item.active} /></td>
                          <td><span className="mono-value">{item.ip ?? "—"}</span></td>
                          <td>{formatBand(item.band)}</td>
                          <td>
                            <span className="rate-stack">
                              <strong>{formatLinkRate(item.link_rate_mbps)}</strong>
                              <small>RX {formatLinkRate(item.rx_rate_mbps)} · TX {formatLinkRate(item.tx_rate_mbps)}</small>
                            </span>
                          </td>
                          <td className="sparkline-cell">
                            <Sparkline values={sparklineData.link} color="#c8ff62" />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </AsyncState>
          )}
        </AsyncState>
      </Reveal>
    </div>
  );
}
