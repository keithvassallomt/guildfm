import styles from "./Mags.module.css";
import { going, SHORTCUT, useMagsIfAny } from "./MagsProvider";

/** Ask Mags at the foot of the sidebar: "Ctrl K" under it, or the chat it carries on. */
export function AskMags() {
  const mags = useMagsIfAny();
  if (!mags?.allowed) return null;
  const { thread } = mags;
  const sub = thread?.working ? `${thread.working}…` : going(thread) ? `Carry on: ${thread?.title}` : SHORTCUT;
  return (
    <button
      type="button"
      className={styles.ask}
      aria-haspopup="dialog"
      title={`Ask Mags (${SHORTCUT})`}
      onClick={mags.show}
    >
      <img src="/mags.webp" alt="" className={styles.askFace} />
      <span className={styles.askText}>
        <span>Ask Mags</span>
        <span className={styles.askSub}>{sub}</span>
      </span>
    </button>
  );
}

/** Mags' face in a page's header on phones, with a dot while a chat is going. */
export function MagsFace() {
  const mags = useMagsIfAny();
  if (!mags?.allowed) return null;
  const on = going(mags.thread);
  return (
    <button
      type="button"
      className={styles.headerFace}
      aria-haspopup="dialog"
      aria-label={on ? "Ask Mags, a chat is going" : "Ask Mags"}
      onClick={mags.show}
    >
      <img src="/mags.webp" alt="" />
      {on && <span aria-hidden="true" className={styles.dot} />}
    </button>
  );
}
