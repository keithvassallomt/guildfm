import { useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { useChristmas } from "./Season";
import s from "./Season.module.css";
import { cap } from "./snow";

/** How deep the snow on a panel gets, in px, once it's settled. */
const DEPTH = 16;

/** How long the snow takes to settle, from when GuildFM opened. */
const SETTLE_MS = 5 * 60_000;

/** When GuildFM opened, by performance.now(). Snow starts settling then, so a panel on a page
 * opened later already has as much as the rest. */
const OPENED = performance.now();

const STILL = window.matchMedia("(prefers-reduced-motion: reduce)");

/** How settled the snow is, from 0 to 1: a little quicker at first, slowing as it deepens (a
 * quarter after about 40 seconds, three quarters after two and a half minutes). In hundredths,
 * so it only changes when there's something to redraw. Settled at once for reduced motion. */
function settled(): number {
  if (STILL.matches) return 1;
  const t = Math.min(1, (performance.now() - OPENED) / SETTLE_MS);
  return Math.round((1 - (1 - t) ** 2) * 100) / 100;
}

// One clock for every panel's snow, ticking only until it's settled.
const watching = new Set<() => void>();
let ticking = 0;

function watch(changed: () => void): () => void {
  watching.add(changed);
  if (!ticking && settled() < 1) {
    ticking = window.setInterval(() => {
      for (const tell of watching) tell();
      if (settled() >= 1) {
        window.clearInterval(ticking);
        ticking = 0;
      }
    }, 500);
  }
  return () => {
    watching.delete(changed);
  };
}

type Box = { width: number; radius: number; left: number; top: number };

function measure(panel: HTMLElement): Box {
  const css = getComputedStyle(panel);
  const width = panel.offsetWidth;
  // A percentage, as on a pill, is of the panel's size; either way it's at most half of it.
  const given = css.borderTopLeftRadius;
  const radius = given.endsWith("%") ? (parseFloat(given) / 100) * width : parseFloat(given) || 0;
  return {
    width,
    radius: Math.min(radius, width / 2, panel.offsetHeight / 2),
    left: parseFloat(css.borderLeftWidth) || 0,
    top: parseFloat(css.borderTopWidth) || 0,
  };
}

/** Snow settled on the top edge of the panel it's in, at Christmas: fitted to the panel's
 * width and lying round its rounded corners. It starts as a dusting along the edge and builds
 * up over the first five minutes after GuildFM opens, always resting on the panel. The panel needs
 * to be positioned, and not to clip what's outside it. `scale` makes it shallower for something
 * small, such as a button. */
export function SnowCap({ scale = 1, className = "" }: { scale?: number; className?: string }) {
  const christmas = useChristmas();
  const ref = useRef<SVGSVGElement>(null);
  const [box, setBox] = useState<Box | null>(null);
  const [seed] = useState(() => Math.floor(Math.random() * 100000));
  const amount = useSyncExternalStore(watch, settled);

  useLayoutEffect(() => {
    const panel = ref.current?.parentElement;
    if (!christmas || !panel) return;
    const update = () =>
      setBox((was) => {
        const now = measure(panel);
        const same =
          was &&
          was.width === now.width &&
          was.radius === now.radius &&
          was.left === now.left &&
          was.top === now.top;
        return same ? was : now;
      });
    update();
    const resized = new ResizeObserver(update);
    resized.observe(panel);
    return () => resized.disconnect();
  }, [christmas]);

  // The same seed every time, so the lumps stay where they are and only grow.
  const depth = Math.round(DEPTH * scale * amount * 10) / 10;
  const snow = useMemo(
    () => (box && box.width > 0 ? cap(box.width, depth, box.radius, seed) : null),
    [box, depth, seed],
  );

  if (!christmas) return null;
  return (
    <svg
      ref={ref}
      aria-hidden="true"
      className={`${s.cap} ${className}`}
      width={snow?.width ?? 0}
      height={snow?.height ?? 0}
      viewBox={snow ? `0 0 ${snow.width} ${snow.height}` : undefined}
      style={snow && box ? { left: -box.left, top: -(snow.edge + box.top) } : undefined}
    >
      {snow && (
        <>
          <path d={snow.path} className={s.capShade} transform="translate(0 1.5)" />
          <path d={snow.path} className={s.capSnow} />
        </>
      )}
    </svg>
  );
}
