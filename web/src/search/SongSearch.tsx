import { useEffect, useRef, useState } from "react";
import {
  api,
  errorText,
  type FoundTrack,
  type PlaylistDetail,
  type QueueState,
  type SearchAlbum,
  type SearchArtist,
  type SearchResult,
  type SearchTrack,
} from "../api";
import { useAuth, useMe } from "../auth/AuthProvider";
import { Button } from "../components/Button";
import { Icon } from "../components/Icon";
import { FormError } from "../components/TextField";
import page from "../pages/Page.module.css";
import { AlbumView, albumLine } from "./AlbumView";
import search from "./SongSearch.module.css";
import { TrackRow } from "./TrackRow";

/** Phone typing averages about 330 ms a letter, so a shorter pause searched for half-typed
 *  words, each one of Spotify's searches. 600 ms waits out about 70% of those pauses. */
const TYPING_PAUSE_MS = 600;
/** Fewer letters than this match too much to be worth one of Spotify's searches while someone
 *  is still typing, so they wait for Enter (which still finds U2). */
const SHORTEST_SEARCH = 3;

/** The results showing, and how many new songs the last page brought. */
type Shown = SearchResult & { fresh: number };

export type SearchChanges = { q?: string | null; artist?: string | null };

/** Where Add puts a song: in the queue as a request, or into a playlist. */
export type AddTo =
  | { to: "queue"; queue: QueueState | null; onQueue: (queue: QueueState) => void }
  | { to: "playlist"; playlist: PlaylistDetail; onPlaylist: (playlist: PlaylistDetail) => void };

type Props = {
  /** The search, kept wherever the caller likes: the address bar, or local state. */
  query: string;
  artist: string | null;
  onChange: (changes: SearchChanges) => void;
  addTo: AddTo;
  autoFocus?: boolean;
};

/** Search Spotify and add songs: as requests (the Queue screen) or to a playlist (the playlist
 *  screen). Whole albums can go into a playlist, and into the queue for curators and admins. */
export function SongSearch({ query, artist, onChange, addTo, autoFocus }: Props) {
  const [typed, setTyped] = useState(query);
  const [result, setResult] = useState<Shown | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [added, setAdded] = useState<string | null>(null);
  // An album opened from the results.
  const [album, setAlbum] = useState<SearchAlbum | null>(null);
  // A search too short to go by itself, sent anyway because the person pressed Enter.
  const [entered, setEntered] = useState<string | null>(null);
  const trimmed = query.trim();
  const term = trimmed.length >= SHORTEST_SEARCH || entered === trimmed ? trimmed : "";
  const latest = useRef(0);
  const input = useRef<HTMLInputElement>(null);
  const more = useRef<HTMLButtonElement>(null);
  const me = useMe();
  const { can } = useAuth();
  const queue = addTo.to === "queue" ? addTo.queue : null;
  // Admins have no request cap.
  const unlimited = me.role === "admin";
  const capped = !!queue && !unlimited && queue.mine >= queue.request_cap;
  const inPlaylist = new Set(addTo.to === "playlist" ? addTo.playlist.items.map((i) => i.id) : []);
  const isAdded = (track: FoundTrack) =>
    addTo.to === "queue" ? track.queued : inPlaylist.has(track.id);
  const albums = addTo.to === "playlist" || can("manage_queue");

  // In a dialog, the browser focuses the first button; the search box is what people want.
  useEffect(() => {
    if (!autoFocus) return;
    const frame = window.requestAnimationFrame(() => input.current?.focus());
    return () => window.cancelAnimationFrame(frame);
  }, [autoFocus]);

  const run = async (offset: number, append: boolean) => {
    const request = ++latest.current;
    setLoading(true);
    setError(null);
    try {
      const wanted = new URLSearchParams({ offset: String(offset) });
      if (term) wanted.set("q", term);
      if (artist) wanted.set("artist", artist);
      if (albums) wanted.set("albums", "true");
      const found = await api<SearchResult>("GET", `/search?${wanted}`);
      if (request !== latest.current) return; // a newer search has started
      setResult((current) => {
        if (!append || !current) return { ...found, fresh: found.tracks.length };
        // Later pages are songs only, so the artists and albums from the first page stay.
        // Spotify's pages can overlap; songs already showing aren't shown twice.
        const shown = new Set(current.tracks.map((track) => track.id));
        const fresh = found.tracks.filter((track) => !shown.has(track.id));
        return {
          ...current,
          tracks: [...current.tracks, ...fresh],
          next_offset: found.next_offset,
          fresh: fresh.length,
        };
      });
    } catch (caught) {
      if (request === latest.current) setError(errorText(caught));
    } finally {
      if (request === latest.current) setLoading(false);
    }
  };

  // Wait for a pause in typing before searching.
  useEffect(() => {
    if (typed === query) return;
    const timer = window.setTimeout(() => onChange({ q: typed }), TYPING_PAUSE_MS);
    return () => window.clearTimeout(timer);
  });

  // Search again whenever the query or artist changes. One or two letters on their own wait for
  // Enter; within an artist, the artist's songs show until there's more to go on.
  useEffect(() => {
    setAlbum(null);
    if (!term && !artist) {
      latest.current++;
      setResult(null);
      setError(null);
      setLoading(false);
      return;
    }
    run(0, false);
  }, [term, artist]);

  // Spotify gives 10 songs at a time. The next 10 load by themselves when the person scrolls
  // "Show more" into view: only after a scroll, not just because it's showing, and not after a
  // page that brought no new songs or an error. An artist's songs come from a plain search for
  // their name, so a page can add one song or none, and loading on while the button stayed in
  // view once fetched 68 pages in a minute, against a daily quota. The button always works.
  useEffect(() => {
    const button = more.current;
    const next = result?.next_offset;
    if (!button || next == null || !result?.fresh || loading || error) return;
    let showing = false;
    let scrolled = false;
    let started = false;
    const load = () => {
      if (started || !showing || !scrolled) return;
      started = true;
      run(next, true);
    };
    const watcher = new IntersectionObserver((entries) => {
      showing = entries.some((entry) => entry.isIntersecting);
      load();
    });
    // The page scrolling, or whatever the results scroll inside, not some other box.
    const onScroll = (event: Event) => {
      if (!(event.target instanceof Node) || !event.target.contains(button)) return;
      scrolled = true;
      load();
    };
    watcher.observe(button);
    document.addEventListener("scroll", onScroll, { capture: true, passive: true });
    return () => {
      watcher.disconnect();
      document.removeEventListener("scroll", onScroll, { capture: true });
    };
  }, [result, loading, error]);

  const add = async (track: SearchTrack) => {
    setError(null);
    try {
      if (addTo.to === "queue") {
        addTo.onQueue(await api<QueueState>("POST", "/queue", { track_id: track.id }));
        setResult((current) =>
          current && {
            ...current,
            tracks: current.tracks.map((t) => (t.id === track.id ? { ...t, queued: true } : t)),
          },
        );
        setAdded(`Added ${track.title} to the queue.`);
      } else {
        addTo.onPlaylist(
          await api<PlaylistDetail>("POST", `/playlists/${addTo.playlist.id}/tracks`, {
            track_id: track.id,
          }),
        );
        setAdded(`Added ${track.title} to ${addTo.playlist.name}.`);
      }
    } catch (caught) {
      setAdded(null);
      setError(errorText(caught));
    }
  };

  const pickArtist = (picked: SearchArtist) => {
    setTyped("");
    onChange({ q: null, artist: picked.name });
  };

  return (
    <div className={search.search}>
      <div className={search.top}>
        <div className={search.box}>
          <label htmlFor="song-search" className="visually-hidden">
            {albums ? "Search for songs, artists and albums" : "Search for songs and artists"}
          </label>
          <Icon name="search" size={20} />
          <input
            ref={input}
            id="song-search"
            type="search"
            value={typed}
            placeholder={
              artist ? `Search within ${artist}` : albums ? "Songs, artists or albums" : "Songs or artists"
            }
            autoComplete="off"
            spellCheck={false}
            enterKeyHint="search"
            onChange={(event) => setTyped(event.target.value)}
            onKeyDown={(event) => {
              // Enter searches straight away, even for one or two letters.
              if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
              setEntered(typed.trim());
              if (typed !== query) onChange({ q: typed });
            }}
            className={search.input}
          />
          {typed && (
            <button
              type="button"
              aria-label="Clear search"
              className={search.clear}
              onClick={() => {
                setTyped("");
                onChange({ q: null });
                input.current?.focus();
              }}
            >
              <Icon name="close" size={18} />
            </button>
          )}
        </div>
        {queue && (
          <span className={search.count}>
            Your requests: <strong>{queue.mine}</strong>
            {unlimited ? " (no limit for admins)" : ` of ${queue.request_cap}`}
          </span>
        )}
      </div>

      {artist && (
        <div className={search.filter}>
          <span className={page.muted}>Tracks by</span>
          <button
            type="button"
            className={search.filterChip}
            aria-label={`Stop showing only ${artist}`}
            onClick={() => onChange({ artist: null })}
          >
            {artist}
            <Icon name="close" size={14} strokeWidth={2.4} />
          </button>
        </div>
      )}

      <FormError message={error} />
      <p role="status" className={search.added}>
        {added}
      </p>

      {!result && loading && <p className={page.muted}>Searching...</p>}

      {!result && !loading && !error && (
        <section className={page.empty}>
          <h2 className={page.emptyTitle}>Find something to play</h2>
          <p className={page.emptyText}>
            {typed.trim() && typed.trim().length < SHORTEST_SEARCH
              ? `Keep typing, or press Enter to search for “${typed.trim()}”.`
              : albums
                ? "Search Spotify for a song, an artist or an album."
                : "Search Spotify for a song or an artist."}
          </p>
        </section>
      )}

      {album && (
        <AlbumView
          album={album}
          addTo={addTo}
          capped={capped}
          onAdd={add}
          onBack={() => setAlbum(null)}
          onAdded={setAdded}
          onError={setError}
        />
      )}

      {!album && result && result.artists.length > 0 && (
        <section aria-labelledby="found-artists" className={page.section}>
          <h2 id="found-artists" className={search.heading}>
            Artists
          </h2>
          <div className={search.artists}>
            {result.artists.map((found) => (
              <button
                key={found.id}
                type="button"
                className={search.artist}
                onClick={() => pickArtist(found)}
              >
                {found.art_url ? (
                  <img src={found.art_url} alt="" className={search.artistArt} />
                ) : (
                  <span aria-hidden="true" className={search.artistArt}>
                    {found.name.charAt(0)}
                  </span>
                )}
                {found.name}
              </button>
            ))}
          </div>
        </section>
      )}

      {!album && result && result.albums.length > 0 && (
        <section aria-labelledby="found-albums" className={page.section}>
          <h2 id="found-albums" className={search.heading}>
            Albums
          </h2>
          <ul className={search.results}>
            {result.albums.map((found) => (
              <li key={found.id}>
                <button
                  type="button"
                  className={`${search.track} ${search.albumRow}`}
                  onClick={() => {
                    setAdded(null);
                    setAlbum(found);
                  }}
                >
                  {found.art_url ? (
                    <img src={found.art_url} alt="" loading="lazy" className={search.art} />
                  ) : (
                    <span aria-hidden="true" className={search.art} />
                  )}
                  <span className={search.text}>
                    <span className={search.title}>{found.name}</span>
                    <span className={search.meta}>{albumLine(found)}</span>
                  </span>
                  <Icon name="chevronRight" size={18} />
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {!album && result && (
        <section aria-labelledby="found-tracks" className={page.section}>
          <h2 id="found-tracks" className={search.heading}>
            Tracks
          </h2>
          {result.tracks.length === 0 ? (
            <p className={page.muted}>No tracks match that search.</p>
          ) : (
            <ul className={search.results}>
              {result.tracks.map((track) => (
                <TrackRow
                  key={track.id}
                  track={track}
                  added={isAdded(track)}
                  addedLabel={addTo.to === "queue" ? "In queue" : "In playlist"}
                  capped={capped}
                  onAdd={add}
                />
              ))}
            </ul>
          )}
          {result.next_offset !== null && (
            <Button
              ref={more}
              variant="secondary"
              disabled={loading}
              onClick={() => run(result.next_offset ?? 0, true)}
              className={search.more}
            >
              {loading ? "Loading..." : "Show more"}
            </Button>
          )}
          {capped && (
            <p className={page.muted}>
              You've used all {queue?.request_cap} requests. You can add more once one of yours
              has played.
            </p>
          )}
          <p className={search.note}>Results from Spotify.</p>
        </section>
      )}
    </div>
  );
}
