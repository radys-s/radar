import { useEffect, useRef, useState } from "react";
import { animate } from "motion/react";
import { DURATION, EASE_OUT } from "./tokens";
import { useStaticMotion } from "./useStaticMotion";

interface CountUpProps {
  value: number;
  /** Decimal places to render. */
  decimals?: number;
  suffix?: string;
  className?: string;
}

function Animated({ value, decimals, suffix, className }: Required<Omit<CountUpProps, "className">> & { className?: string }) {
  const [shown, setShown] = useState(0);
  const previous = useRef(0);

  useEffect(() => {
    const controls = animate(previous.current, value, {
      duration: DURATION.slow,
      ease: EASE_OUT,
      onUpdate: (latest) => setShown(latest),
    });
    previous.current = value;
    return () => controls.stop();
  }, [value]);

  return (
    <span className={className}>
      {/* The ticking figure is decorative; the settled value below is what
          assistive tech announces, so a screen reader hears "72" once rather
          than every intermediate frame. */}
      <span aria-hidden="true">{shown.toFixed(decimals)}{suffix}</span>
      <span className="visually-hidden">{value.toFixed(decimals)}{suffix}</span>
    </span>
  );
}

/** Counts up to the value on mount and on every change. */
export function CountUp({ value, decimals = 0, suffix = "", className }: CountUpProps) {
  const reduced = useStaticMotion();

  // Rendered plainly rather than animated-to-zero-duration: no state, no
  // effect, and nothing that could leave the number stuck mid-count.
  if (reduced) {
    return <span className={className}>{value.toFixed(decimals)}{suffix}</span>;
  }

  return <Animated value={value} decimals={decimals} suffix={suffix} className={className} />;
}
