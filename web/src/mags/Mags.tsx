import { type FormEvent, useEffect, useId, useRef, useState } from "react";
import { api, errorText, type MagsCard, type MagsDone, type MagsMessage, type MagsThread } from "../api";
import { useMe } from "../auth/AuthProvider";
import { Icon } from "../components/Icon";
import { useWide } from "../components/useWide";
import styles from "./Mags.module.css";
import { going, SHORTCUT, useMags } from "./MagsProvider";
import { MagsText } from "./MagsText";

const FACE = "/mags.webp";
// As the server takes it (LONGEST_ASK in guildfm/mags/chat.py).
const LONGEST = 2000;

/** Ask Mags: a pop-up near the top of the page with the page dimmed behind it on computers, the
 * whole screen on phones. The input is at the top, the chat below it, newest at the bottom. */
export function MagsBar() {
  const { allowed, open, hide } = useMags();
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    // It puts the focus on the first thing in it: the input on computers, ready to type, and
    // the back button on phones, where the keyboard would cover the newest lines.
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      className={styles.bar}
      aria-label="Ask Mags"
      // Esc closes the dialog itself; this keeps the app in step.
      onClose={hide}
      // A click on the dialog element itself is a click on the dimmed page around it.
      onClick={(event) => event.target === ref.current && hide()}
    >
      {/* Kept while it's closed, so a half-typed message is still there when it opens again. */}
      {allowed && <Inside />}
    </dialog>
  );
}

function Inside() {
  const { thread, setThread, refresh, hide } = useMags();
  const wide = useWide();
  const me = useMe();
  const inputId = useId();
  const input = useRef<HTMLInputElement>(null);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const working = thread?.working ?? null;
  const started = going(thread);

  const ask = async (event: FormEvent) => {
    event.preventDefault();
    const text = draft.trim();
    if (!text || sending || working) return;
    setSending(text);
    setDraft("");
    setError(null);
    try {
      setThread(await api<MagsThread>("POST", "/mags", { text }));
    } catch (caught) {
      setError(errorText(caught));
      setDraft(text);
    } finally {
      setSending(null);
    }
  };

  const startAgain = async () => {
    setError(null);
    try {
      await api("DELETE", "/mags");
      setThread({ on: true, title: "", working: null, messages: [] });
    } catch (caught) {
      setError(errorText(caught));
    }
    refresh();
    input.current?.focus();
  };

  // The server keeps their message before Mags answers, and the chat comes back with it.
  const last = thread?.messages.at(-1);
  const saved = !!sending && last?.kind === "me" && last.text === sending;
  const placeholder = working ? "Mags is on it…" : started ? "Reply to Mags…" : "Ask Mags to do something…";
  const send = !!draft.trim() && !sending && !working;

  const newChat = (
    <button
      type="button"
      className={styles.iconButton}
      aria-label="New chat"
      title="New chat"
      disabled={!started && !working}
      onClick={startAgain}
    >
      <Icon name="plus" size={22} />
    </button>
  );

  return (
    <div className={styles.inside}>
      <form className={styles.top} onSubmit={ask}>
        {!wide && (
          <button type="button" className={styles.iconButton} aria-label="Close, the chat stays" onClick={hide}>
            <Icon name="back" size={22} />
          </button>
        )}
        <div className={styles.field}>
          <img src={FACE} alt="" className={styles.fieldFace} />
          <label htmlFor={inputId} className="visually-hidden">
            Message Mags
          </label>
          <input
            ref={input}
            id={inputId}
            value={draft}
            maxLength={LONGEST}
            autoComplete="off"
            enterKeyHint="send"
            placeholder={placeholder}
            className={styles.input}
            onChange={(event) => setDraft(event.target.value)}
          />
          {!wide && (
            <button type="submit" className={styles.send} aria-label="Send" disabled={!send}>
              <Icon name="arrowUp" size={18} strokeWidth={2.4} />
            </button>
          )}
        </div>
        {newChat}
        {wide && (
          <button type="button" className={styles.esc} aria-label="Close, the chat stays" onClick={hide}>
            Esc
          </button>
        )}
      </form>

      <div className={styles.thread}>
        <div className={styles.lines} aria-live="polite">
          <p className={styles.acting}>
            <Icon name="lock" size={14} />
            Mags can do what you can · {me.display_name}, {me.role}
          </p>
          {!started && !sending && (
            <p className={styles.fine}>
              Ask in your own words for anything you could do in GuildFM yourself. Big changes wait for your OK.
            </p>
          )}
          {thread?.messages.map((message) => (
            <Line key={message.id} message={message} onLink={hide} />
          ))}
          {sending && !saved && <p className={styles.mine}>{sending}</p>}
          {(working || sending) && <Working doing={working ?? "Thinking"} />}
          {error && (
            <p role="alert" className={styles.error}>
              {error}
            </p>
          )}
        </div>
      </div>

      {wide && (
        <footer className={styles.footer}>
          <span>The chat stays when you change page or reload, until you start a new one.</span>
          <kbd className={styles.kbd}>{SHORTCUT}</kbd>
        </footer>
      )}
    </div>
  );
}

function Working({ doing }: { doing: string }) {
  return (
    <div className={styles.from}>
      <img src={FACE} alt="" className={styles.face} />
      <span className={styles.working} role="status">
        <span aria-hidden="true" className={styles.dots}>
          <span />
          <span />
          <span />
        </span>
        {doing}…
      </span>
    </div>
  );
}

function Line({ message, onLink }: { message: MagsMessage; onLink: () => void }) {
  switch (message.kind) {
    case "me":
      return <p className={styles.mine}>{message.text}</p>;
    case "receipt":
      return (
        <p className={styles.receipt}>
          <Icon name="check" size={16} strokeWidth={2.4} />
          {message.text}
        </p>
      );
    case "card":
      return message.card && <Card id={message.id} card={message.card} />;
    default:
      return message.text ? (
        <div className={styles.from}>
          <img src={FACE} alt="" className={styles.face} />
          <div className={styles.theirs}>
            <span className="visually-hidden">Mags: </span>
            <MagsText text={message.text} onLink={onLink} />
          </div>
        </div>
      ) : null;
  }
}

/** How a card that never ran ended. One that ran says how each change went. */
const ENDED: Partial<Record<MagsCard["state"], string>> = {
  cancelled: "Cancelled. Nothing changed.",
  stale: "This card has gone stale, so nothing changed. Ask Mags again.",
};

/** Big changes from one message, written by GuildFM from the calls themselves, waiting for an OK.
 * Do it makes them in order, as the person pressing it. */
function Card({ id, card }: { id: number; card: MagsCard }) {
  const { setThread, refresh, once, keepOnce } = useMags();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const waiting = card.state === "waiting";
  const danger = card.items.some((item) => item.danger);
  const shown = once[id] ?? [];

  const press = async (what: "do" | "cancel") => {
    setBusy(true);
    setError(null);
    try {
      if (what === "do") {
        const done = await api<MagsDone>("POST", `/mags/cards/${id}/do`);
        keepOnce(id, done.once);
        setThread(done.thread);
      } else {
        setThread(await api<MagsThread>("POST", `/mags/cards/${id}/cancel`));
      }
    } catch (caught) {
      setError(errorText(caught));
      refresh();
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className={styles.card} aria-label={waiting ? "Needs your OK" : "Changes"}>
      {waiting && (
        <span className={styles.needs}>
          <Icon name="alert" size={14} strokeWidth={2.2} />
          Needs your OK
        </span>
      )}
      {card.items.map((item, i) => (
        <div key={i} className={styles.item}>
          <h3 className={styles.itemTitle}>{item.title}</h3>
          {item.about && <p className={styles.about}>{item.about}</p>}
          {(item.details.length > 0 || item.changes.length > 0) && (
            <dl className={styles.fields}>
              {item.details.map((detail) => (
                <div key={detail.label} className={styles.fieldRow}>
                  <dt>{detail.label}</dt>
                  <dd>{detail.value}</dd>
                </div>
              ))}
              {item.changes.map((change) => (
                <div key={change.label} className={styles.fieldRow}>
                  <dt>
                    {change.label}
                    <span className={styles.changed}>Changed</span>
                  </dt>
                  <dd>{change.after || "Nothing"}</dd>
                  <dd className={styles.was}>Was: {change.before || "nothing"}</dd>
                </div>
              ))}
            </dl>
          )}
          {item.outcome && (
            <p className={item.outcome.ok ? styles.ok : styles.no}>
              <Icon name={item.outcome.ok ? "check" : "alert"} size={16} strokeWidth={2.4} />
              {item.outcome.ok ? "Done" : item.outcome.problem || "GuildFM said no."}
            </p>
          )}
          {Object.entries(shown[i] ?? {}).map(([key, value]) => (
            <Once key={key} name={key} value={value} />
          ))}
        </div>
      ))}
      {waiting ? (
        <div className={styles.buttons}>
          <button
            type="button"
            className={`${styles.doIt} ${danger ? styles.danger : ""}`}
            disabled={busy}
            onClick={() => press("do")}
          >
            {busy ? "Doing it…" : "Do it"}
          </button>
          <button type="button" className={styles.cancel} disabled={busy} onClick={() => press("cancel")}>
            Cancel
          </button>
        </div>
      ) : (
        ENDED[card.state] && <p className={styles.ended}>{ENDED[card.state]}</p>
      )}
      {error && (
        <p role="alert" className={styles.error}>
          {error}
        </p>
      )}
    </section>
  );
}

/** Shown this once and never kept, such as a new account's temporary password. */
function Once({ name, value }: { name: string; value: string }) {
  const words = name.replaceAll("_", " ");
  return (
    <div className={styles.once}>
      <span className={styles.onceLabel}>{words.charAt(0).toUpperCase() + words.slice(1)}</span>
      <span className={styles.onceValue}>{value}</span>
      <span className={styles.onceHint}>
        {name.includes("password")
          ? "Shown this once. Pass it on in person: they choose a new one when they sign in."
          : "Shown this once."}
      </span>
    </div>
  );
}
