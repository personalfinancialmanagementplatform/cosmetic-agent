import styles from "./FaceGuide.module.css";

type FaceGuideProps = {
  hint?: string;
};

const FACE_OUTLINE = "M150 84 C108 84 77 105 70 145 C64 178 75 216 95 247 C111 273 132 298 150 304 C168 298 189 273 205 247 C225 216 236 178 230 145 C223 105 192 84 150 84 Z";

export function FaceGuide({ hint = "將臉部置於虛線內" }: FaceGuideProps) {
  return <div className={styles.guide}>
    <svg
      className={styles.outline}
      viewBox="0 0 300 400"
      preserveAspectRatio="xMidYMid meet"
      aria-hidden="true"
      focusable="false"
    >
      <path className={styles.contourShadow} d={FACE_OUTLINE} vectorEffect="non-scaling-stroke" />
      <path className={styles.contour} d={FACE_OUTLINE} vectorEffect="non-scaling-stroke" />
      <path className={styles.eyeLine} d="M108 176 H192" vectorEffect="non-scaling-stroke" />
      <path
        className={styles.shoulders}
        d="M30 332 C49 311 77 309 104 299 M196 299 C223 309 251 311 270 332"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
    {hint && <p className={styles.hint}>{hint}</p>}
  </div>;
}
