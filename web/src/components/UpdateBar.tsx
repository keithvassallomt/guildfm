import { useState } from "react";
import { useUpdateReady } from "../live/update";
import { Button } from "./Button";
import { Icon } from "./Icon";
import styles from "./UpdateBar.module.css";

/** Offers a new version of GuildFM to a page that's on screen when it arrives. The page also
 * takes it by itself on moving to another page (UpdateWatcher). */
export function UpdateBar() {
  const ready = useUpdateReady();
  const [later, setLater] = useState(false);
  if (!ready || later) return null;

  return (
    <div className={styles.bar} role="status">
      <Icon name="sparkle" size={20} />
      <p className={styles.text}>GuildFM has been updated.</p>
      <Button onClick={() => location.reload()}>Reload</Button>
      <button type="button" className={styles.later} aria-label="Not now" onClick={() => setLater(true)}>
        <Icon name="close" size={18} />
      </button>
    </div>
  );
}
