import { useEffect, useRef } from "react";
import { useLocation } from "react-router";
import { useLiveEvent } from "./LiveProvider";
import { markUpdateReady, updatesHeld, useUpdateReady } from "./update";

// The front end this page is running, as GuildFM wrote it into the page. Vite's own server
// leaves the placeholder, so pages opened while developing never update themselves.
const BUILD = document.querySelector<HTMLMetaElement>('meta[name="guildfm-build"]')?.content;
const KNOWN = BUILD !== undefined && BUILD !== "__BUILD__";

// The kiosk waits this long after the last touch, so nobody is cut off mid-request.
const KIOSK_IDLE_MS = 60_000;
// How often a page that has to wait looks again.
const RECHECK_MS = 5_000;

/** Notices a newer front end. Every open page reconnects when GuildFM restarts after an
 * update, and the server's hello says which build it's serving. */
function useNewBuild(): boolean {
  useLiveEvent("hello", (data) => {
    if (KNOWN && typeof data.build === "string" && data.build !== BUILD) markUpdateReady();
  });
  return useUpdateReady();
}

// Inputs that don't hold anything typed, so changing them loses nothing.
const NOT_TEXT = new Set(["checkbox", "radio", "range", "color", "file", "button", "submit", "reset"]);

function isText(target: EventTarget | null): boolean {
  if (target instanceof HTMLTextAreaElement) return true;
  if (target instanceof HTMLInputElement) return !NOT_TEXT.has(target.type);
  return target instanceof HTMLElement && target.isContentEditable;
}

/** In the app, a new version loads by itself where nobody will notice: in a tab that's out of
 * sight, or on moving to another page. Until then the bar (UpdateBar) offers it. Inside
 * LiveProvider, beside the routes, so it hears the first hello whatever page is open. */
export function UpdateWatcher() {
  const ready = useNewBuild();
  const { pathname } = useLocation();
  const page = useRef(pathname);
  // Text typed on this page may not be saved, and not every form says when it isn't, so a tab
  // out of sight leaves it alone until someone moves to another page.
  const typed = useRef(false);

  useEffect(() => {
    const input = (event: Event) => {
      if (isText(event.target)) typed.current = true;
    };
    document.addEventListener("input", input, true);
    return () => document.removeEventListener("input", input, true);
  }, []);

  // Moving to another page. A page with unsaved changes has asked first (useLeaveGuard) and let
  // go of its hold by now, so what still holds is monitor audio or a change being sent.
  useEffect(() => {
    if (pathname === page.current) return;
    page.current = pathname;
    typed.current = false;
    if (ready && !updatesHeld()) location.reload();
  }, [pathname, ready]);

  useEffect(() => {
    if (!ready) return;
    const unseen = () => {
      if (document.visibilityState === "hidden" && !typed.current && !updatesHeld()) {
        location.reload();
      }
    };
    unseen();
    document.addEventListener("visibilitychange", unseen);
    const again = window.setInterval(unseen, RECHECK_MS);
    return () => {
      document.removeEventListener("visibilitychange", unseen);
      window.clearInterval(again);
    };
  }, [ready]);

  return null;
}

/** The kiosk takes a new version once nobody has touched it for a minute. There's nobody to
 * tap a Reload button, and it never moves to another page. */
export function KioskUpdateWatcher() {
  const ready = useNewBuild();
  const touched = useRef(0);

  useEffect(() => {
    touched.current = Date.now();
    const touch = () => {
      touched.current = Date.now();
    };
    window.addEventListener("pointerdown", touch, true);
    window.addEventListener("keydown", touch, true);
    return () => {
      window.removeEventListener("pointerdown", touch, true);
      window.removeEventListener("keydown", touch, true);
    };
  }, []);

  useEffect(() => {
    if (!ready) return;
    const idle = () => {
      if (Date.now() - touched.current >= KIOSK_IDLE_MS && !updatesHeld()) location.reload();
    };
    idle();
    const again = window.setInterval(idle, RECHECK_MS);
    return () => window.clearInterval(again);
  }, [ready]);

  return null;
}
