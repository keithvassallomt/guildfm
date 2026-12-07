import { useCallback, useEffect, useState } from "react";
import { type AskedAnnouncement, api, type ChatTry, type ListenerMessage, type ListenerMessages } from "../api";
import { useLiveEvent } from "../live/LiveProvider";
import a from "./Announcements.module.css";
import { describePlayed } from "./announcementText";
import styles from "./Page.module.css";

const TRIED: Record<ChatTry["why"], string> = {
  moderation: "flagged by moderation",
  "off topic": "not about GuildFM",
  reply: "the DJ's reply was swapped for a turn-down",
};

type Tone = "air" | "wait" | "down" | "trick" | "gone";

/** One line of the list: a listener message, an announcement asked for, or a turned-down try. */
type Row = {
  key: string;
  at: string;
  from: string;
  note?: string;
  kind?: string;
  text: string;
  status: string;
  tone: Tone;
};

const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

function messageRow(message: ListenerMessage): Row {
  const [status, tone]: [string, Tone] =
    message.state === "read" && message.read_at
      ? [`On air at ${time(message.read_at)} (${message.dj_name})`, "air"]
      : message.state === "waiting" || message.state === "lined_up"
        ? ["Waiting for the next link", "wait"]
        : message.state === "turned_down"
          ? [`Turned down: ${message.why}`, "down"]
          : [`Dropped: ${message.why}`, "gone"];
  return {
    key: `m${message.id}`,
    at: message.at,
    from: message.sender,
    note: message.named ? undefined : "not named on air",
    text: message.text,
    status,
    tone,
  };
}

function announcementRow(asked: AskedAnnouncement): Row {
  const by = asked.handled_by ? ` by ${asked.handled_by}` : "";
  const [status, tone]: [string, Tone] =
    asked.state === "read" && asked.read_at
      ? [`Read out at ${time(asked.read_at)}${asked.read_by ? ` (${asked.read_by})` : ""}`, "air"]
      : asked.state === "approved"
        ? [`Approved${by}, on air after this song`, "air"]
        : asked.state === "waiting"
          ? ["Waiting for approval", "wait"]
          : asked.state === "turned_down"
            ? [`Turned down${by}${asked.why ? `: ${asked.why}` : ""}`, "down"]
            : [`Dropped: ${asked.why}`, "gone"];
  return { key: `a${asked.id}`, at: asked.at, from: asked.sender, kind: "Announcement", text: asked.text, status, tone };
}

function tryRow(tried: ChatTry): Row {
  return {
    key: `t${tried.at}-${tried.sender}`,
    at: tried.at,
    from: tried.sender,
    text: tried.text,
    status: `Turned down: ${TRIED[tried.why]}`,
    tone: "trick",
  };
}

/** For admins: the last month's listener messages and announcements asked for in Talk to the DJ,
 * and what the DJ turned down from anyone who kept trying. Nothing else of anyone's chat. */
export function ListenerMessagesSection() {
  const [data, setData] = useState<ListenerMessages | null>(null);

  const load = useCallback(() => {
    api<ListenerMessages>("GET", "/chat/listener-messages")
      .then(setData)
      .catch(() => {});
  }, []);
  useEffect(load, [load]);
  useLiveEvent("listener_messages", load);
  useLiveEvent("announcement_requests", load);

  if (!data) return null;
  const rows = [
    ...data.messages.map(messageRow),
    ...data.announcements.map(announcementRow),
    ...data.tries.map(tryRow),
  ].sort((first, second) => second.at.localeCompare(first.at));

  return (
    <section className={styles.section} aria-label="Listener messages">
      <p className={styles.muted}>
        What people asked the DJ to read out. Listener messages don't need approving: they go on air once they've
        passed the checks. Announcements wait for an admin. Both are kept here for 30 days, with what was turned
        down, and the turned-down messages of anyone who kept trying. The rest of people's chats isn't kept.
      </p>
      {rows.length === 0 ? (
        <p className={styles.muted}>Nothing yet.</p>
      ) : (
        <ul className={a.rows}>
          {rows.map((row) => (
            <li key={row.key} className={a.row}>
              <span className={a.rowTime}>{describePlayed(row.at)}</span>
              <span className={a.rowFrom}>
                {row.from}
                {row.note && <span className={a.rowNote}> ({row.note})</span>}
              </span>
              <span className={a.rowText}>
                {row.kind && <span className={a.kind}>{row.kind}</span>}
                {row.text}
              </span>
              <span className={`${a.status} ${a[row.tone]}`}>{row.status}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
