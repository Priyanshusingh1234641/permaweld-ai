"use client";
import * as React from "react";
import { motion, type HTMLMotionProps } from "motion/react";
import styles from "./glass-card.module.css";

type GlassCardProps = Omit<HTMLMotionProps<"div">, "children"> & { children?: React.ReactNode };

// The central "glassy" panel every login step renders inside —
// translucent, blurred, with two decorative cut-corner glass accents.
// A motion.div itself (not a wrapped child) so callers can pass `layout`
// directly to get the card's own size animated smoothly between steps
// (app/login/use-card-morph.ts's transition).
export const GlassCard = React.forwardRef<HTMLDivElement, GlassCardProps>(function GlassCard(
  { className, children, ...props },
  ref
) {
  return (
    <motion.div ref={ref} className={`${styles.card} ${className ?? ""}`} {...props}>
      <span className={`${styles.accent} ${styles.accentTopLeft}`} aria-hidden="true" />
      <span className={`${styles.accent} ${styles.accentBottomRight}`} aria-hidden="true" />
      <div className={styles.body}>{children}</div>
    </motion.div>
  );
});
