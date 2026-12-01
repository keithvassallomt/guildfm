import { useChristmas } from "../season/Season";
import { LOGO_PATH, LOGO_TRANSFORM, LOGO_VIEWBOX } from "./logoPath";
import styles from "./Logo.module.css";

/** The GuildFM logo: the building and its aerial over the name. It's filled with the current
 * text colour, so setting `color` recolours it; it's the accent orange unless told otherwise.
 * A `festive` one wears a Santa hat at Christmas, on the building's top-left corner (the
 * aerial's waves fill the top right). */
export function Logo({ className = "", festive = false }: { className?: string; festive?: boolean }) {
  const christmas = useChristmas();
  return (
    <svg className={`${styles.logo} ${className}`} viewBox={LOGO_VIEWBOX} role="img" aria-label="GuildFM">
      <path transform={LOGO_TRANSFORM} fill="currentColor" d={LOGO_PATH} />
      {festive && christmas && (
        // Drawn 34 by 30, tipped back 12 degrees, and scaled up to the logo's units.
        <g aria-hidden="true" transform="translate(7.6 15.1) scale(2.52) rotate(-12 12 25)">
          <path d="M3 24 C 6 12 14 4 27 7 C 24 11 21 16 22 24 Z" fill="#c62e2e" />
          <path d="M14 9 C 18 7 23 6 27 7 C 25 9 23.5 11 22.5 14 Z" fill="#8e1c1c" />
          <circle cx="28.4" cy="7" r="3.6" fill="#fff6ee" />
          <rect x="1" y="21" width="24" height="7" rx="3.5" fill="#fff6ee" />
        </g>
      )}
    </svg>
  );
}
