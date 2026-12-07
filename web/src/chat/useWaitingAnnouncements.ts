import { useCallback, useEffect, useState } from "react";
import { api, type WaitingAnnouncement } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { useLiveEvent } from "../live/LiveProvider";

/** For admins: announcements people asked the DJ for, waiting for approval, oldest first. Kept up
 * to date as they're sent and handled. Null for anyone who can't approve them. */
export function useWaitingAnnouncements(): WaitingAnnouncement[] | null {
  const { can } = useAuth();
  const allowed = can("announce");
  const [waiting, setWaiting] = useState<WaitingAnnouncement[] | null>(null);

  const load = useCallback(() => {
    if (!allowed) return;
    api<{ waiting: WaitingAnnouncement[] }>("GET", "/chat/announcements")
      .then((found) => setWaiting(found.waiting))
      .catch(() => {});
  }, [allowed]);

  useEffect(load, [load]);
  useLiveEvent("announcement_requests", load);
  useLiveEvent("hello", load);

  return allowed ? waiting : null;
}
