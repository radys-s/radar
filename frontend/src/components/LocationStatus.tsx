import type { CSSProperties } from "react";
import { motion } from "motion/react";
import type { LocationEstimateV1 } from "../api/types";
import { CountUp } from "../motion/CountUp";
import { DURATION, EASE_OUT } from "../motion/tokens";
import { useStaticMotion } from "../motion/useStaticMotion";
import { formatRelativeTime } from "../utils/format";

const proximityBasisLabels: Record<string, string> = {
  link_rate: "z Tx/Rx rychlostí",
  rtt: "z odezvy pingu",
  "link_rate+rtt": "z Tx/Rx rychlostí a odezvy pingu",
};

/**
 * Relative proximity, never a distance.
 *
 * The number places the current reading inside the range this device has shown
 * before, so the label has to say what it was derived from - otherwise it reads
 * like a measurement in metres, which it is not.
 */
function ProximityMeter({ estimate }: { estimate: LocationEstimateV1 }) {
  const reduced = useStaticMotion();
  if (estimate.proximity === null) return null;
  const basis = estimate.proximity_basis
    ? proximityBasisLabels[estimate.proximity_basis]
    : undefined;

  return (
    <div className="proximity-meter">
      <div className="proximity-head">
        <span>Relativní blízkost</span>
        <strong><CountUp value={estimate.proximity} /></strong>
      </div>
      <div className="proximity-track" aria-hidden="true">
        <motion.i
          initial={reduced ? false : { scaleX: 0 }}
          animate={{ scaleX: estimate.proximity / 100 }}
          transition={{ duration: DURATION.slow, ease: EASE_OUT }}
        />
      </div>
      <small>
        {basis ? `Odvozeno ${basis}.` : "Relativní k historii zařízení."}
        {" "}Není to vzdálenost v metrech.
      </small>
    </div>
  );
}

const reasonLabels: Record<string, string> = {
  LOW_CONFIDENCE: "Signál není dostatečně jednoznačný.",
  UNCALIBRATED: "Zařízení zatím není kalibrované.",
  MODEL_NOT_READY: "Lokalizační model zatím není připravený.",
  DEVICE_OFFLINE: "Zařízení momentálně není dostupné.",
  OUT_OF_DISTRIBUTION: "Měření neodpovídá známým zónám.",
  INSUFFICIENT_SAMPLES: "Nedostatek měření v aktuálním okně.",
  NO_MEASUREMENTS: "Žádná měření pro toto zařízení.",
  MEASUREMENT_STALE: "Měření jsou zastaralá.",
  LINK_FINGERPRINT_UNAVAILABLE: "Link fingerprint nedostupný.",
  RSSI_UNAVAILABLE: "RSSI není k dispozici.",
  THIN_CALIBRATION: "Každá zóna má jen jednu kalibrační sérii.",
};

interface LocationStatusProps {
  estimate: LocationEstimateV1;
  compact?: boolean;
  onStartCalibration?: () => void;
}

export function LocationStatus({
  estimate,
  compact = false,
  onStartCalibration,
}: LocationStatusProps) {
  if (estimate.reason_codes.includes("RSSI_UNAVAILABLE")) {
    return (
      <div className="location-status location-unknown" data-compact={compact}>
        <span className="location-icon" aria-hidden="true">~</span>
        <div>
          <strong>RSSI není dostupné</strong>
          <p>Hrubý odhad zóny může po kalibraci využít pásmo a linkové rychlosti.</p>
        </div>
      </div>
    );
  }

  if (estimate.state === "located") {
    const alternative = estimate.alternatives[0];
    const lowConfidence = estimate.reason_codes.includes("LOW_CONFIDENCE");
    const thinCalibration = estimate.reason_codes.includes("THIN_CALIBRATION");
    return (
      <div className="location-status location-located" data-compact={compact}>
        <span className="location-icon" aria-hidden="true">✓</span>
        <div>
          <strong>Hrubý odhad zóny: {estimate.zone?.name ?? "Známá zóna"}</strong>
          <p>
            {estimate.confidence === null
              ? "Jistota není dostupná"
              : `Jistota ${Math.round(estimate.confidence * 100)} %`}
          </p>
          {estimate.confidence !== null && (
            <span
              className="confidence-meter"
              aria-hidden="true"
              style={{
                "--confidence": `${Math.round(estimate.confidence * 100)}%`,
              } as CSSProperties}
            ><i /></span>
          )}
          {alternative && (
            <p className="location-alternative">
              Alternativa: {alternative.zone.name} ({Math.round(alternative.score * 100)} %)
            </p>
          )}
          {lowConfidence && (
            <p className="confidence-warning">
              Nízká jistota — nejlepší zóna zůstává zobrazena.
            </p>
          )}
          <ProximityMeter estimate={estimate} />
          {thinCalibration && (
            <p className="confidence-warning">
              Provizorní model: každá zóna má jen jednu kalibrační sérii, takže
              procento jistoty neříká, jak daleko od sebe místnosti opravdu jsou.
              Zkalibrujte každou místnost 2–3× zvlášť.
            </p>
          )}
        </div>
      </div>
    );
  }

  if (estimate.state === "stale") {
    return (
      <div className="location-status location-stale" data-compact={compact}>
        <span className="location-icon" aria-hidden="true">↻</span>
        <div>
          <strong>Poslední údaj je zastaralý</strong>
          <p>Naposledy viděno {formatRelativeTime(estimate.last_seen_at)}.</p>
        </div>
      </div>
    );
  }

  const reason = estimate.reason_codes
    .map((code) => reasonLabels[code])
    .find(Boolean);

  const modelNotReady = estimate.reason_codes.includes("MODEL_NOT_READY");

  return (
    <div className="location-status location-unknown" data-compact={compact}>
      <span className="location-icon" aria-hidden="true">?</span>
      <div>
        <strong>{modelNotReady ? "Hrubý odhad ještě není připravený" : "Zónu nelze určit"}</strong>
        <p>{reason ?? "Pro odhad není dostatek skutečných měření."}</p>
        {modelNotReady && onStartCalibration && (
          <button className="inline-action" onClick={onStartCalibration} type="button">
            Spustit kalibraci
          </button>
        )}
      </div>
    </div>
  );
}
