import { useMemo } from "react";
import { motion } from "motion/react";
import type { DeviceV1, LocationEstimateV1 } from "../api/types";
import { DURATION, EASE_OUT } from "../motion/tokens";
import { useStaticMotion } from "../motion/useStaticMotion";

interface RadarSweepProps {
  devices: DeviceV1[];
  estimates: LocationEstimateV1[];
  className?: string;
}

/*
 * Note on `transformBox: "view-box"` below.
 *
 * Motion forces `transform-box: fill-box` onto any SVG element it transforms
 * unless the style prop says otherwise, which re-bases transform-origin onto
 * the element's own bounding box. Every origin here is a viewBox coordinate,
 * so without it the sweep orbits a point far off the radar centre.
 */
const RINGS = [0.28, 0.52, 0.76, 1] as const;
const VIEW = 260;
const CENTRE = VIEW / 2;
const MAX_RADIUS = CENTRE - 22;

/**
 * Stable angle per device.
 *
 * Derived from the MAC so a blip keeps its bearing between renders. A random or
 * index-based angle would make devices jump around whenever the list reorders,
 * which reads as movement that means nothing.
 */
function bearingFor(mac: string): number {
  let hash = 0;
  for (let index = 0; index < mac.length; index += 1) {
    hash = (hash * 31 + mac.charCodeAt(index)) % 360000;
  }
  return (hash / 1000) % 360;
}

interface Blip {
  id: string;
  label: string;
  proximity: number | null;
  x: number;
  y: number;
  located: boolean;
}

export function RadarSweep({ devices, estimates, className }: RadarSweepProps) {
  const reduced = useStaticMotion();

  const blips = useMemo<Blip[]>(() => {
    const byDevice = new Map(estimates.map((estimate) => [estimate.device_id, estimate]));
    return devices.map((device) => {
      const estimate = byDevice.get(device.id);
      const proximity = estimate?.proximity ?? null;
      // Proximity 100 sits at the centre, 0 at the outer ring. Without a
      // reading the device parks just inside the rim rather than pretending
      // to be somewhere specific.
      const normalized = proximity === null ? 0.88 : 1 - proximity / 100;
      const radius = MAX_RADIUS * Math.max(0.08, Math.min(1, normalized));
      const angle = (bearingFor(device.mac) * Math.PI) / 180;
      return {
        id: device.id,
        label: device.reported_name?.trim() || device.mac,
        proximity,
        x: CENTRE + radius * Math.cos(angle),
        y: CENTRE + radius * Math.sin(angle),
        located: estimate?.state === "located",
      };
    });
  }, [devices, estimates]);

  return (
    <div className={`radar-sweep ${className ?? ""}`.trim()}>
      <svg viewBox={`0 0 ${VIEW} ${VIEW}`} role="img" aria-label="Radar zařízení podle blízkosti">
        <defs>
          <radialGradient id="radar-glow">
            <stop offset="0%" stopColor="var(--acid)" stopOpacity="0.22" />
            <stop offset="70%" stopColor="var(--acid)" stopOpacity="0.04" />
            <stop offset="100%" stopColor="var(--acid)" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="radar-beam" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="var(--acid)" stopOpacity="0.5" />
            <stop offset="100%" stopColor="var(--acid)" stopOpacity="0" />
          </linearGradient>
        </defs>

        <circle cx={CENTRE} cy={CENTRE} r={MAX_RADIUS} fill="url(#radar-glow)" />

        {RINGS.map((ring, index) => (
          <motion.circle
            key={ring}
            cx={CENTRE}
            cy={CENTRE}
            r={MAX_RADIUS * ring}
            className="radar-ring"
            initial={reduced ? false : { opacity: 0, scale: 0.85 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: DURATION.slow, ease: EASE_OUT, delay: index * 0.08 }}
            style={{ transformBox: "view-box", transformOrigin: `${CENTRE}px ${CENTRE}px` }}
          />
        ))}

        <line x1={CENTRE} y1={20} x2={CENTRE} y2={VIEW - 20} className="radar-cross" />
        <line x1={20} y1={CENTRE} x2={VIEW - 20} y2={CENTRE} className="radar-cross" />

        {!reduced && (
          <motion.g
            className="radar-rotor"
            style={{ transformBox: "view-box", transformOrigin: `${CENTRE}px ${CENTRE}px` }}
            animate={{ rotate: 360 }}
            transition={{ duration: 6, ease: "linear", repeat: Infinity }}
          >
            <path
              d={`M ${CENTRE} ${CENTRE} L ${CENTRE + MAX_RADIUS} ${CENTRE - 40} A ${MAX_RADIUS} ${MAX_RADIUS} 0 0 1 ${CENTRE + MAX_RADIUS} ${CENTRE + 40} Z`}
              fill="url(#radar-beam)"
            />
          </motion.g>
        )}

        {blips.map((blip, index) => (
          <motion.g
            key={blip.id}
            initial={reduced ? false : { opacity: 0, scale: 0 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{
              duration: DURATION.base,
              ease: EASE_OUT,
              delay: reduced ? 0 : 0.3 + index * 0.06,
            }}
            style={{ transformBox: "view-box", transformOrigin: `${blip.x}px ${blip.y}px` }}
          >
            <circle
              cx={blip.x}
              cy={blip.y}
              r={5.5}
              className={blip.located ? "radar-blip radar-blip-located" : "radar-blip"}
            />
            <title>
              {blip.label}
              {blip.proximity === null ? " · blízkost neznámá" : ` · blízkost ${blip.proximity}`}
            </title>
          </motion.g>
        ))}
      </svg>

      <ul className="radar-legend">
        {blips.length === 0 && <li className="radar-legend-empty">Zatím žádná zařízení</li>}
        {blips.map((blip) => (
          <li key={blip.id}>
            <span className={blip.located ? "radar-dot radar-dot-located" : "radar-dot"} />
            <span className="radar-legend-name">{blip.label}</span>
            <span className="radar-legend-value">
              {blip.proximity === null ? "—" : blip.proximity}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
