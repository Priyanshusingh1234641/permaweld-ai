"use client";
import * as React from "react";
import styles from "./animated-background.module.css";

// Login screen background (owner request, 2026-11-30) — purely
// decorative CSS-only drifting blur blobs (transform/opacity only,
// GPU-friendly). Pauses when the tab is hidden (no point animating
// off-screen) and is fully disabled under prefers-reduced-motion via
// this module's own @media rule, so no JS feature-detection is needed
// for that part.
export function AnimatedBackground() {
  const [paused, setPaused] = React.useState(false);

  React.useEffect(() => {
    function handleVisibility() {
      setPaused(document.hidden);
    }
    document.addEventListener("visibilitychange", handleVisibility);
    return () => document.removeEventListener("visibilitychange", handleVisibility);
  }, []);

  return (
    <div className={`${styles.wrap} ${paused ? styles.paused : ""}`} aria-hidden="true">
      <div className={`${styles.blob} ${styles.blobOne}`} />
      <div className={`${styles.blob} ${styles.blobTwo}`} />
      <div className={`${styles.blob} ${styles.blobThree}`} />
      <div className={styles.streak} />
      <div className={styles.vignette} />
    </div>
  );
}
