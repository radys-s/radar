import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import type { DeviceV1, ZoneV1 } from "../../api/types";
import type { ApiResource } from "../../hooks/useApiResource";
import { AsyncState, EmptyState } from "../../components/AsyncState";
import { PageHeader } from "../../components/PageHeader";
import { CalibrationWizard } from "../calibration/CalibrationWizard";
import { Reveal } from "../../motion/Reveal";

interface ZonesPageProps {
  canManage: boolean;
  csrfToken: string;
  devices: ApiResource<DeviceV1[]>;
  zones: ApiResource<ZoneV1[]>;
  onCalibrationChanged: () => void;
}

const zonePresets = [
  { label: "Celá plocha", x: 0, y: 0, width: 100, height: 100 },
  { label: "Levá polovina", x: 0, y: 0, width: 50, height: 100 },
  { label: "Pravá polovina", x: 50, y: 0, width: 50, height: 100 },
  { label: "Horní polovina", x: 0, y: 0, width: 100, height: 50 },
  { label: "Dolní polovina", x: 0, y: 50, width: 100, height: 50 },
];

function zonesOverlap(a: { x: number; y: number; width: number; height: number }, b: { x: number; y: number; width: number; height: number }): boolean {
  return (
    a.x < b.x + b.width &&
    a.x + a.width > b.x &&
    a.y < b.y + b.height &&
    a.y + a.height > b.y
  );
}

export function ZonesPage({ canManage, csrfToken, devices, zones, onCalibrationChanged }: ZonesPageProps) {
  const [name, setName] = useState("");
  const [x, setX] = useState(0);
  const [y, setY] = useState(0);
  const [width, setWidth] = useState(50);
  const [height, setHeight] = useState(50);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [overlapWarning, setOverlapWarning] = useState<string | null>(null);

  function checkOverlap() {
    if (!zones.data) return;
    const candidate = { x, y, width, height };
    const overlapping = zones.data.find((zone) =>
      zonesOverlap(candidate, { x: zone.x * 100, y: zone.y * 100, width: zone.width * 100, height: zone.height * 100 })
    );
    if (overlapping) {
      setOverlapWarning(`Varování: nová zóna překrývá "${overlapping.name}".`);
    } else {
      setOverlapWarning(null);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalizedName = name.trim();
    if (!normalizedName) return;
    if (
      ![x, y, width, height].every(Number.isFinite) ||
      x < 0 || y < 0 || width <= 0 || height <= 0 ||
      x + width > 100 || y + height > 100
    ) {
      setSubmitError("Obdélník musí zůstat uvnitř půdorysu.");
      return;
    }

    setSubmitting(true);
    setSubmitError(null);
    try {
      await api.createZone({
        schema_version: "1.0",
        name: normalizedName,
        x: x / 100,
        y: y / 100,
        width: width / 100,
        height: height / 100,
      }, csrfToken);
      setName("");
      setOverlapWarning(null);
      zones.reload();
    } catch (caught) {
      setSubmitError(
        caught instanceof Error ? caught.message : "Zónu se nepodařilo vytvořit.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="page">
      <PageHeader
        eyebrow="Kalibrace rádiového fingerprintu"
        title="Zóny"
        description="Vytvořte alespoň dvě známé zóny a nasbírejte v nich skutečné snapshoty zařízení."
      />

      <div className="split-layout">
        <Reveal as="section" className="panel" aria-labelledby="zones-title">
          <div className="panel-heading">
            <div>
              <h2 id="zones-title">Místnosti a oblasti</h2>
              <p>Zóna reprezentuje celou oblast, nikdy přesný bod.</p>
            </div>
          </div>
          <AsyncState resource={zones} loadingLabel="Načítám zóny…">
            {(items) => items.length === 0 ? (
              <EmptyState
                title="Zatím žádné zóny"
                description="Vytvořte první místnost pomocí formuláře."
              />
            ) : (
              <div className="zone-list">
                {items.map((zone, index) => (
                  <article className="zone-item" key={zone.id}>
                    <span className={`zone-swatch zone-swatch-${(index % 4) + 1}`} />
                    <div>
                      <h3>{zone.name}</h3>
                      <p>Obdélník {Math.round(zone.width * 100)} × {Math.round(zone.height * 100)} % půdorysu</p>
                    </div>
                    <span className="future-pill">Kalibrační zóna</span>
                  </article>
                ))}
              </div>
            )}
          </AsyncState>
        </Reveal>

        <aside className="panel form-panel" aria-labelledby="create-zone-title">
          <span className="eyebrow">Nová zóna</span>
          <h2 id="create-zone-title">Přidat místnost</h2>
          <p>Vyberte přibližnou oblast v rámci plochy. Náhled se mění spolu s hodnotami.</p>
          {canManage ? <form onSubmit={handleSubmit}>
            <label htmlFor="zone-name">Název zóny</label>
            <input
              id="zone-name"
              maxLength={80}
              onChange={(event) => setName(event.target.value)}
              placeholder="Např. Pracovna"
              required
              value={name}
            />
            <div className="zone-preview" aria-label="Náhled obdélníku zóny">
              <span
                style={{
                  height: `${Math.max(0, Math.min(height, 100 - y))}%`,
                  left: `${Math.max(0, Math.min(x, 100))}%`,
                  top: `${Math.max(0, Math.min(y, 100))}%`,
                  width: `${Math.max(0, Math.min(width, 100 - x))}%`,
                }}
              >
                {name.trim() || "Nová zóna"}
              </span>
            </div>
            <div className="zone-presets" aria-label="Rychlé rozložení zóny">
              {zonePresets.map((preset) => (
                <button
                  className="preset-button"
                  key={preset.label}
                  onClick={() => {
                    setX(preset.x);
                    setY(preset.y);
                    setWidth(preset.width);
                    setHeight(preset.height);
                    setSubmitError(null);
                  }}
                  type="button"
                >
                  {preset.label}
                </button>
              ))}
            </div>
            <details className="coordinate-details" open>
              <summary>Přesné rozměry</summary>
              <p>Hodnoty jsou procenta šířky a výšky obrázku.</p>
              <div className="coordinate-grid">
                <label>Odleva<input min="0" max="99" onChange={(event) => { setX(Number(event.target.value)); checkOverlap(); }} type="number" value={x} /></label>
                <label>Shora<input min="0" max="99" onChange={(event) => { setY(Number(event.target.value)); checkOverlap(); }} type="number" value={y} /></label>
                <label>Šířka<input min="1" max="100" onChange={(event) => { setWidth(Number(event.target.value)); checkOverlap(); }} type="number" value={width} /></label>
                <label>Výška<input min="1" max="100" onChange={(event) => { setHeight(Number(event.target.value)); checkOverlap(); }} type="number" value={height} /></label>
              </div>
            </details>
            {submitError && <p className="form-error" role="alert">{submitError}</p>}
            {overlapWarning && <p className="overlap-warning" role="alert">{overlapWarning}</p>}
            <button className="button button-primary" disabled={submitting || !name.trim()} type="submit">
              {submitting ? "Ukládám…" : "Vytvořit zónu"}
            </button>
          </form> : (
            <p className="role-notice">Místnosti a kalibraci může měnit pouze admin.</p>
          )}
        </aside>
      </div>

      <CalibrationWizard
        canManage={canManage}
        csrfToken={csrfToken}
        devices={devices.data ?? []}
        zones={zones.data ?? []}
        onCalibrationChanged={onCalibrationChanged}
      />
    </div>
  );
}
