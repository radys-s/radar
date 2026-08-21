import { useState } from "react";
import { useReducedMotion } from "motion/react";

/**
 * Whether motion should be skipped and content rendered in its settled state.
 *
 * Two cases force this, and the second is easy to miss: browsers stop firing
 * requestAnimationFrame in a hidden tab, so an entrance animation started there
 * never progresses and leaves its content parked at opacity 0. A page restored
 * into a background tab would then look empty. Content must never depend on an
 * animation having run, so when the document is hidden at mount we render the
 * final state directly and simply forgo the entrance.
 */
export function useStaticMotion(): boolean {
  const reduced = useReducedMotion();
  const [hiddenAtMount] = useState(
    () => typeof document !== "undefined" && document.visibilityState === "hidden",
  );
  return Boolean(reduced) || hiddenAtMount;
}
