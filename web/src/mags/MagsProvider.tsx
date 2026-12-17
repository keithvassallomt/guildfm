import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api, type MagsThread } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { useLiveEvent } from "../live/LiveProvider";

/** What's shown once after Do it, by the card's message id: never kept, so a reload loses it. */
type Once = Record<number, Record<string, string>[]>;

type MagsValue = {
  /** Admins and curators, while Mags is turned on in Settings. */
  allowed: boolean;
  /** Their running chat, null until it's loaded. */
  thread: MagsThread | null;
  setThread: (thread: MagsThread) => void;
  refresh: () => void;
  open: boolean;
  show: () => void;
  hide: () => void;
  once: Once;
  keepOnce: (messageId: number, once: Record<string, string>[]) => void;
};

const MagsContext = createContext<MagsValue | null>(null);

/** Ctrl K, or Cmd K on a Mac, as the sidebar button shows it. */
export const SHORTCUT = /Mac|iPhone|iPad/.test(navigator.userAgent) ? "⌘ K" : "Ctrl K";

type Props = {
  open: boolean;
  onOpen: () => void;
  onClose: () => void;
  children: ReactNode;
};

/** Mags, the station manager: their running chat, kept on the server and fetched again whenever
 * Mags says something, and whether the bar is open. Ctrl K or Cmd K opens it from any page. */
export function MagsProvider({ open, onOpen, onClose, children }: Props) {
  const { can } = useAuth();
  const asks = can("ask_mags");
  const [thread, setThread] = useState<MagsThread | null>(null);
  const [once, setOnce] = useState<Once>({});
  // Only the newest fetch counts, so an older one finishing late can't undo a newer one.
  const asked = useRef(0);

  const refresh = useCallback(() => {
    if (!asks) return;
    const mine = ++asked.current;
    api<MagsThread>("GET", "/mags")
      .then((fetched) => {
        if (mine === asked.current) setThread(fetched);
      })
      .catch(() => {});
  }, [asks]);
  // Only shown once the chat says Mags is on.
  const allowed = asks && !!thread?.on;

  const set = useCallback((fetched: MagsThread) => {
    asked.current += 1;
    setThread(fetched);
  }, []);

  useEffect(refresh, [refresh]);
  // What Mags is doing straight away, then the chat itself, with any receipt or answer.
  useLiveEvent("mags", (data) => {
    const working = typeof data.working === "string" ? data.working : null;
    setThread((current) => current && { ...current, working });
    refresh();
  });
  // Every page reconnects after a restart, which ends any answer under way.
  useLiveEvent("hello", refresh);
  // Turned on or off in Settings.
  useLiveEvent("mags_on", refresh);

  useEffect(() => {
    if (!allowed) return;
    const key = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey) return;
      if (event.key.toLowerCase() !== "k") return;
      // Taken from the browser, where it would search.
      event.preventDefault();
      if (open) onClose();
      else onOpen();
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [allowed, open, onOpen, onClose]);

  const keepOnce = useCallback((messageId: number, shown: Record<string, string>[]) => {
    if (shown.some((values) => Object.keys(values).length > 0)) {
      setOnce((current) => ({ ...current, [messageId]: shown }));
    }
  }, []);

  const value = useMemo(
    () => ({
      allowed,
      thread,
      setThread: set,
      refresh,
      open: allowed && open,
      show: onOpen,
      hide: onClose,
      once,
      keepOnce,
    }),
    [allowed, thread, set, refresh, open, onOpen, onClose, once, keepOnce],
  );
  return <MagsContext value={value}>{children}</MagsContext>;
}

export function useMags(): MagsValue {
  const value = useContext(MagsContext);
  if (!value) throw new Error("useMags must be used inside MagsProvider");
  return value;
}

/** For parts that can show outside the app's frame too, such as a page header. */
export function useMagsIfAny(): MagsValue | null {
  return useContext(MagsContext);
}

/** A chat is going: it has something in it. */
export function going(thread: MagsThread | null): boolean {
  return !!thread && thread.messages.length > 0;
}
