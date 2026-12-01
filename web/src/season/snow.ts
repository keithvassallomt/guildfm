// The shapes of the Christmas season (Season.tsx): snow settled on a panel, flakes falling,
// and a strand of fairy lights. Each is made from a seed, so it comes out the same every time.

/** Numbers from 0 to 1, the same run for the same seed. */
export function seeded(seed: number): () => number {
  let s = (Math.abs(Math.floor(seed)) * 9301 + 49297) % 233280;
  return () => {
    s = (s * 9301 + 49297) % 233280;
    return s / 233280;
  };
}

/** Snow settled on a panel's top edge, `depth` px at most. */
export type Cap = {
  width: number;
  height: number;
  /** How far the panel's top edge is from the top of the drawing. */
  edge: number;
  path: string;
};

/** How far round each rounded corner the snow reaches. */
const SPILL_DEGREES = 62;

/** Snow lying along the top edge of a panel `width` px wide (border included) whose corners
 * have radius `radius`: lumpy along the top, and spilling part of the way round each corner,
 * thinning as it goes, so it follows the curve instead of sticking out past it. At any depth,
 * even none, there's a thin layer all along, so new snow is a dusting lying on the panel. The
 * same seed puts the lumps in the same places at every depth, so snow building up only grows. */
export function cap(width: number, depth: number, radius: number, seed: number): Cap {
  const next = seeded(seed);
  const r = Math.max(0, Math.min(radius, width / 2));
  const thick = Math.max(2, depth * 0.55);
  const edge = Math.max(depth, thick + 1) + 2;
  const steps = 12;
  const at = (cx: number, dir: number, s: number, rad: number) => {
    const angle = ((-90 + dir * SPILL_DEGREES * s) * Math.PI) / 180;
    return `${(cx + rad * Math.cos(angle)).toFixed(1)} ${(edge + r + rad * Math.sin(angle)).toFixed(1)}`;
  };
  // Over the corner, out to its tip; and underneath, lying on the corner itself.
  const over = (cx: number, dir: number, s: number) =>
    at(cx, dir, s, r + 1.2 + (thick - 1.2) * (1 - s) ** 1.4);
  const under = (cx: number, dir: number, s: number) => at(cx, dir, s, Math.max(0, r - 0.5));

  let path = `M ${over(r, -1, 1)}`;
  for (let i = steps - 1; i >= 0; i--) path += ` L ${over(r, -1, i / steps)}`;
  let x = r;
  const end = width - r;
  while (x < end - 0.5) {
    let nx = Math.min(end, x + 14 + next() * 24);
    if (end - nx < 10) nx = end;
    const peak = Math.max(0, edge - Math.max(thick + 1, depth * (0.8 + next() * 0.5)));
    const rise = Math.max(thick, depth * (0.5 + next() * 0.3));
    const ny = nx === end ? edge - thick : edge - rise;
    path += ` Q ${((x + nx) / 2).toFixed(1)} ${peak.toFixed(1)} ${nx.toFixed(1)} ${ny.toFixed(1)}`;
    x = nx;
  }
  for (let i = 1; i <= steps; i++) path += ` L ${over(width - r, 1, i / steps)}`;
  for (let i = steps; i >= 0; i--) path += ` L ${under(width - r, 1, i / steps)}`;
  for (let i = 0; i <= steps; i++) path += ` L ${under(r, -1, i / steps)}`;
  return { width, height: Math.ceil(edge + r * 0.6 + 4), edge, path: `${path} Z` };
}

export type Flake = {
  /** Across the window, in %. */
  x: number;
  size: number;
  /** Seconds to fall the height of the window. */
  fall: number;
  /** Negative, so it starts part of the way down. */
  delay: number;
  opacity: number;
  sway: "s1" | "s2" | "s3";
  swaySeconds: number;
  blur: number;
};

/** `count` flakes, the bigger ones nearer and quicker. */
export function flakes(count: number, seed: number): Flake[] {
  const next = seeded(seed);
  return Array.from({ length: count }, () => {
    const big = next() < 0.18;
    const size = big ? 3.5 + next() * 2.5 : 1.5 + next() * 2;
    const fall = 22 - size * 2.2 + next() * 6;
    return {
      x: Math.round(next() * 10000) / 100,
      size: Math.round(size * 10) / 10,
      fall: Math.round(fall * 10) / 10,
      delay: -Math.round(next() * fall * 10) / 10,
      opacity: Math.round((0.3 + next() * 0.55) * 100) / 100,
      sway: (["s1", "s2", "s3"] as const)[Math.floor(next() * 3)],
      swaySeconds: Math.round((2.4 + next() * 3) * 10) / 10,
      blur: big ? 0.6 : 0,
    };
  });
}

export type Bulb = { x: number; y: number; colour: string; glow: string; delay: number };

const BULBS = [
  ["#ff4d5e", "rgba(255, 77, 94, 0.55)"],
  ["#ffc94d", "rgba(255, 201, 77, 0.55)"],
  ["#4fd08a", "rgba(79, 208, 138, 0.5)"],
  ["#fff3d6", "rgba(255, 243, 214, 0.5)"],
] as const;

/** A strand of lights `width` px long, hung from hooks every `step` px and sagging `sag` px
 * between them, with three bulbs to each sag. */
export function lights(width: number, step: number, sag: number): { wire: string; bulbs: Bulb[] } {
  let wire = "M 0 4";
  const bulbs: Bulb[] = [];
  let n = 0;
  for (let x0 = 0; x0 < width; x0 += step) {
    wire += ` Q ${x0 + step / 2} ${4 + 2 * sag} ${x0 + step} 4`;
    for (const t of [0.2, 0.5, 0.8]) {
      const [colour, glow] = BULBS[n % BULBS.length];
      bulbs.push({
        x: Math.round((x0 + step * t) * 10) / 10,
        y: Math.round((4 + 4 * sag * t * (1 - t)) * 10) / 10,
        colour,
        glow,
        delay: -Math.round(((n * 0.73) % 2.6) * 100) / 100,
      });
      n++;
    }
  }
  return { wire, bulbs };
}
