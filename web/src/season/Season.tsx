import { createContext, type ReactNode, useContext, useEffect, useLayoutEffect, useMemo, useState } from "react";
import { useWide } from "../components/useWide";
import s from "./Season.module.css";
import "./season.css";
import { flakes, lights } from "./snow";

// Christmas: from 1 December to 31 December each year, by the device's date, GuildFM goes red
// and green, snow falls behind the panels and settles on them (SnowCap.tsx), fairy lights hang
// across the top and the logo wears a Santa hat. On 1 January it's back to normal. Only the
// app itself dresses up: the kiosk, and the pages before signing in, never do.
//
// `?season=christmas` or `?season=off` in the address forces it either way for the rest of the
// browser session, to preview it or check something without it.

const KEY = "guildfm-season";

type Forced = "christmas" | "off" | null;

function forced(): Forced {
  try {
    const asked = new URLSearchParams(window.location.search).get("season");
    if (asked === "christmas" || asked === "off") sessionStorage.setItem(KEY, asked);
    const kept = sessionStorage.getItem(KEY);
    return kept === "christmas" || kept === "off" ? kept : null;
  } catch {
    return null;
  }
}

/** Whether `date` is in the Christmas season: December. */
export function isChristmas(date: Date): boolean {
  return date.getMonth() === 11;
}

/** Whether it's Christmas today, looked at again just after each midnight, so a page left
 * open overnight changes on 1 December and 1 January. */
function useChristmasToday(): boolean {
  const [today, setToday] = useState(() => new Date());
  const force = useMemo(forced, []);

  useEffect(() => {
    const midnight = new Date(today);
    midnight.setHours(24, 0, 1, 0);
    const timer = window.setTimeout(() => setToday(new Date()), midnight.getTime() - Date.now());
    return () => window.clearTimeout(timer);
  }, [today]);

  return force ? force === "christmas" : isChristmas(today);
}

const Christmas = createContext(false);

/** Whether the app is dressed for Christmas. Always false outside the app's shell, so the
 * kiosk and the pages before signing in never are. */
export function useChristmas(): boolean {
  return useContext(Christmas);
}

/** The season, for the app's shell: the colours (season.css, by `data-season` on the page)
 * and the falling snow. */
export function Season({ children }: { children: ReactNode }) {
  const christmas = useChristmasToday();

  // Before the first paint, so the page doesn't flash orange first.
  useLayoutEffect(() => {
    if (!christmas) return;
    const root = document.documentElement;
    root.dataset.season = "christmas";
    return () => {
      delete root.dataset.season;
    };
  }, [christmas]);

  return (
    <Christmas.Provider value={christmas}>
      {christmas && <Snowfall />}
      {children}
    </Christmas.Provider>
  );
}

/** Snow falling behind everything, and a drift building up along the bottom of the window. */
function Snowfall() {
  const wide = useWide();
  const falling = useMemo(() => flakes(wide ? 160 : 90, 7), [wide]);

  return (
    <div aria-hidden="true" className={s.snowfall}>
      {falling.map((flake, i) => (
        <span
          // The flakes never change order.
          key={i}
          className={s.fall}
          style={{
            left: `${flake.x}%`,
            animationDuration: `${flake.fall}s`,
            animationDelay: `${flake.delay}s`,
          }}
        >
          <span
            className={`${s.flake} ${s[flake.sway]}`}
            style={{
              width: flake.size,
              height: flake.size,
              opacity: flake.opacity,
              filter: flake.blur ? `blur(${flake.blur}px)` : undefined,
              animationDuration: `${flake.swaySeconds}s`,
            }}
          />
        </span>
      ))}
      <svg className={s.drift} viewBox="0 0 1280 60" preserveAspectRatio="none">
        <path
          d="M0 60 L0 34 C 90 22 170 40 300 30 S 520 12 660 24 S 900 40 1040 26 S 1210 16 1280 28 L1280 60 Z"
          fill="#b9c6d4"
        />
        <path
          d="M0 60 L0 42 C 120 30 240 48 380 38 S 620 26 760 36 S 1000 50 1140 38 S 1250 34 1280 40 L1280 60 Z"
          fill="#eef3f9"
        />
      </svg>
      <Tree />
    </div>
  );
}

// The tree's lights, on its three tiers, each with its colour.
const TREE_LIGHTS: [number, number, string][] = [
  [45, 38, "#ff4d5e"],
  [56, 45, "#ffc94d"],
  [38, 62, "#4fd08a"],
  [52, 58, "#fff3d6"],
  [64, 70, "#ff4d5e"],
  [33, 76, "#ffc94d"],
  [27, 96, "#fff3d6"],
  [43, 90, "#ff4d5e"],
  [58, 98, "#4fd08a"],
  [73, 92, "#ffc94d"],
  [50, 76, "#8db4ff"],
  [66, 103, "#fff3d6"],
];

/** A Christmas tree with twinkling lights and a star, snow on its branches, planted in a mound
 * of snow in the drift. Hidden on phones, where the panels would cover it. */
function Tree() {
  return (
    <svg className={s.tree} viewBox="0 0 100 135">
      <rect x="44" y="104" width="12" height="22" rx="2" fill="#5a3a26" />
      <path d="M50 52 L89 104 Q50 115 11 104 Z" fill="#1f6b45" />
      <path d="M50 52 L89 104 Q70 110 50 111 Z" fill="#185736" />
      <path d="M13 103 Q50 113 87 103 Q86 107 80 107 Q50 116 20 107 Q14 107 13 103 Z" fill="#f4f8fb" />
      <path d="M50 30 L79 76 Q50 85 21 76 Z" fill="#257a4f" />
      <path d="M50 30 L79 76 Q65 81 50 82 Z" fill="#1d6440" />
      <path d="M23 75 Q50 84 77 75 Q76 79 71 79 Q50 86 29 79 Q24 79 23 75 Z" fill="#f4f8fb" />
      <path d="M50 14 L68 48 Q50 55 32 48 Z" fill="#2f8f5b" />
      <path d="M50 14 L68 48 Q59 52 50 53 Z" fill="#257a4f" />
      <path d="M34 47 Q50 54 66 47 Q65 50 61 50 Q50 55 39 50 Q35 50 34 47 Z" fill="#f4f8fb" />
      {TREE_LIGHTS.map(([x, y, colour], i) => (
        <circle
          key={`${x}-${y}`}
          className={s.treeLight}
          cx={x}
          cy={y}
          r="2.6"
          style={{ fill: colour, color: colour, animationDelay: `${-((i * 0.61) % 2.6)}s` }}
        />
      ))}
      <path
        className={s.star}
        d="M50 2 L52.6 8.4 L59.5 8.9 L54.2 13.3 L55.9 20 L50 16.3 L44.1 20 L45.8 13.3 L40.5 8.9 L47.4 8.4 Z"
        fill="#ffc94d"
      />
      {/* The mound it's planted in, the drift's own white, with a shadow where the trunk goes in. */}
      <path d="M0 135 Q4 122 22 121 Q36 116 50 119 Q64 116 78 121 Q96 122 100 135 Z" fill="#eef3f9" />
      <ellipse cx="50" cy="119.6" rx="8" ry="1.8" fill="#b9c6d4" opacity="0.8" />
    </svg>
  );
}

/** A strand of twinkling lights across the top of the page, at Christmas. */
export function FairyLights() {
  const christmas = useChristmas();
  const wide = useWide();
  const strand = useMemo(() => (wide ? lights(2400, 170, 20) : lights(780, 130, 14)), [wide]);
  if (!christmas) return null;

  return (
    <div aria-hidden="true" className={s.lights}>
      <svg className={s.wire} width={wide ? 2400 : 780} height={wide ? 52 : 40}>
        <path d={strand.wire} />
      </svg>
      {strand.bulbs.map((bulb) => (
        <span
          key={`${bulb.x}`}
          className={s.bulb}
          style={{
            left: bulb.x,
            top: bulb.y,
            background: bulb.colour,
            boxShadow: `0 0 10px 2px ${bulb.glow}`,
            animationDelay: `${bulb.delay}s`,
          }}
        />
      ))}
    </div>
  );
}
