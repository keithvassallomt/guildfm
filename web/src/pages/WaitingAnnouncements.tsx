import { useId, useState } from "react";
import { api, errorText, type Role, type WaitingAnnouncement } from "../api";
import { Button } from "../components/Button";
import a from "./Announcements.module.css";
import styles from "./Page.module.css";

const ROLES: Record<Role, string> = { user: "user", curator: "curator", admin: "admin", kiosk: "kiosk" };

const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

/** For admins: announcements people asked the DJ for, to approve (as they are or edited) or turn
 * down. Approved, the DJ on air reads it out after the current song. */
export function WaitingSection({
  waiting,
  onDone,
}: {
  waiting: WaitingAnnouncement[];
  /** Says what happened, as a toast. */
  onDone: (said: string) => void;
}) {
  return (
    <section className={styles.section} aria-label="Waiting for approval">
      <p className={styles.muted}>
        Announcements people asked the DJ for. Once you approve one, the DJ on air reads it out after the song
        that's on. Turned down, the person hears why in their chat. Any not dealt with by the end of the day are
        dropped.
      </p>
      {waiting.length === 0 ? (
        <p className={styles.muted}>Nothing's waiting for approval.</p>
      ) : (
        <ul className={a.cards}>
          {waiting.map((request) => (
            <Request key={request.id} request={request} onDone={onDone} />
          ))}
        </ul>
      )}
    </section>
  );
}

function Request({ request, onDone }: { request: WaitingAnnouncement; onDone: (said: string) => void }) {
  const textId = useId();
  const whyId = useId();
  const [text, setText] = useState(request.text);
  const [editing, setEditing] = useState(false);
  const [declining, setDeclining] = useState(false);
  const [why, setWhy] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const act = async (what: "approve" | "turn-down") => {
    setBusy(true);
    setError(null);
    try {
      if (what === "approve") {
        const changed = text.trim() !== request.text ? text.trim() : null;
        await api("POST", `/chat/announcements/${request.id}/approve`, { text: changed });
        onDone("Approved. The DJ reads it out after the song that's on.");
      } else {
        await api("POST", `/chat/announcements/${request.id}/turn-down`, { why: why.trim() });
        onDone(`Turned down. ${request.sender} hears about it in their chat.`);
      }
    } catch (caught) {
      setError(errorText(caught));
      setBusy(false);
    }
  };

  return (
    <li className={`${a.card} ${a.request}`}>
      <div className={a.requestFrom}>
        <span aria-hidden="true" className={a.initial}>
          {request.sender.charAt(0)}
        </span>
        <span>
          <span className={a.sender}>{request.sender}</span>, {ROLES[request.role]} · asked {request.dj_name} at{" "}
          {time(request.at)}
        </span>
      </div>
      <p className={a.asked}>
        What they wrote: <q>{request.asked}</q>
      </p>
      {editing ? (
        <>
          <label htmlFor={textId} className={a.hidden}>
            The announcement
          </label>
          <textarea
            id={textId}
            className={a.textarea}
            rows={3}
            maxLength={600}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </>
      ) : (
        <p className={a.proposed}>{text}</p>
      )}
      {declining ? (
        <div className={a.decline}>
          <div className={a.why}>
            <label htmlFor={whyId} className={a.whyLabel}>
              Why <span className={a.optional}>(optional, they'll see it)</span>
            </label>
            <input
              id={whyId}
              className={a.input}
              maxLength={200}
              value={why}
              placeholder="Not one for the whole Guild."
              onChange={(event) => setWhy(event.target.value)}
            />
          </div>
          <Button disabled={busy} onClick={() => act("turn-down")}>
            Turn down
          </Button>
          <Button variant="secondary" disabled={busy} onClick={() => setDeclining(false)}>
            Cancel
          </Button>
        </div>
      ) : (
        <div className={a.requestActions}>
          <Button disabled={busy || !text.trim()} onClick={() => act("approve")}>
            Approve
          </Button>
          <Button variant="secondary" disabled={busy} onClick={() => setEditing(!editing)}>
            {editing ? "Done editing" : "Edit"}
          </Button>
          <Button variant="secondary" disabled={busy} onClick={() => setDeclining(true)}>
            Turn down
          </Button>
        </div>
      )}
      {error && (
        <p role="alert" className={a.problem}>
          {error}
        </p>
      )}
    </li>
  );
}
