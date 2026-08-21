import type { CSSProperties } from "react";
import type {
  DeviceV1,
  LocationEstimateV1,
  ZoneV1,
} from "../api/types";

interface SignalMapProps {
  devices: DeviceV1[];
  locations: LocationEstimateV1[];
  zones: ZoneV1[];
  onStartCalibration: () => void;
}

const zoneAccents = ["#c8ff62", "#64dbc2", "#ffba6b", "#9ca8ff"];

export function SignalMap({
  devices,
  locations,
  zones,
  onStartCalibration,
}: SignalMapProps) {
  const devicesById = new Map(devices.map((device) => [device.id, device]));
  const locatedByZone = new Map<string, DeviceV1[]>();

  locations.forEach((estimate) => {
    if (estimate.state !== "located" || !estimate.zone) return;
    const device = devicesById.get(estimate.device_id);
    if (!device) return;
    const zoneDevices = locatedByZone.get(estimate.zone.id) ?? [];
    zoneDevices.push(device);
    locatedByZone.set(estimate.zone.id, zoneDevices);
  });

  const locatedCount = Array.from(locatedByZone.values()).reduce(
    (total, zoneDevices) => total + zoneDevices.length,
    0,
  );

  return (
    <section className="panel signal-map-panel" aria-labelledby="signal-map-title">
      <div className="panel-heading signal-map-heading">
        <div>
          <span className="section-kicker">Živý model prostoru</span>
          <h2 id="signal-map-title">Přehled zón</h2>
          <p>Zařízení jsou přiřazena k místnosti, nikdy k přesnému bodu.</p>
        </div>
        <span className="map-counter">
          <span aria-hidden="true" /> {locatedCount} lokalizováno
        </span>
      </div>

      {zones.length === 0 ? (
        <div className="map-empty">
          <div className="map-empty-visual" aria-hidden="true">
            <span />
          </div>
          <div>
            <strong>Prostor zatím nemá zóny</strong>
            <p>Vytvořte dvě místnosti a aplikace začne skládat signálový model.</p>
            <button className="inline-action" onClick={onStartCalibration} type="button">
              Vytvořit první zónu
            </button>
          </div>
        </div>
      ) : (
        <div className="floorplan-wrap">
          <div className="floorplan-canvas" aria-label="Schematický přehled zón">
            <span className="signal-sweep" aria-hidden="true" />
            {zones.map((zone, index) => {
              const zoneDevices = locatedByZone.get(zone.id) ?? [];
              const left = Math.max(0, Math.min(zone.x * 100, 100));
              const top = Math.max(0, Math.min(zone.y * 100, 100));
              const width = Math.min(Math.max(zone.width * 100, 20), 100 - left);
              const height = Math.min(Math.max(zone.height * 100, 16), 100 - top);
              const zoneStyle = {
                "--zone-accent": zoneAccents[index % zoneAccents.length],
                height: `${height}%`,
                left: `${left}%`,
                top: `${top}%`,
                width: `${width}%`,
              } as CSSProperties;

              return (
                <article className="map-zone" key={zone.id} style={zoneStyle}>
                  <div className="map-zone-label">
                    <span>{String(index + 1).padStart(2, "0")}</span>
                    <strong>{zone.name}</strong>
                  </div>
                  <div className="zone-occupants" aria-label={`${zoneDevices.length} zařízení`}>
                    {zoneDevices.slice(0, 4).map((device) => (
                      <span
                        className="zone-occupant"
                        key={device.id}
                        title={device.reported_name || device.mac}
                      >
                        {(device.reported_name?.trim()[0] ?? "?").toUpperCase()}
                      </span>
                    ))}
                    {zoneDevices.length > 4 && (
                      <span className="zone-occupant zone-occupant-more">
                        +{zoneDevices.length - 4}
                      </span>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
          <p className="map-caption">
            Schéma znázorňuje pouze příslušnost k zóně. Poloha značek uvnitř místnosti
            není měřením souřadnic.
          </p>
        </div>
      )}
    </section>
  );
}
