import styles from "./launch-teaser.module.css";

export default function LaunchTeaserPage() {
  return (
    <main className={styles.page}>
      <div className={styles.glow} aria-hidden="true" />
      <section className={styles.card} aria-labelledby="launch-title">
        <p className={styles.brand}>BLINK AI</p>
        <p className={styles.kicker}>THE NEXT CHAPTER</p>
        <h1 id="launch-title">12/7 見真章</h1>
        <p className={styles.message}>美麗的驚喜，正在準備中。</p>
        <div className={styles.dots} aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
      </section>
    </main>
  );
}
