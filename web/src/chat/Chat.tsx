import { type FormEvent, useCallback, useEffect, useId, useRef, useState } from "react";
import {
  api,
  type ChatCard,
  type ChatDraft,
  type ChatHost,
  type ChatMessage,
  type ChatStatus,
  errorText,
} from "../api";
import { useAuth } from "../auth/AuthProvider";
import { Avatar } from "../components/Avatar";
import { Icon } from "../components/Icon";
import { useLiveEvent } from "../live/LiveProvider";
import styles from "./Chat.module.css";

/** What to say, a tap away. Each is sent as it is. */
const SUGGESTIONS = [
  "What's playing?",
  "What's next?",
  "What played earlier?",
  "Play something upbeat",
  "Liven it up",
  "Make an announcement",
];
const SHOUT_OUT = "Say good morning to everyone";

const LONGEST = 500;

type OnAir = NonNullable<ChatStatus["on_air"]>;

/** Who's answering, as the chat shows them: a stand-in covering, or the host. */
type Face = { name: string; art_url: string | null };

function faceOf(onAir: OnAir, host: ChatHost | undefined): Face {
  if (onAir.stand_in) return { name: onAir.stand_in.name, art_url: onAir.stand_in.art_url };
  return host ?? onAir.hosts[0];
}

type Props = {
  status: ChatStatus | null;
  open: boolean;
  onOpen: () => void;
  onClose: () => void;
  /** Check who's on air again, after the DJ answers. */
  onChanged: () => void;
};

/** Talk to the DJ: a button with the on-air DJ's face while a station with a DJ is on, opening
 * the chat, a sheet on phones and a panel docked on the right on computers. */
export function Chat({ status, open, onOpen, onClose, onChanged }: Props) {
  const [unread, setUnread] = useState(false);
  const onAir = status?.can_chat ? status.on_air : null;

  // A reply while the chat's closed, such as one that came after it was closed.
  useLiveEvent("chat", () => {
    if (!open) setUnread(true);
  });

  useEffect(() => {
    if (open) setUnread(false);
  }, [open]);

  return (
    <>
      {onAir && !open && <ChatButton onAir={onAir} unread={unread} onOpen={onOpen} />}
      {open && status && <ChatPanel status={status} onClose={onClose} onChanged={onChanged} />}
    </>
  );
}

function ChatButton({ onAir, unread, onOpen }: { onAir: OnAir; unread: boolean; onOpen: () => void }) {
  const hosts = onAir.talk ? onAir.hosts.slice(0, 2) : [faceOf(onAir, undefined)];
  const names = hosts.map((host) => host.name).join(" and ");
  return (
    <button
      type="button"
      className={`${styles.button} ${hosts.length > 1 ? styles.pair : ""}`}
      aria-label={`Talk to ${names}, ${hosts.length > 1 ? "the DJs" : "the DJ"}${unread ? ". New reply" : ""}`}
      aria-haspopup="dialog"
      onClick={onOpen}
    >
      {hosts.map((host) => (
        <span key={host.name} className={styles.buttonFace}>
          <Avatar name={host.name} url={host.art_url} size={hosts.length > 1 ? 44 : 58} />
        </span>
      ))}
      <span aria-hidden="true" className={styles.bubble}>
        <Icon name="chat" size={14} />
      </span>
      {unread && <span aria-hidden="true" className={styles.unread} />}
    </button>
  );
}

function ChatPanel({
  status,
  onClose,
  onChanged,
}: {
  status: ChatStatus;
  onClose: () => void;
  onChanged: () => void;
}) {
  const titleId = useId();
  const inputId = useId();
  const input = useRef<HTMLInputElement>(null);
  const [messages, setMessages] = useState<ChatMessage[] | null>(null);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [picked, setPicked] = useState<number | null>(null);
  const onAir = status.can_chat ? status.on_air : null;

  const load = useCallback(() => {
    api<{ messages: ChatMessage[] }>("GET", "/chat")
      .then(({ messages }) => setMessages(messages))
      .catch(() => {});
  }, []);

  useEffect(load, [load]);
  // Their other open pages, and songs offered changing place in the queue.
  useLiveEvent("chat", load);
  useLiveEvent("queue", load);

  useEffect(() => {
    // Ready to type on a computer. Not on a phone, where the keyboard would cover the thread.
    if (window.matchMedia("(min-width: 768px)").matches) input.current?.focus({ preventScroll: true });
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [onClose]);

  // On a talk station: the host they tapped, else whoever answered last, else the server's pick.
  const lastDJ = [...(messages ?? [])].reverse().find((m) => m.kind === "dj")?.dj_name;
  const host =
    onAir &&
    (onAir.hosts.find((h) => h.id === picked) ??
      onAir.hosts.find((h) => h.name === lastDJ) ??
      onAir.hosts.find((h) => h.id === onAir.answering_id));
  const face = onAir ? faceOf(onAir, host ?? undefined) : null;
  // The server saves their message before the DJ answers, and the thread reloads with it, so
  // it's shown once, from the thread, rather than again as the one being sent.
  const last = messages?.at(-1);
  const saved = !!sending && last?.kind === "me" && last.text === sending;

  const say = async (text: string) => {
    const clean = text.trim();
    if (!clean || sending) return;
    setSending(clean);
    setDraft("");
    setError(null);
    try {
      const { messages } = await api<{ messages: ChatMessage[] }>("POST", "/chat", {
        text: clean,
        host_id: onAir?.talk ? (host?.id ?? null) : null,
      });
      setMessages(messages);
      setPicked(null);
      onChanged();
    } catch (caught) {
      setError(errorText(caught));
      setDraft(clean);
    } finally {
      setSending(null);
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    say(draft);
  };

  const closed = !status.can_chat
    ? "The DJ's stopped taking messages."
    : !onAir
      ? "There's no DJ on air just now. The chat's back when a station with a DJ comes on."
      : null;

  return (
    <>
      <div className={styles.backdrop} onClick={onClose} aria-hidden="true" />
      <section role="dialog" aria-labelledby={titleId} className={styles.panel}>
        <span aria-hidden="true" className={styles.handle} />
        <header className={styles.header}>
          <div className={styles.headerTop}>
            {face && !onAir?.talk && <Avatar name={face.name} url={face.art_url} size={46} />}
            <div className={styles.headerText}>
              <h2 id={titleId} className={styles.title}>
                {!face ? "Talk to the DJ" : onAir?.talk ? `Talking to ${face.name}` : face.name}
              </h2>
              {onAir && (
                <span className={styles.onAir}>
                  <span aria-hidden="true" className={styles.light} />
                  {onAir.stand_in
                    ? `Covering for ${onAir.stand_in.for_name} on ${onAir.station}`
                    : `On air on ${onAir.station}`}
                </span>
              )}
            </div>
            <button type="button" aria-label="Close the chat" className={styles.close} onClick={onClose}>
              <Icon name="close" size={22} />
            </button>
          </div>
          {onAir?.talk && host && (
            <div role="group" aria-label="Who answers" className={styles.hosts}>
              {onAir.hosts.map((h) => (
                <button
                  key={h.id}
                  type="button"
                  aria-pressed={h.id === host.id}
                  className={styles.host}
                  onClick={() => setPicked(h.id)}
                >
                  <Avatar name={h.name} url={h.art_url} size={40} />
                  <span className={styles.hostText}>
                    <span className={styles.hostName}>{h.name}</span>
                    <span className={styles.hostHint}>{h.id === host.id ? "Answering" : "Tap to talk instead"}</span>
                  </span>
                </button>
              ))}
            </div>
          )}
        </header>

        <div className={styles.thread}>
          <div className={styles.lines} aria-live="polite">
            <p className={styles.fine}>
              Chats clear every night. Admins only see listener messages, announcements, and what the DJ turns down
              from someone who keeps trying.
            </p>
            {messages?.length === 0 && face && (
              <p className={styles.fine}>
                Ask {face.name} for a song, what's on or what played earlier
                {status.listener_messages ? ", send a shout-out to read out on air," : ""} ask for an announcement, or
                steer the music. {face.name} can request songs for you, the same as the Request button.
              </p>
            )}
            {messages?.map((message) => (
              <Line
                key={message.id}
                message={message}
                onChanged={load}
                onThread={setMessages}
                onChange={() => input.current?.focus()}
              />
            ))}
            {sending && (
              <>
                {!saved && <p className={styles.mine}>{sending}</p>}
                <div className={styles.from}>
                  {face && <Avatar name={face.name} url={face.art_url} size={28} />}
                  <span className={styles.dots} role="status" aria-label={`${face?.name ?? "The DJ"} is typing`}>
                    <span />
                    <span />
                    <span />
                  </span>
                </div>
              </>
            )}
          </div>
        </div>

        <footer className={styles.footer}>
          {closed ? (
            <p className={styles.closedNote}>{closed}</p>
          ) : (
            <>
              <div className={styles.suggestions}>
                {(status.listener_messages ? [SUGGESTIONS[0], SHOUT_OUT, ...SUGGESTIONS.slice(1)] : SUGGESTIONS).map((text) => (
                  <button key={text} type="button" className={styles.suggestion} disabled={!!sending} onClick={() => say(text)}>
                    {text}
                  </button>
                ))}
              </div>
              {error && (
                <p role="alert" className={styles.error}>
                  {error}
                </p>
              )}
              <form className={styles.compose} onSubmit={submit}>
                <label htmlFor={inputId} className={styles.hidden}>
                  Message {face?.name ?? "the DJ"}
                </label>
                <input
                  ref={input}
                  id={inputId}
                  value={draft}
                  maxLength={LONGEST}
                  autoComplete="off"
                  enterKeyHint="send"
                  placeholder={`Message ${face?.name ?? "the DJ"}`}
                  className={styles.input}
                  onChange={(event) => setDraft(event.target.value)}
                />
                <button type="submit" aria-label="Send" className={styles.send} disabled={!draft.trim() || !!sending}>
                  <Icon name="send" size={20} strokeWidth={2.4} />
                </button>
              </form>
            </>
          )}
        </footer>
      </section>
    </>
  );
}

type LineProps = {
  message: ChatMessage;
  onChanged: () => void;
  /** Today's chat, as the server sends it back after a draft's button. */
  onThread: (messages: ChatMessage[]) => void;
  /** Change it: ready to type what it should say. */
  onChange: () => void;
};

function Line({ message, onChanged, onThread, onChange }: LineProps) {
  if (message.kind === "note") {
    return (
      <span className={styles.note}>
        <Icon name="mic" size={15} />
        {message.text}
      </span>
    );
  }
  if (message.kind === "me") return <p className={styles.mine}>{message.text}</p>;
  return (
    <div className={styles.from}>
      <Avatar name={message.dj_name} url={message.dj_art} size={28} />
      <div className={styles.fromBody}>
        <p className={styles.theirs}>
          <span className={styles.hidden}>{message.dj_name}: </span>
          {message.text}
        </p>
        {message.cards.length > 0 && (
          <ul className={styles.cards}>
            {message.cards.map((card) => (
              <Card key={card.track.id} card={card} onChanged={onChanged} />
            ))}
          </ul>
        )}
        {message.announcement && <Draft draft={message.announcement} onThread={onThread} onChange={onChange} />}
        {message.chip && (
          <div className={styles.chipRow}>
            <span className={`${styles.chip} ${styles[message.chip.tone]}`}>{message.chip.text}</span>
            {message.chip.undo && <BackToNormal onThread={onThread} />}
          </div>
        )}
      </div>
    </div>
  );
}

/** Undo a nudge to the music: the station picks as usual again. Curators and admins. */
function BackToNormal({ onThread }: { onThread: (messages: ChatMessage[]) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const undo = async () => {
    setBusy(true);
    setError(null);
    try {
      const { messages } = await api<{ messages: ChatMessage[] }>("POST", "/chat/steer/normal");
      onThread(messages);
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <button type="button" className={styles.undo} disabled={busy} onClick={undo}>
        Back to normal
      </button>
      {error && (
        <p role="alert" className={styles.cardError}>
          {error}
        </p>
      )}
    </>
  );
}

const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

/** Where a sent announcement has got to, under its draft. */
function draftChip(draft: ChatDraft): { text: string; tone: "accent" | "warn" } | null {
  switch (draft.state) {
    case "waiting":
      return { text: "Waiting for an admin", tone: "warn" };
    case "approved":
      return { text: "Approved: on air after this song", tone: "accent" };
    case "read":
      return { text: draft.read_at ? `Read out at ${time(draft.read_at)}` : "Read out", tone: "accent" };
    case "turned_down":
      return { text: draft.why ? `Turned down: ${draft.why}` : "Turned down", tone: "warn" };
    case "dropped":
      return { text: "Didn't go out", tone: "warn" };
    default:
      return null;
  }
}

/** An announcement the DJ wrote up: Send for approval (straight out for an admin) or Change it. */
function Draft({
  draft,
  onThread,
  onChange,
}: {
  draft: ChatDraft;
  onThread: (messages: ChatMessage[]) => void;
  onChange: () => void;
}) {
  const { can } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const chip = draftChip(draft);

  const act = async (what: "send" | "change") => {
    setBusy(true);
    setError(null);
    try {
      const { messages } = await api<{ messages: ChatMessage[] }>(
        "POST",
        `/chat/announcements/${draft.id}/${what}`,
      );
      onThread(messages);
      if (what === "change") onChange();
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className={`${styles.draft} ${draft.state === "replaced" ? styles.replaced : ""}`}>
        <span className={styles.draftLabel}>Announcement</span>
        <span className={styles.draftText}>{draft.text}</span>
        {draft.state === "draft" && (
          <div className={styles.draftButtons}>
            <button type="button" className={styles.request} disabled={busy} onClick={() => act("send")}>
              {can("announce") ? "Read it out" : "Send for approval"}
            </button>
            <button type="button" className={styles.secondary} disabled={busy} onClick={() => act("change")}>
              Change it
            </button>
          </div>
        )}
        {error && (
          <p role="alert" className={styles.cardError}>
            {error}
          </p>
        )}
      </div>
      {chip && <span className={`${styles.chip} ${styles[chip.tone]}`}>{chip.text}</span>}
    </>
  );
}

/** A song the DJ offered: Request is the app's usual request, with no AI involved. */
function Card({ card, onChanged }: { card: ChatCard; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { track } = card;

  const request = async () => {
    setBusy(true);
    setError(null);
    try {
      await api("POST", "/queue", { track_id: track.id });
      onChanged();
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setBusy(false);
    }
  };

  return (
    <li className={styles.card}>
      <div className={styles.cardRow}>
        {track.art_url ? (
          <img src={track.art_url} alt="" className={styles.cover} />
        ) : (
          <span aria-hidden="true" className={styles.cover} />
        )}
        <span className={styles.cardText}>
          <span className={styles.cardTitle}>{track.title}</span>
          <span className={styles.cardArtist}>
            {track.artists} · {track.album}
          </span>
        </span>
        {card.state === "open" ? (
          <button
            type="button"
            className={styles.request}
            disabled={busy}
            aria-label={`Request ${track.title} by ${track.artists}`}
            onClick={request}
          >
            {busy ? "Adding..." : "Request"}
          </button>
        ) : (
          <span className={`${styles.cardState} ${card.state === "mine" ? styles.cardMine : ""}`}>{card.label}</span>
        )}
      </div>
      {error && (
        <p role="alert" className={styles.cardError}>
          {error}
        </p>
      )}
    </li>
  );
}
