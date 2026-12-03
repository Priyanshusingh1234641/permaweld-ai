import styles from "./logo-mark.module.css";

// No Permaweld logo asset exists in this repo (confirmed by search) —
// per the design brief's own fallback, "two angled blue glass shapes"
// stand in for a logo mark during the morph transition.
export function LogoMark({ size = 56 }: { size?: number }) {
  return (
    <div style={{ width: size, height: size, position: "relative" }} aria-hidden="true">
      <span className={`${styles.shape} ${styles.shapeOne}`} />
      <span className={`${styles.shape} ${styles.shapeTwo}`} />
    </div>
  );
}
