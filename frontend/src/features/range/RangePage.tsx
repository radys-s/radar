import type { DeviceV1, LocationEstimateV1 } from "../../api/types";
import type { ApiResource } from "../../hooks/useApiResource";
import { AsyncState, EmptyState } from "../../components/AsyncState";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { CountUp } from "../../motion/CountUp";
import { Reveal, RevealGroup, RevealItem } from "../../motion/Reveal";
import { useStaticMotion } from "../../motion/useStaticMotion";
import { DURATION, EASE_OUT } from "../../motion/tokens";
import { formatBand, formatRelativeTime } from "../../utils/format";
import { motion } from "motion/react";

interface RangePageProps {
  devices: ApiResource<DeviceV1[]>;
  locations: ApiResource<LocationEstimateV1[]>;
  onStartCalibration: () => void;
}

const basisLabels: Record<string, string> = {
  link_rate: "z Tx/Rx rychlostí",
  rtt: "z odezvy pingu",
  "link_rate+rtt": "z Tx/Rx rychlostí a odezvy",
};

const RING = 54;
const STROKE = 7;
const RADIUS = RING - STROKE / 2;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

/**
 * Ring gauge for one device.
 *
 * The arc is drawn with stroke-dasharray so nothing about the layout moves while
 * it animates. A device with no reading gets an empty track and says so rather
 * than showing a zero, which would read as "very far away".
 */
function ProximityRing({ proximity }: { proximity: number | null }) {
  const reduced = useStaticMotion();
  const filled = proximity === null ? 0 : (proximity / 100) * CIRCUMFERENCE;

  return (
    <div className="range-ring">
      <svg viewBox={`0 0 ${RING * 2} ${RING * 2}`} aria-hidden="true">
        <circle
          cx={RING}
          cy={RING}
          r={RADIUS}
          className="range-ring-track"
          strokeWidth={STROKE}
        />
        {proximity !== null && (
          <motion.circle
            cx={RING}
            cy={RING}
            r={RADIUS}
            className="range-ring-value"
            strokeWidth={STROKE}
            strokeDasharray={CIRCUMFERENCE}
            strokeLinecap="round"
            initial={reduced ? false : { strokeDashoffset: CIRCUMFERENCE }}
            animate={{ strokeDashoffset: CIRCUMFERENCE - filled }}
            transition={{ duration: DURATION.slow, ease: EASE_OUT }}
            // Starts the arc at twelve o'clock instead of three.
            style={{ transformBox: "view-box", transformOrigin: `${RING}px ${RING}px` }}
            transform={`rotate(-90 ${RING} ${RING})`}
          />
        )}
      </svg>
      <div className="range-ring-label">
        {proximity === null ? (
          <span className="range-ring-empty">—</span>
        ) : (
          <strong><CountUp value={proximity} /></strong>
        )}
      </div>
    </div>
  );
}

export function RangePage({ devices, locations, onStartCalibration }: RangePageProps) {
  const measured = locations.data?.filter((item) => item.proximity !== null).length ?? 0;

  return (
    <div className="page">
      <PageHeader
        eyebrow="Dosah zařízení"
        title="Okruh jednotlivých zařízení"
        description="Relativní blízkost každého zařízení k routeru, odvozená z jeho vlastní historie měření."
        action={
          <button className="button button-primary" onClick={onStartCalibration} type="button">
            Kalibrovat prostor <span aria-hidden="true">↗</span>
          </button>
        }
      />

      <Reveal className="panel range-explainer" as="section">
        <div>
          <span className="section-kicker">Jak číst tato čísla</span>
          <h2>100 je nejsilnější spojení, jaké zařízení hlásilo</h2>
          <p>
            Hodnota porovnává aktuální měření s rozsahem, který dané zařízení kdy
            vykázalo. Je proto srovnatelná v čase pro jedno zařízení, ale ne mezi
            dvěma různými — a <strong>není to vzdálenost v metrech</strong>.
            Zařízení nalezené automaticky v síti nemá pásmo ani Tx/Rx, takže se
            jeho blízkost počítá jen z odezvy.
          </p>
        </div>
        <p className="range-measured">
          <strong>{measured}</strong>
          <span>{measured === 1 ? "zařízení má měření" : "zařízení má měření"}</span>
        </p>
      </Reveal>

      <AsyncState resource={devices} loadingLabel="Načítám zařízení…">
        {(items) => items.length === 0 ? (
          <EmptyState
            title="Zatím žádná zařízení"
            description="Radar sám prohledá síť při dalším měřicím cyklu. Zařízení se objeví během několika desítek sekund."
          />
        ) : (
          <RevealGroup className="range-grid">
            {items.map((device) => {
              const estimate = locations.data?.find(
                (candidate) => candidate.device_id === device.id,
              );
              const proximity = estimate?.proximity ?? null;
              const basis = estimate?.proximity_basis
                ? basisLabels[estimate.proximity_basis]
                : null;

              return (
                <RevealItem as="article" className="range-card" key={device.id}>
                  <header className="range-card-head">
                    <div>
                      <h3>{device.reported_name || "Neznámé zařízení"}</h3>
                      <p>{device.last_ip ?? "Bez IP"} · {formatBand(device.last_band)}</p>
                    </div>
                    <StatusBadge active={device.active} />
                  </header>

                  <ProximityRing proximity={proximity} />

                  <dl className="range-facts">
                    <div>
                      <dt>Zóna</dt>
                      <dd>{estimate?.zone?.name ?? "Neurčena"}</dd>
                    </div>
                    <div>
                      <dt>Základ</dt>
                      <dd>{basis ?? "Zatím bez měření"}</dd>
                    </div>
                    <div>
                      <dt>Naposledy</dt>
                      <dd>{formatRelativeTime(device.last_seen_at)}</dd>
                    </div>
                  </dl>

                  <p className="range-card-mac">{device.mac}</p>
                </RevealItem>
              );
            })}
          </RevealGroup>
        )}
      </AsyncState>
    </div>
  );
}
