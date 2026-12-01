import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { useChristmas } from "./Season";
import s from "./Season.module.css";
import { cap } from "./snow";

/** How deep the snow on a panel gets, in px, once it's settled. */
const DEPTH = 16;

/** When GuildFM opened, by performance.now(). Snow starts settling then, so a panel on a page
 * opened later already has as much as the rest. */
const OPENED = performance.now();

type Box = { width: number; height: number; radius: number; left: number; top: number };

function measure(panel: HTMLElement): Box {
  const css = getComputedStyle(panel);
  const width = panel.offsetWidth;
  const height = panel.offsetHeight;
  // A percentage, as on a pill, is of the panel's size; either way it's at most half of it.
  const given = css.borderTopLeftRadius;
  const radius = given.endsWith("%") ? (parseFloat(given) / 100) * width : parseFloat(given) || 0;
  return {
    width,
    height,
    radius: Math.min(radius, width / 2, height / 2),
    left: parseFloat(css.borderLeftWidth) || 0,
    top: parseFloat(css.borderTopWidth) || 0,
  };
}

/** Snow settled on the top edge of the panel it's in, at Christmas: fitted to the panel's
 * width and wrapping round its rounded corners. It builds up gradually from when GuildFM opens.
 * The panel needs to be positioned, and not to clip what's outside it. `scale` makes it
 * shallower for something small, such as a button. */
export function SnowCap({ scale = 1, className = "" }: { scale?: number; className?: string }) {
  const christmas = useChristmas();
  const ref = useRef<SVGSVGElement>(null);
  const [box, setBox] = useState<Box | null>(null);
  const [seed] = useState(() => Math.floor(Math.random() * 100000));
  const [settling] = useState(() => (performance.now() - OPENED) / 1000);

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
    const watch = new ResizeObserver(update);
    watch.observe(panel);
    return () => watch.disconnect();
  }, [christmas]);

  const snow = useMemo(
    () =>
      box && box.width > 0 ? cap(box.width, Math.max(4, Math.round(DEPTH * scale)), box.radius, seed) : null,
    [box, scale, seed],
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
      style={
        snow && box
          ? {
              left: -box.left,
              top: -(snow.edge + box.top),
              transformOrigin: `50% ${snow.edge}px`,
              animationDelay: `${-settling}s`,
            }
          : undefined
      }
    >
      {snow && (
        <>
          <path d={snow.path} className={s.capShade} transform="translate(0 2)" />
          <path d={snow.path} className={s.capSnow} />
        </>
      )}
    </svg>
  );
}
