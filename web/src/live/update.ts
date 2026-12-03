import { useEffect, useSyncExternalStore } from "react";

// Reasons an open page mustn't reload by itself for a new version just now: unsaved changes,
// monitor audio playing, a change on its way to the server.
let holding = 0;

/** Keeps a new version of GuildFM from reloading this page until the returned function is
 * called. */
export function holdUpdates(): () => void {
  holding += 1;
  let released = false;
  return () => {
    if (released) return;
    released = true;
    holding -= 1;
  };
}

/** While `active`, a new version of GuildFM waits for this page instead of reloading it. */
export function useHoldUpdates(active: boolean) {
  useEffect(() => (active ? holdUpdates() : undefined), [active]);
}

export const updatesHeld = () => holding > 0;

// Whether GuildFM has a newer front end than the one this page is running. Once it does, it
// stays that way until the page reloads.
let ready = false;
const listeners = new Set<() => void>();

export function markUpdateReady() {
  if (ready) return;
  ready = true;
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** Whether a new version of GuildFM is waiting for this page to reload. */
export function useUpdateReady(): boolean {
  return useSyncExternalStore(subscribe, () => ready);
}
