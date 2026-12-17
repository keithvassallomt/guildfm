import { Link, useLocation } from "react-router";
import { MagsFace } from "../mags/MagsButtons";
import styles from "./HelpLink.module.css";
import { Icon } from "./Icon";

/** The ? in a page's header: the help for the page it's on. On phones Mags' face comes before
 * it, for admins and curators, as every page's header has the ?. */
export function HelpLink() {
  const { pathname } = useLocation();
  return (
    <>
      <MagsFace />
      <Link
        to={`/help?for=${encodeURIComponent(pathname)}`}
        aria-label="Help with this page"
        title="Help with this page"
        className={styles.help}
      >
        <Icon name="help" />
      </Link>
    </>
  );
}
