import { useRef, type ElementType, type ReactNode } from "react";
import { motion, useInView } from "motion/react";
import { fadeUp, staggerContainer, staticVariants, STAGGER } from "./tokens";
import { useStaticMotion } from "./useStaticMotion";

interface RevealProps {
  children: ReactNode;
  /** Delay before this element starts, in seconds. */
  delay?: number;
  className?: string;
  as?: ElementType;
  /** Fraction of the element that must be visible before it animates. */
  amount?: number;
}

/**
 * Reveals its content once, when scrolled into view.
 *
 * Deliberately one-shot: content that re-animates every time it scrolls past
 * turns a dashboard into a fidget toy. Under `prefers-reduced-motion` the
 * content renders plainly rather than disappearing, and it is always present in
 * the DOM so it stays reachable by assistive tech and by tests.
 */
export function Reveal({
  children,
  delay = 0,
  className,
  as = "div",
  amount = 0.2,
}: RevealProps) {
  const ref = useRef<HTMLDivElement>(null);
  const reduced = useStaticMotion();
  const inView = useInView(ref, { once: true, amount });
  const Component = motion[as as keyof typeof motion] as typeof motion.div;

  if (reduced) {
    return (
      <Component ref={ref} className={className} variants={staticVariants}>
        {children}
      </Component>
    );
  }

  return (
    <Component
      ref={ref}
      className={className}
      variants={fadeUp}
      initial="hidden"
      animate={inView ? "visible" : "hidden"}
      transition={{ delay }}
    >
      {children}
    </Component>
  );
}

interface RevealGroupProps {
  children: ReactNode;
  className?: string;
  as?: ElementType;
  gap?: number;
  amount?: number;
}

/**
 * Reveals its children one after another, so a group reads as a sequence
 * instead of everything landing at once.
 */
export function RevealGroup({
  children,
  className,
  as = "div",
  gap = STAGGER.base,
  amount = 0.15,
}: RevealGroupProps) {
  const ref = useRef<HTMLDivElement>(null);
  const reduced = useStaticMotion();
  const inView = useInView(ref, { once: true, amount });
  const Component = motion[as as keyof typeof motion] as typeof motion.div;

  return (
    <Component
      ref={ref}
      className={className}
      variants={reduced ? staticVariants : staggerContainer(gap)}
      initial="hidden"
      animate={reduced || inView ? "visible" : "hidden"}
    >
      {children}
    </Component>
  );
}

/** A single item inside a RevealGroup. */
export function RevealItem({
  children,
  className,
  as = "div",
}: {
  children: ReactNode;
  className?: string;
  as?: ElementType;
}) {
  const reduced = useStaticMotion();
  const Component = motion[as as keyof typeof motion] as typeof motion.div;
  return (
    <Component className={className} variants={reduced ? staticVariants : fadeUp}>
      {children}
    </Component>
  );
}
