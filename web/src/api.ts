import { holdUpdates } from "./live/update";

/** A kiosk is the touchscreen in the office, which shows its own screen instead of the app. */
export type Role = "user" | "curator" | "admin" | "kiosk";

export type Permission =
  | "add_tracks"
  | "vote"
  | "remove_own_tracks"
  | "manage_queue"
  | "manage_playlists"
  | "create_stations"
  | "plan_lineups"
  | "switch_source"
  | "transport"
  | "control_playback"
  | "announce"
  | "manage_users"
  | "change_settings"
  | "ask_mags";

export type User = {
  id: number;
  username: string;
  display_name: string;
  role: Role;
  announce_requests: boolean;
  must_change_password: boolean;
  /** Their photo, if they've added one. */
  avatar_url: string | null;
};

/** A version's "What's new": Markdown, read like a help topic. */
export type Note = { version: string; text: string };

/** Someone, as shown beside their requests. */
/** Someone beside their requests. Someone anonymous (Announce my requests off) comes as
 * "Anonymous", with no id or photo, but to the admins and themselves as "Priya (Anonymous)". */
export type Person = { id: number; display_name: string; avatar_url: string | null; anonymous: boolean };

export type Me = User & { permissions: Permission[] };

export type TemporaryPassword = { user: User; temporary_password: string };

export type PlaybackStatus = "offline" | "stopped" | "playing" | "paused" | "idle" | "overridden";

export type Room = {
  uid: string;
  name: string;
  model: string;
  volume: number;
  in_group: boolean;
  on_tv: boolean;
};

export type PlaybackState = {
  status: PlaybackStatus;
  error: string | null;
  coordinator: string | null;
  track: {
    title: string;
    artist: string;
    album: string;
    art_url: string | null;
    duration: number;
    position: number;
    /** Whether GuildFM put this track on, rather than someone else. */
    ours: boolean;
    /** Whether the speakers are playing it, even while GuildFM itself is stopped. */
    playing: boolean;
  } | null;
  /** What Previous does now, or null when it's unavailable (greyed out). */
  previous: "back" | "restart" | null;
  /** The speakers won't start any songs just now, so GuildFM is waiting and trying again. */
  cant_start: boolean;
  /** An announcement is playing. */
  announcing: boolean;
  /** The station's DJ is talking. */
  dj_talking: boolean;
  /** A station is playing a jingle. */
  jingle: boolean;
  /** Who's talking or what's on, while one of those is: the DJ's name, a talk show's hosts or a
   * jingle's title. Null for an announcement, or when none is on. */
  clip_title: string | null;
  /** The faces of whoever's talking while the DJ is on: the DJ's, a stand-in's, or a talk
   * show's hosts'. Empty when none is on, or none has an avatar yet. */
  clip_avatars: string[];
  group_volume: number | null;
  rooms: Room[];
  hours: PlaybackHours | null;
  /** Monitor mode: GuildFM plays in browsers instead of on the speakers. */
  monitor: boolean;
};

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

/** How long a command to the speakers gets before the buttons are given back. */
export const COMMAND_TIMEOUT = 20_000;

/** fetch, except that a change on its way to GuildFM holds back a new version, which would
 * otherwise reload the page and cut it off. */
async function send(url: string, init: RequestInit): Promise<Response> {
  const release = init.method === "GET" ? undefined : holdUpdates();
  try {
    return await fetch(url, init);
  } finally {
    release?.();
  }
}

/** Calls the GuildFM API and returns its JSON, or throws an ApiError with a readable message.
 * With `timeout`, it gives up waiting after that many milliseconds. */
export async function api<T>(method: Method, path: string, body?: unknown, timeout?: number): Promise<T> {
  const abort = new AbortController();
  const timer = timeout === undefined ? undefined : setTimeout(() => abort.abort(), timeout);
  let response: Response;
  try {
    response = await send(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: abort.signal,
    });
  } catch (caught) {
    // GuildFM may still do it, so the person checks before trying again.
    if (abort.signal.aborted) throw new ApiError(0, "No answer from GuildFM yet. Check what's playing before trying again.");
    throw caught;
  } finally {
    clearTimeout(timer);
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, errorMessage(data));
  return data as T;
}

/** Asks the API for audio, such as a voice preview, and returns it as a Blob. */
export async function apiAudio(path: string, body: unknown): Promise<Blob> {
  const response = await send(`/api${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new ApiError(response.status, errorMessage(data));
  }
  return response.blob();
}

/** Sends a file, such as a photo, as the request body, and returns the JSON answer. */
export async function apiUpload<T>(path: string, file: Blob, method: "PUT" | "POST" = "PUT"): Promise<T> {
  const response = await send(`/api${path}`, {
    method,
    headers: { "Content-Type": file.type || "application/octet-stream" },
    body: file,
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, errorMessage(data));
  return data as T;
}

function errorMessage(data: unknown): string {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((error: { msg?: string }) => error.msg).join(" ");
  }
  return "Something went wrong. Try again.";
}

/** A message to show the person when an API call fails. */
export function errorText(error: unknown): string {
  return error instanceof ApiError
    ? error.message
    : "Couldn't reach GuildFM. Check you're on the office network.";
}

export type SearchTrack = {
  id: string;
  title: string;
  artists: string;
  album: string;
  duration: number;
  explicit: boolean;
  art_url: string | null;
};

export type SearchArtist = { id: string; name: string; art_url: string | null };

export type SearchAlbum = {
  id: string;
  name: string;
  artists: string;
  art_url: string | null;
  year: string | null;
  kind: "album" | "single" | "compilation";
  /** How many songs Spotify lists on it. */
  tracks: number;
};

/** An album's songs in order, leaving out any that can't play here or aren't allowed. */
export type AlbumDetail = SearchAlbum & { items: SearchTrack[] };

export type FoundTrack = SearchTrack & {
  /** Already in the queue, so it can't be requested again. */
  queued: boolean;
  /** When it last played, if recently. */
  played_at: string | null;
};

export type QueueEntry = {
  id: number;
  state: "waiting" | "next" | "playing";
  track: SearchTrack;
  /** Null for songs from the playlist or station. */
  requested_by: Person | null;
  /** The playlist a song came from, if it did. */
  playlist: string | null;
  /** The station a song came from, if it did. */
  station: string | null;
  requested_at: string;
  up: number;
  down: number;
  score: number;
  my_vote: -1 | 0 | 1;
  mine: boolean;
  /** Placed by a curator, so votes don't move it. */
  pinned: boolean;
  /** When it last played before this request, if recently. */
  played_at: string | null;
  /** The album's name, for a song a curator or admin queued with the rest of its album. */
  album: string | null;
  /** For the kiosk: its own thumbs on the song. */
  kiosk_up: number;
  kiosk_down: number;
  /** For the kiosk: until when it can take its request back. */
  undo_until: string | null;
  /** For the song that's playing: when it joined Best Voted, if it's in it. */
  best_voted_at: string | null;
};

/** Where the kiosk stands: its places, and its break while it's on one. */
export type KioskState = {
  places: number;
  used: number;
  break_until: string | null;
  break_seconds: number;
  /** The most it counts for each way on a song. */
  votes: number;
  undo_seconds: number;
  theme: "dark" | "light";
  /** The server's time, so the screen's countdowns don't rely on its own clock. */
  now: string;
};

/** One of the office's favourites, from Best Voted, for the kiosk to offer. */
export type Favourite = { track: SearchTrack; queued: boolean; playing: boolean };

/** A whole album queued by a curator or admin, and how many of its songs went in. */
export type AlbumQueued = { queue: QueueState; added: number };

/** One of the playlist's or station's upcoming songs. `down` includes the kiosk's thumbs, and
 * `kiosk_down` is how many of them are its own, for the kiosk (0 for everyone else). */
export type Upcoming = { track: SearchTrack; down: number; my_down: boolean; kiosk_down: number };

export type QueueSource = {
  kind: "playlist" | "station";
  id: number;
  name: string;
  upcoming: Upcoming[];
  /** Thumbs down needed to skip one of the upcoming songs. */
  skip_at: number;
};

export type QueueState = {
  playing: QueueEntry | null;
  next: QueueEntry | null;
  waiting: QueueEntry[];
  /** The playlist or station filling the gaps between requests. */
  source: QueueSource | null;
  activity: { text: string; at: string }[];
  mine: number;
  request_cap: number;
  /** Where the kiosk stands, when the viewer is one. */
  kiosk: KioskState | null;
};

export type SearchResult = {
  tracks: FoundTrack[];
  artists: SearchArtist[];
  /** Only when adding to a playlist, on the first page. */
  albums: SearchAlbum[];
  next_offset: number | null;
};

export type SpotifyAccount = {
  connected: boolean;
  display_name: string | null;
  connected_at: string | null;
  reconnect_by: string | null;
  reconnect_soon: boolean;
  playlists: number | null;
  problem: string | null;
};

export type Hours = { on: boolean; start: string; end: string };

/** Whether playback hours are open now, and when that next changes. */
export type PlaybackHours = {
  open: boolean;
  next_change: string | null;
  /** How many hours Play outside the hours plays for. */
  after_hours: number;
  /** Until when it's playing after hours, after Play was pressed. */
  after_hours_until: string | null;
};

export type SettingsValues = {
  allow_explicit: boolean;
  request_cap: number;
  downvote_threshold: number;
  recently_played_hours: number;
  after_hours_play_hours: number;
  best_voted_min_upvotes: number;
  best_voted_size: number;
  queue_runs_out: "restart_playlist" | "default_station" | "ai_pick";
  /** A station id, for queue_runs_out "default_station". */
  default_station: number | null;
  schedule: Record<"mon" | "tue" | "wed" | "thu" | "fri" | "sat" | "sun", Hours>;
  timezone: string;
  weather_location: string;
  /** Where the office is, for people to confirm they're in it. */
  office_location: { latitude: number; longitude: number } | null;
  announcement_voice: string;
  /** What GuildFM is, for the AI writing system idents. */
  about: string;
  /** Requests the kiosk can have in before it takes a break. */
  kiosk_places: number;
  kiosk_break_minutes: number;
  kiosk_theme: "dark" | "light";
  /** Talk to the DJ: whether it's on, and who can chat. */
  chat_on: boolean;
  chat_who: "admins" | "curators" | "everyone";
  /** The DJ takes listener messages to read out on air. */
  chat_listener_messages: boolean;
  chat_steer_people: number;
  /** Mags, the station manager, for admins and curators. */
  mags_on: boolean;
};

export type SettingsState = {
  values: SettingsValues;
  timezones: string[];
  hours: PlaybackHours;
  /** For the default station. AI picks is the fallback anyway, so it isn't listed. */
  stations: { id: number; name: string }[];
};

export type Playlist = {
  id: number;
  name: string;
  kind: "custom" | "imported" | "best_voted";
  shuffle: boolean;
  tracks: number;
  /** Album art from its first few songs. */
  covers: string[];
  made_by: string | null;
  playing: boolean;
};

/** A playlist as a source on the Now Playing screen. */
export type PlaylistTile = {
  id: number;
  name: string;
  kind: Playlist["kind"];
  tracks: number;
  shuffle: boolean;
  /** Album art from its first few songs. */
  covers: string[];
  last_played_at: string | null;
  /** The playlist filling the gaps between requests. */
  filling: boolean;
  /** The current song came from it. */
  on_air: boolean;
  /** The line-up that's on is playing it. */
  in_lineup: boolean;
};

/** A DJ, who can host any number of stations. */
/** What a talk station's other DJs can wind them up about, what they go soft on, and what they
 * keep coming back to. */
export type Hooks = {
  pet_peeves: string;
  soft_spots: string;
  obsession: string;
  /** The AI rewrites one hook at a time, so each lasts about a month. */
  fresh_hooks: boolean;
};

export type HookName = "pet_peeves" | "soft_spots" | "obsession";

/** The hook the AI rewrites next, and the morning it's new by ("2026-12-03"). */
export type NextHook = { hook: HookName; on: string };

export type DJProfile = Hooks & {
  id: number;
  name: string;
  personality: string;
  voice: string;
  stand_in: StandIn;
  /** What they look like, for their avatar. */
  look: string;
  /** Their avatar, once OpenAI has painted one. */
  art_url: string | null;
  /** With fresh hooks on. */
  next_hook: NextHook | null;
  /** The stations they host, by name. */
  stations: { id: number; name: string }[];
};

/** One of a station's DJs, as the editor has them: saving the station saves these to the DJ,
 * or makes a new one when `id` is null. */
export type StationDJ = Hooks & {
  id: number | null;
  name: string;
  personality: string;
  voice: string;
  /** Who covers while ElevenLabs is out of credits, for an ElevenLabs voice. */
  stand_in: StandIn;
  /** What they look like, for their avatar. A new one paints a new avatar when it's saved. */
  look: string;
  /** Their avatar, once OpenAI has painted one; not sent back. */
  art_url?: string | null;
  /** As saved, with fresh hooks on; not sent back. */
  next_hook?: NextHook | null;
};

/** One of a talk show's own recurring features: its name, and how it works. */
export type Feature = { name: string; does: string };

export type SourceKind = "queue" | "library" | "radio" | "lineups";

/** A station as a source on the Now Playing screen. */
export type StationTile = {
  id: number;
  name: string;
  kind: StationKind;
  description: string;
  /** Null without a DJ. */
  dj_name: string | null;
  global_awareness: boolean;
  /** Its cover, once OpenAI has painted one. */
  art_url: string | null;
  last_played_at: string | null;
  /** The station filling the gaps between requests. */
  filling: boolean;
  /** The current song came from it. */
  on_air: boolean;
  /** The line-up that's on is playing it. */
  in_lineup: boolean;
};

/** A stretch of a line-up's day, in minutes after midnight: a show or a playlist. */
export type LineupSlot = {
  start: number;
  end: number;
  kind: "show" | "playlist";
  station_id: number | null;
  playlist_id: number | null;
  name: string;
  /** The station's cover, or the playlist's first album cover. */
  art_url: string | null;
  /** A show's DJ, null without one. */
  dj_name: string | null;
  /** A playlist's own length, in minutes. */
  minutes: number | null;
};

/** The day line-ups plan: the earliest opening and latest closing in the playback hours. */
export type LineupDay = { start: number; end: number };

/** A line-up as a source on the Now Playing screen. */
export type LineupTile = {
  id: number;
  name: string;
  art_url: string | null;
  slots: LineupSlot[];
  last_on_at: string | null;
  /** It's the source now. */
  on: boolean;
};

export type Lineup = LineupTile & { description: string; made_by: string | null };

/** What the line-up editor offers: the day, and the shows and playlists to put on it. */
export type LineupChoices = {
  day: LineupDay;
  shows: { id: number; name: string; art_url: string | null; dj_name: string | null }[];
  playlists: { id: number; name: string; covers: string[]; minutes: number }[];
};

export type NowState = {
  /** Where the current song came from, if GuildFM put it on. */
  on_air: SourceKind | null;
  /** Someone chose to have nothing fill the gaps between requests. */
  requests_only: boolean;
  /** Last played first. */
  playlists: PlaylistTile[];
  /** Last played first. */
  stations: StationTile[];
  /** The one on first, then the most recently on. */
  lineups: LineupTile[];
  day: LineupDay;
  /** The time in the office when this was sent, in minutes after midnight. */
  minute: number;
  /** What fills a gap in a line-up. */
  gap: string;
};

export type Play = {
  id: number;
  track: SearchTrack;
  played_at: string;
  requested_by: Person | null;
  playlist: string | null;
  station: string | null;
  upvotes: number;
  downvotes: number;
};

export type History = {
  /** Newest first. */
  plays: Play[];
  /** Earlier plays today, fetched with ?before=<the last play's id>. */
  more: boolean;
};

export type PlaylistDetail = Playlist & {
  items: (SearchTrack & { position: number; upvotes: number })[];
};

export type Day = keyof SettingsValues["schedule"];

export type RoomRef = { uid: string; name: string };

export type AnnounceMode = "over" | "after";

export type Repeat = "once" | "daily" | "weekdays" | "days" | "hourly";

export type Announcement = {
  id: number;
  text: string;
  /** Null for every room. */
  rooms: RoomRef[] | null;
  mode: AnnounceMode;
  start_date: string;
  /** "13:55", in the office's time zone. */
  at: string;
  repeat: Repeat;
  days: Day[];
  ends_on: string | null;
  active: boolean;
  /** When it next plays (if it's on), or null when it never will. */
  next_at: string | null;
  /** Whether that's inside playback hours. */
  in_hours: boolean;
};

export type AnnouncementLog = {
  id: number;
  text: string;
  /** Room names, or null for every room. */
  rooms: string[] | null;
  played_at: string;
  /** Why it didn't play, if it didn't. */
  problem: string | null;
  /** Who it's down to: the admin who played, scheduled or last changed it, or who asked for it
   * in Talk to the DJ and who approved it. Null for GuildFM's own, and for older ones. */
  played_by: string | null;
};

export type AnnouncementsState = {
  /** Soonest first, then any that are off. */
  scheduled: Announcement[];
  /** Newest first. */
  recent: AnnouncementLog[];
  /** The announcement voice from settings. */
  voice: string;
};

export type StationKind = "custom" | "ai_picks";

/** Who covers for a DJ with an ElevenLabs voice, in an OpenAI voice, while ElevenLabs is out of
 * credits, as in standins.py. */
export const STAND_INS = [
  { id: "male", name: "Clive", hint: "A man's voice: Cedar" },
  { id: "female", name: "Bev", hint: "A woman's voice: Marin" },
] as const;

export type StandIn = (typeof STAND_INS)[number]["id"];

/** OpenAI's voices, as in prefs.py, for while the full list loads. */
export const VOICES = [
  "marin", "cedar", "alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx", "sage",
  "shimmer", "verse",
] as const;

/** OpenAI's voices that sound the most natural, marked as recommended wherever voices are
 * picked. */
export const RECOMMENDED_VOICES: readonly string[] = ["marin", "cedar"];

export type StationFields = {
  name: string;
  description: string;
  global_awareness: boolean;
  dj: boolean;
  /** The DJ the name, personality and voice are for; null for a new one. */
  dj_id: number | null;
  dj_name: string;
  personality: string;
  voice: string;
  talk_every: number;
  talk_unit: "tracks" | "minutes";
  style: "announce" | "commentary";
  announce_requests: boolean;
  /** Plays idents between songs. */
  jingles: boolean;
  /** The speakers fade each song into the next while it's on. */
  crossfade: boolean;
  /** Its DJs in order. The first is also the one the dj_ fields above describe. */
  djs: StationDJ[];
  /** How its DJs get on. */
  dynamic: string;
  /** Mostly its DJs talking, from the script prompt (talk.md). */
  talk_station: boolean;
  /** Percent of a talk station's time that's talk, 20 to 100. */
  talk_ratio: number;
  script_prompt: string;
  /** A talk show's own features, one a link in place of the banter. */
  features: Feature[];
};

export type Station = StationFields & {
  id: number;
  kind: StationKind;
  /** Its cover, once OpenAI has painted one. */
  art_url: string | null;
  made_by: string | null;
  /** The station filling the gaps between requests. */
  playing: boolean;
  last_played_at: string | null;
};

/** A song in a station's previewed hour, with the jingle and what the DJ says before it. */
export type HourSlot = {
  track: SearchTrack;
  /** Why the AI picked it. */
  note: string;
  starts_at: string;
  line: string | null;
  /** Played in the pause before this song. */
  jingle: Jingle | null;
};

export type Hour = { slots: HourSlot[]; minutes: number };

/** A short ident played between songs: GuildFM's own (system), or one station's (station). */
export type Jingle = {
  id: number;
  kind: "system" | "station";
  station_id: number | null;
  name: string;
  seconds: number;
  /** For the browser to play. */
  url: string;
};

/** A jingle description the AI wrote for the jingle generator. */
export type JingleIdea = {
  name: string;
  prompt: string;
  seconds: number;
};

/** A station as its editor has it, saved or not, for the AI writing its station idents. */
export type StationAsEdited = {
  name: string;
  description: string;
  dj_name: string;
  personality: string;
};

export type DraftStatus = "making" | "ready" | "failed" | "kept" | "turned_down";

/** A jingle ElevenLabs is making or has made in the generator, to keep or turn down. */
export type JingleDraft = {
  id: number;
  station_id: number | null;
  name: string;
  prompt: string;
  /** The seconds asked for. */
  length: number;
  instrumental: boolean;
  status: DraftStatus;
  /** How long it plays, once made. */
  seconds: number | null;
  /** For the browser to play, once made. */
  url: string | null;
  /** Why ElevenLabs couldn't make it. */
  problem: string | null;
  /** ElevenLabs' own wording, when it refused the description. */
  suggestion: string | null;
};

/** The generator's round, and how many made before were kept and turned down. */
export type JingleRound = {
  drafts: JingleDraft[];
  kept: number;
  turned_down: number;
};

/** The voices GuildFM can speak in. An ElevenLabs voice's id starts "elevenlabs:". */
export type Voices = {
  openai: string[];
  /** Each with what it sounds like, such as "British, middle aged, male", when ElevenLabs says. */
  elevenlabs: { id: string; name: string; note: string }[];
  /** Whether there's an ElevenLabs key in .env. */
  elevenlabs_ready: boolean;
  /** The ElevenLabs account's credits a month, when it'll say. */
  credits_limit: number | null;
};

/** How an outside service is doing. "off" isn't set up; "unused" hasn't been needed yet. */
export type ServiceState = "ok" | "failing" | "unused" | "off";

export type Service = {
  key: string;
  name: string;
  state: ServiceState;
  /** What it's for, or what's wrong. */
  detail: string;
  ok_at: string | null;
  failed_at: string | null;
};

/** The admins' status page: the speakers, outside services, backups and recent problems. */
export type SystemStatus = {
  version: string;
  started_at: string;
  /** Browsers with GuildFM open. */
  connected: number;
  services: Service[];
  /** ElevenLabs credits this month, when it'll say. */
  credits: { used: number; limit: number; resets_at: string | null } | null;
  backups: { folder: string; count: number; latest_at: string | null };
  /** Bytes free where the data folder is. */
  disk_free: number;
  problems: {
    at: string;
    level: "warning" | "error";
    source: string;
    message: string;
    count: number;
  }[];
};

/** Talk to the DJ: who's on air to chat with. */
export type ChatHost = { id: number; name: string; art_url: string | null };

export type ChatStatus = {
  /** Talk to the DJ is on, and for them. */
  can_chat: boolean;
  on_air: {
    station: string;
    /** A talk station: its hosts take turns, and the person can pick one. */
    talk: boolean;
    hosts: ChatHost[];
    /** The host who'd answer next. */
    answering_id: number;
    /** Covering for the DJ while ElevenLabs is out. */
    stand_in: { name: string; art_url: string; for_name: string } | null;
  } | null;
  /** The DJ takes listener messages to read out. */
  listener_messages: boolean;
};

export type ChatCard = {
  track: SearchTrack;
  state: "open" | "playing" | "next" | "mine" | "queued";
  /** "Playing now", "Up next", "3rd in line", "In the queue", or "". */
  label: string;
};

export type ChatMessage = {
  id: number;
  kind: "me" | "dj" | "note";
  text: string;
  at: string;
  dj_name: string;
  dj_art: string | null;
  cards: ChatCard[];
  /** What came of it. `undo` on a nudge to the music that's still on, which they can put back. */
  chip: { text: string; tone: "accent" | "info" | "warn"; undo: boolean } | null;
  /** An announcement the DJ wrote up, for them to send. */
  announcement: ChatDraft | null;
};

/** Where an announcement asked for in the chat has got to. */
export type AskState = "draft" | "replaced" | "waiting" | "approved" | "read" | "turned_down" | "dropped";

/** An announcement the DJ wrote up in the chat, and what's become of it. */
export type ChatDraft = {
  id: number;
  text: string;
  state: AskState;
  /** Why it was turned down or dropped. */
  why: string;
  /** Who read it out, or "" for the announcement voice. */
  read_by: string;
  read_at: string | null;
};

/** For admins: an announcement someone asked the DJ for, waiting for approval. */
export type WaitingAnnouncement = {
  id: number;
  /** When they sent it. */
  at: string;
  sender: string;
  role: Role;
  /** Who they asked. */
  dj_name: string;
  /** What they typed. */
  asked: string;
  /** The DJ's draft. */
  text: string;
};

/** For admins: an announcement asked for in the chat, once sent, or turned down by the DJ. */
export type AskedAnnouncement = {
  id: number;
  at: string;
  sender: string;
  asked: string;
  text: string;
  state: "waiting" | "approved" | "read" | "turned_down" | "dropped";
  why: string;
  /** The admin who approved it or turned it down. */
  handled_by: string;
  read_by: string;
  read_at: string | null;
};

/** For admins: a listener message sent through Talk to the DJ. */
export type ListenerMessage = {
  id: number;
  at: string;
  sender: string;
  /** Whether the DJ says who it's from. */
  named: boolean;
  /** What they typed. */
  text: string;
  /** What the DJ passes on. */
  gist: string;
  station: string;
  state: "waiting" | "lined_up" | "read" | "dropped" | "turned_down";
  /** Why it was dropped or turned down. */
  why: string;
  dj_name: string;
  read_at: string | null;
};

/** For admins: a message to the DJ that was turned down, from someone turned down five times in a day. */
export type ChatTry = { at: string; sender: string; text: string; why: "moderation" | "off topic" | "reply" };

export type ListenerMessages = { messages: ListenerMessage[]; announcements: AskedAnnouncement[]; tries: ChatTry[] };

/** Mags, the station manager: a change on a card, in GuildFM's words, waiting for an OK. */
export type MagsCardItem = {
  title: string;
  /** What the change does, from the route's own description. */
  about: string;
  /** Deleting one thing, such as an account: Do it is red. */
  danger: boolean;
  /** Something new: what it's given. */
  details: { label: string; value: string }[];
  /** A change: each field before and after. */
  changes: { label: string; before: string; after: string }[];
  /** Once Do it has been pressed. */
  outcome: { ok: boolean; problem: string | null } | null;
};

export type MagsCard = {
  state: "waiting" | "done" | "partly" | "refused" | "cancelled" | "stale";
  items: MagsCardItem[];
};

export type MagsMessage = {
  id: number;
  /** A receipt is a small change made straight away, such as a skip. */
  kind: "me" | "mags" | "receipt" | "card";
  at: string;
  text: string;
  card: MagsCard | null;
};

export type MagsThread = {
  /** Turned on in Settings. Off, Ask Mags isn't shown. */
  on: boolean;
  /** From the first ask, for "Carry on" under the sidebar button. */
  title: string;
  /** What Mags is doing while it answers, such as "Looking at the queue". */
  working: string | null;
  messages: MagsMessage[];
};

/** After Do it: for each change on the card, what's shown this once and never kept, such as a
 * new account's temporary password. */
export type MagsDone = { thread: MagsThread; once: Record<string, string>[] };

/** For admins on the Status page: a change Mags made, or tried to, in the last 30 days. */
export type MagsChangeRecord = {
  at: string;
  /** Who asked, by their name at the time. */
  who: string;
  /** The message it came from. */
  asked: string;
  /** Straight away, or OK'd on a card. */
  kind: "small" | "big";
  title: string;
  /** Such as "DELETE /api/users/14". */
  call: string;
  ok: boolean;
  problem: string | null;
};
