import type { DeviceV1, LocationEstimateV1, ZoneV1 } from "../../api/types";
import type { ApiResource } from "../../hooks/useApiResource";
import { AsyncState, EmptyState } from "../../components/AsyncState";
import { LocationStatus } from "../../components/LocationStatus";
import { PageHeader } from "../../components/PageHeader";
import { RadarSweep } from "../../components/RadarSweep";
import { SignalMap } from "../../components/SignalMap";
import { StatusBadge } from "../../components/StatusBadge";
import { CountUp } from "../../motion/CountUp";
import { Reveal, RevealGroup, RevealItem } from "../../motion/Reveal";
import { formatBand, formatRelativeTime } from "../../utils/format";

interface OverviewPageProps {
  devices: ApiResource<DeviceV1[]>;
  locations: ApiResource<LocationEstimateV1[]>;
  zones: ApiResource<ZoneV1[]>;
  onStartCalibration: () => void;
}

export function OverviewPage({
  devices,
  locations,
  zones,
  onStartCalibration,
}: OverviewPageProps) {
  const activeCount = devices.data?.filter((device) => device.active).length ?? 0;
  const locatedCount = locations.data?.filter(
    (estimate) => estimate.state === "located",
  ).length ?? 0;
  const modelReady = locatedCount > 0;

  return (
    <div className="page">
      <PageHeader
        eyebrow="Aktuální stav"
        title="Přehled sítě"
        description="Připojená zařízení, poslední měření a odhad místnosti podle kalibračních vzorků."
        action={
          <button className="button button-primary" onClick={onStartCalibration} type="button">
            Kalibrovat prostor <span aria-hidden="true">↗</span>
          </button>
        }
      />

      <RevealGroup className="metrics-grid" as="section">
        <RevealItem className="metric-card accent-card" as="article">
          <div className="metric-topline"><span>Aktivní zařízení</span><small>01</small></div>
          <div className="metric-value-row">
            <strong>{devices.loading ? "…" : <CountUp value={activeCount} />}</strong>
            <span className="metric-signal" aria-hidden="true"><i /><i /><i /><i /></span>
          </div>
          <small>z {devices.data?.length ?? 0} známých · poslední snapshot</small>
        </RevealItem>
        <RevealItem className="metric-card" as="article">
          <div className="metric-topline"><span>Odhadnutá poloha</span><small>02</small></div>
          <strong>{locations.loading ? "…" : <CountUp value={locatedCount} />}</strong>
          <small>zařízení s aktuálním odhadem zóny</small>
        </RevealItem>
        <RevealItem className="metric-card" as="article">
          <div className="metric-topline"><span>Model prostoru</span><small>03</small></div>
          <strong className="metric-word">{modelReady ? "Připraven" : "Čeká na data"}</strong>
          <small>{zones.data?.length ?? 0} zón · link fingerprint v1</small>
        </RevealItem>
      </RevealGroup>

      <Reveal className="overview-stage">
        <SignalMap
          devices={devices.data ?? []}
          locations={locations.data ?? []}
          onStartCalibration={onStartCalibration}
          zones={zones.data ?? []}
        />
        <aside className="model-card" aria-labelledby="model-card-title">
          <span className="model-card-index">RADAR / 01</span>
          <RadarSweep devices={devices.data ?? []} estimates={locations.data ?? []} />
          <div>
            <span className="eyebrow">Relativní blízkost</span>
            <h2 id="model-card-title">Jak vzniká odhad</h2>
            <p>
              Střed je nejsilnější spojení, jaké zařízení kdy hlásilo. Radar sčítá
              pásmo, Tx/Rx rychlosti a odezvu aktivního pingu.
            </p>
          </div>
          <dl className="model-facts">
            <div><dt>Vstup</dt><dd>Tx/Rx + odezva</dd></div>
            <div><dt>Výstup</dt><dd>Zóna + blízkost</dd></div>
            <div><dt>Měřítko</dt><dd>Relativní, ne metry</dd></div>
          </dl>
        </aside>
      </Reveal>

      <Reveal className="panel presence-panel" as="section">
        <div className="panel-heading">
          <div>
            <span className="section-kicker">Síťová přítomnost</span>
            <h2 id="presence-title">Přítomnost zařízení</h2>
            <p>Odhad zóny z pásma a linkových rychlostí.</p>
          </div>
        </div>
        <AsyncState resource={devices} loadingLabel="Načítám přehled…">
          {(items) => items.length === 0 ? (
            <EmptyState
              title="Čekám na první snapshot"
              description="Po odeslání seznamu klientů z routeru se zde objeví jejich stav."
            />
          ) : (
            <RevealGroup className="device-card-grid">
              {items.map((device) => {
                const estimate = locations.data?.find(
                  (candidate) => candidate.device_id === device.id,
                );
                return (
                  <RevealItem
                    as="article"
                    className="device-card"
                    key={device.id}
                  >
                    <div className="device-card-head">
                      <span className="device-avatar large" aria-hidden="true">
                        {(device.reported_name?.trim()[0] ?? "?").toUpperCase()}
                      </span>
                      <div>
                        <h3>{device.reported_name || "Neznámé zařízení"}</h3>
                        <p>{device.last_ip ?? "Bez IP"} · {formatBand(device.last_band)}</p>
                      </div>
                      <StatusBadge active={device.active} />
                    </div>
                    {estimate ? (
                      <LocationStatus
                        estimate={estimate}
                        compact
                        onStartCalibration={onStartCalibration}
                      />
                    ) : (
                      <div className="location-status location-unknown" data-compact="true">
                        <span className="location-icon" aria-hidden="true">~</span>
                        <div>
                          <strong>Hrubý odhad ještě není připravený</strong>
                          <p>Pro odhad jsou potřeba skutečné kalibrační snapshoty.</p>
                          <button className="inline-action" onClick={onStartCalibration} type="button">
                            Spustit kalibraci
                          </button>
                        </div>
                      </div>
                    )}
                    <p className="last-seen">Naposledy viděno {formatRelativeTime(device.last_seen_at)}</p>
                  </RevealItem>
                );
              })}
            </RevealGroup>
          )}
        </AsyncState>
      </Reveal>
    </div>
  );
}
