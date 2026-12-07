import { useCallback, useEffect, useRef, useState } from "react";
import { api, type ChatStatus } from "../api";
import { useLiveEvent } from "../live/LiveProvider";

/** Whether the person can talk to the DJ, and who's on air to talk to. Checked again when the
 * queue or source changes (the settings save as a "queue" event too, so turning the chat off
 * takes the button away straight away) and when the speakers start or stop. */
export function useChatStatus() {
  const [status, setStatus] = useState<ChatStatus | null>(null);
  const playing = useRef<unknown>(null);

  const refresh = useCallback(() => {
    api<ChatStatus>("GET", "/chat/on-air")
      .then(setStatus)
      .catch(() => {});
  }, []);

  useEffect(refresh, [refresh]);
  useLiveEvent("queue", refresh);
  useLiveEvent("playback", (data) => {
    if (data.status !== playing.current) {
      playing.current = data.status;
      refresh();
    }
  });
  // Every page reconnects after a restart, so it's checked again then too.
  useLiveEvent("hello", refresh);

  return { status, refresh };
}
