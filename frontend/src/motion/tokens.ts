import type { Transition, Variants } from "motion/react";

/**
 * One source of truth for movement.
 *
 * The feel is borrowed from motorsport interfaces: things arrive fast and settle
 * without bouncing, because a dashboard has to stay readable while it moves.
 * Every value here is also expressible in CSS, so components that animate
 * without JavaScript stay in step with the ones that do.
 */

/** Matches --ease-out in global.css so CSS and JS transitions agree. */
export const EASE_OUT = [0.22, 1, 0.36, 1] as const;
/** Sharper, for things that should feel driven rather than floated. */
export const EASE_DRIVE = [0.16, 1, 0.3, 1] as const;

export const DURATION = {
  instant: 0.12,
  quick: 0.28,
  base: 0.45,
  slow: 0.7,
  cinematic: 1.1,
} as const;

/** Gap between siblings in a staggered group. */
export const STAGGER = {
  tight: 0.04,
  base: 0.07,
  loose: 0.12,
} as const;

export const transition: Transition = {
  duration: DURATION.base,
  ease: EASE_OUT,
};

export const driveTransition: Transition = {
  duration: DURATION.slow,
  ease: EASE_DRIVE,
};

/** Distance travelled on entrance. Small on purpose - motion should hint, not throw. */
export const TRAVEL = 18;

export const fadeUp: Variants = {
  hidden: { opacity: 0, y: TRAVEL },
  visible: { opacity: 1, y: 0, transition },
};

export const fadeIn: Variants = {
  hidden: { opacity: 0 },
  visible: { opacity: 1, transition },
};

export const scaleIn: Variants = {
  hidden: { opacity: 0, scale: 0.96 },
  visible: { opacity: 1, scale: 1, transition },
};

export function staggerContainer(gap: number = STAGGER.base, delay = 0): Variants {
  return {
    hidden: {},
    visible: {
      transition: { staggerChildren: gap, delayChildren: delay },
    },
  };
}

/** Page-level transition: the outgoing page leaves before the next arrives. */
export const pageVariants: Variants = {
  hidden: { opacity: 0, y: 12 },
  visible: { opacity: 1, y: 0, transition: { duration: DURATION.base, ease: EASE_OUT } },
  exit: { opacity: 0, y: -8, transition: { duration: DURATION.quick, ease: EASE_OUT } },
};

/**
 * Reduced-motion fallback. Content still changes, it just stops travelling -
 * an animation that is merely disabled would leave elements stuck at opacity 0.
 */
export const staticVariants: Variants = {
  hidden: { opacity: 1 },
  visible: { opacity: 1, transition: { duration: 0 } },
  exit: { opacity: 1, transition: { duration: 0 } },
};
