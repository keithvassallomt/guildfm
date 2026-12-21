# Changelog

All notable changes to GuildFM are recorded here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and GuildFM
uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.5.1] - 2026-12-21

### Fixed

- Searching lasts the whole day on busy days. GuildFM searched whenever typing paused for
  300 ms, which on a phone is about the gap between two letters, so most searches were for
  half-typed words, and on 21 December they used up the searches Spotify allows in a day by
  half past four. Search now waits for 600 ms without typing, and 800 ms on the kiosk.

## [0.5.0] - 2026-12-17

### Added

- Mags, the station manager: curators and admins can ask Mags, in their own words, to do
  anything they could do in GuildFM themselves, such as "make me a station for Friday
  afternoons", "change Office Day so it ends at six" or "delete Sam's account". **Ask Mags**
  is at the bottom of the sidebar, or press **Ctrl K** (**⌘ K** on a Mac) on any page; on
  phones, tap Mags' face at the top of the page. Small changes, such as a request or a skip,
  happen straight away. Big ones wait on a card that says exactly what would change, until
  you press **Do it**. Mags can only do what your own account can, and the chat stays until
  you start a new one. Off to start with: an admin turns it on in **Settings**, under
  **Mags**.
- The **Status** page lists every change Mags made in the last 30 days: who asked, what for,
  and how it went.
- Missed the "What's new" note? On a computer, click the version number at the bottom of the
  sidebar to see this version's note again. It's only a link when this version came with a
  note.

### Fixed

- When the browser won't play a voice preview, such as **Hear** on a DJ or **Preview** on an
  announcement, it now says "Couldn't play that here." instead of "Couldn't reach GuildFM.
  Check you're on the office network.", which sent people looking for a network problem
  that wasn't there. Pressing **Stop** just as one starts no longer shows an error either.
- **Listen** on a jingle in **Preview an hour** says "Couldn't play that here." when the
  browser won't play it, rather than going back to **Listen** as if nothing had happened.

## [0.4.11] - 2026-12-17

### Fixed

- Voices added to the ElevenLabs account from its Voice Library now show up when choosing
  a DJ's or an announcement's voice, alongside the ones made in the account.

## [0.4.10] - 2026-12-17

### Fixed

- Searching no longer stops until the next morning after someone looks through an artist's
  songs. **Show more** loaded the next ten songs by itself for as long as it stayed on screen,
  and an artist's songs, which often come one or two to a page, could fetch dozens of pages in
  a minute, using up the searches Spotify allows GuildFM in a day. Now it loads more only as
  you scroll, and stops after a page with nothing new. Tapping **Show more** always works.
- Each morning starts afresh, rather than carrying on from the evening before. Opening time
  picked up where closing time paused, so the office heard the end of the last song and then
  the DJ's line written for it, such as "nearly six... dance your way out" at 08:00. Now the
  evening's leftovers go, and the day opens with one of GuildFM's own jingles and the DJ's
  welcome, made a few minutes before opening time so they're ready on the hour, then the first
  song. A request still waiting plays first; one that closing time cut off doesn't play again.

### Changed

- The search starts once three letters are typed. For a shorter name, such as U2, press Enter.
- A search is remembered for a day rather than ten minutes, so searching for the same thing
  again, or going back through its pages, doesn't ask Spotify again.
- When Spotify pauses searching, the journal says why, and how many calls GuildFM had made
  since the 24 hours Spotify counts began.

## [0.4.9] - 2026-12-16

### Changed

- Someone with **Announce my requests** turned off is now anonymous in the queue too: their
  requests say Anonymous, with no photo, in the queue, on Now Playing, in **Played today** and in
  the queue's activity. Admins still see who, as "Priya (Anonymous)", and so do they, beside
  their own requests. Asked in Talk to the DJ, the DJ tells an admin who it was, and that they
  asked anonymously.
- A stand-in DJ gives a different excuse for the usual DJ every time, rather than the same one
  all month, and has eight more to choose from.

## [0.4.8] - 2026-12-14

### Changed

- OpenAI's voices, which read out the stand-ins' lines and anything else set to an OpenAI voice,
  now come from gpt-audio-1.5, as OpenAI shuts down its text to speech models on 6 January
  2027. They may sound a little different. A line the voice doesn't read out as written is
  turned down with an error rather than played.
- The jingle generator listens for the words in a jingle with gpt-transcribe, as
  gpt-4o-transcribe shuts down on 26 February 2027.
- Marin and Cedar, the OpenAI voices that sound the most natural, are marked as recommended
  when choosing a DJ's voice and the announcement voice.

## [0.4.7] - 2026-12-10

### Added

- **Recently played** on the Announcements page says who each announcement is down to: the
  admin who played it, or who scheduled or last changed it. For one asked for in Talk to the
  DJ, it says who asked and which admin approved it.

### Changed

- The DJ always says who a listener message is from. **Announce my requests** now covers only
  song requests. When someone asks for their message to go out without their name, the DJ
  tells them it can't and waits for them to agree before sending it.

## [0.4.6] - 2026-12-08

### Fixed

- Songs after the DJ, a jingle or an announcement are no longer cut off about 45 seconds in.
  Since 8 December the office speakers have been cutting off a song that waited in their queue
  behind a break of about 25 seconds or more, every time. GuildFM now gives the speakers the
  song only in the last ten seconds of the break, and it follows straight on as before.

## [0.4.5] - 2026-12-08

### Removed

- GuildFM no longer tries to put a song the speakers cut off back on where it stopped (added in
  0.4.3). The speakers refuse to play it again partway through, with the same Spotify error that
  cut it off, so all it did was hold up the next song for a moment.

## [0.4.4] - 2026-12-08

### Fixed

- GuildFM no longer misreads the speakers at the very moment they stop. A reading could catch
  them half-way through the change, with the play state from before it and the track from after,
  which looked like an earlier song failing to start, so GuildFM cleared the speakers' queue and
  went on to the next song.

## [0.4.3] - 2026-12-08

### Fixed

- A song the speakers stop by themselves partway through goes back on where it stopped, instead
  of GuildFM going on to the next song. If the same song is cut off again, GuildFM goes on. Each
  one is in the journal, with how far in it was and the room leading the group.

## [0.4.2] - 2026-12-08

### Fixed

- Songs that stopped about 40 seconds in, or started again from the top, after a jingle and
  the DJ: since 8 December the office speakers have done that to the song after two clips in
  a row, though never after one. A jingle and the DJ's line before the same song now go to the
  speakers joined into one clip. Now Playing shows the DJ for the whole of it, jingle included.

## [0.4.1] - 2026-12-07

### Added

- Kiosk: until two rows of covers fill the wall, the rest of the last row has an open slot
  that says "Your song here" (tap it to add a song) and a "Just played" list of the last three
  songs, with the next songs' covers drifting up faintly behind.
- Kiosk: while the DJ talks, the record shows the DJ's face instead of GuildFM's logo (a talk
  show's two hosts share it), as Now Playing does.

### Fixed

- Kiosk: the cover on the record sits whole and centred on the label, instead of
  oversized and off to one side, wobbling round the spindle as it turns.

## [0.4.0] - 2026-12-07

### Added

- Talk to the DJ: while a station with a DJ is on, a button with the DJ's face opens a chat with
  them, a sheet on phones and a panel on the right on computers. The DJ answers in character:
  ask for a song and it goes straight in, or pick from cards when there's more than one it could
  be; ask what's playing, what's next, what played earlier or who asked for it; or take your own
  request back. The DJ can only do what you could with a tap, so the request limit and the rest
  still apply. It sticks to GuildFM, politely turning down anything else, such as writing or
  code. On a talk station, tap a host to talk to them instead. Chats clear every night.
- Listener messages: ask the DJ in the chat to say happy birthday, good luck or good morning, and
  they pass it on in their own words in their next link, with your name unless you'd rather not
  be named (or have turned off being named). On a talk station the hosts read it out and react to
  it. The chat tells you when it's coming up, who read it out and when, or why it didn't go out.
  One waiting at a time and three a day each; one still waiting after an hour is dropped.
- Announcements from the chat: ask the DJ to tell everyone at the Guild something, such as cake
  in the kitchen, and the DJ writes it up for you to send for approval, or change. Once an admin
  approves it, the DJ on air reads it out after the current song, in their own voice, with a line
  before and after. An admin's own goes straight out. The chat tells you when it's approved, read
  out or turned down.
- The Announcements page has three tabs: Scheduled; Waiting for approval, where admins approve,
  edit or turn down the announcements people asked for, with a count that also shows in the menu;
  and Listener messages, the last 30 days of listener messages and announcements asked for, with
  what the DJ turned down from anyone who kept trying.
- On Now Playing, the DJ's face shows while they read out an announcement.
- Steer the music from the chat: ask the DJ to liven it up, calm it down, or go older or newer.
  From a curator or admin it takes effect straight away, in their own words, such as "more 80s";
  from anyone else, once three people ask for the same within 15 minutes. The station picks its
  next songs that way, always within its own style, for an hour or until the show ends, and the
  DJ owns up to it on air. Curators and admins can put it back to normal.
- Settings has "People it takes to steer", 3 to start with.
- Settings has a Talk to the DJ section: it's off until an admin turns it on, and then for admins
  only, curators and admins, or everyone. Listener messages on air can be turned off on their own.
  Never on the kiosk.
- Help: a new Talking to the DJ topic, with screenshots, and help on approving announcements from
  the chat, the Listener messages tab and the Talk to the DJ settings.

## [0.3.6] - 2026-12-04

### Added

- Every DJ has a face: an avatar painted by the AI, all in the same style so they look like a
  set, from their personality and a new, optional Look in their details. It shows on their card,
  on the station's page, and on Now Playing while they talk, with a talk show's hosts side by
  side. Paint another in a DJ's details paints a new one from the look there. Clive and Bev, the
  stand-ins, have faces of their own.

### Changed

- While the DJ talks, Now Playing says who's talking, such as "Guildbert is talking", instead of
  "The DJ is talking".

## [0.3.5] - 2026-12-04

### Added

- The kiosk shows what comes after the requests: the next songs from the playlist or station
  that's on, a little dimmer, with an orange bracket around the first so it's clear where the
  requests end. With no requests, the whole wall is what's coming up.
- The kiosk can give those songs a thumbs down, up to two each like everywhere else, counted
  with everyone's. On its own it can't skip one.

### Changed

- The kiosk's record is a little smaller, so two whole rows of covers fit on the wall below it.
- Add a song on the kiosk opens with the keyboard already up, so people can start typing
  straight away instead of tapping the search box first.

### Fixed

- While the DJ talks, the kiosk shows the DJ's name (or a talk show's hosts) and the station,
  instead of "Nothing on just now".
- When a new song comes on, the kiosk no longer shows its cover on the record for a moment
  before it lifts off the wall onto it.

## [0.3.4] - 2026-12-03

### Changed

- The DJ no longer remarks on how many songs someone has requested every time one of their
  requests comes up. It only hears the count on their 10th, 20th, 30th request of the week and
  so on, and otherwise talks about the song. It still knows when someone keeps asking for the
  same artist.
- The DJs know GuildFM plays at the Guild, a co-working space where people work for lots of
  different companies, so they no longer talk as if everyone works for one company, with its
  teams, bosses and company news. The same goes for talk shows, their hosts' hooks and the news
  the DJs are given.

## [0.3.3] - 2026-12-03

### Added

- A page left open picks up a new version of GuildFM by itself: straight away in a tab that's
  out of sight, otherwise the next time someone goes to another page, with a bar offering
  Reload until then. It waits while there are unsaved changes, monitor audio is playing or a
  change is on its way. The kiosk picks it up once nobody has touched it for a minute.

### Changed

- Browsers keep GuildFM's scripts and styles for good, since every version has its own, and
  check the page, the icons and the help's pictures with GuildFM every time, instead of keeping
  some of them for up to four hours.

## [0.3.2] - 2026-12-01

### Added

- At Christmas, a Christmas tree with twinkling lights stands in the snow at the bottom right, on
  a computer, and the line-up's day on Now Playing gets snow too.

### Changed

- The snow on the panels builds up over five minutes instead of one.

### Fixed

- The snow on the panels lies on them from the start and gets deeper, instead of growing in
  mid-air and only reaching their corners at the end.

## [0.3.1] - 2026-12-01

### Added

- Every December GuildFM dresses up for Christmas, by itself, until 1 January: red and green,
  snow falling behind the panels and slowly settling on them, fairy lights across the top, a
  candy-cane progress bar and a Santa hat on the logo. The kiosk stays as it is.

## [0.3.0] - 2026-12-01

### Added

- When ElevenLabs runs out of credits, or fails, a stand-in covers for a DJ with an ElevenLabs
  voice: Clive or Bev, in an OpenAI voice, who says they're filling in and why the usual DJ is
  away. A DJ's details say which of them stands in.

### Changed

- The kiosk shows GuildFM's logo and "Loading…", upright, from power on until GuildFM opens,
  instead of Raspberry Pi's splash and rainbow square on its side.

## [0.2.2] - 2026-11-29

### Added

- Installing GuildFM from Chrome, on Android or a computer, shows a bigger dialog with
  screenshots of it.

## [0.2.1] - 2026-11-29

### Added

- The kiosk's screen switches off outside the playback hours, unless Play has GuildFM playing
  after them. A tap wakes it for 5 minutes after the last touch, without pressing anything.
- `/api/hours` says whether GuildFM is in its playback hours, without signing in, like
  `/api/health`. The kiosk's Raspberry Pi asks it.

## [0.2.0] - 2026-11-29

### Added

- The kiosk: a screen for a touchscreen in the office, where anyone walking past can see
  what's playing, vote and add songs with a tap. The song that's playing spins on a record, the
  queue is a wall of album covers, and one big button adds a song, from the office favourites
  (Best Voted) or a search typed on the kiosk's own keyboard. A QR code takes people to
  guildfm.com to request with their own name. It counts as one person when requests take turns,
  has 8 places and then a 3-minute break, can take a song back for 10 seconds after adding it,
  and counts as at most two votes each way on a song.
- A Kiosk role for the account the kiosk signs in with, given on the Users page.
- Kiosk settings: its places, the break once they're all taken, and its look (dark or light).

### Changed

- Requests take turns on equal votes: everyone's first request plays before anyone's second.
  An album a curator queues counts as one turn.

### Fixed

- Deleting the newest account and then making another could sign the deleted person's browser
  in as the new account, since the new one was given the same number. New accounts can no longer
  be reached with an old account's sign-in, and a browser holding one is told to forget it.

## [0.1.17] - 2026-11-27

### Changed

- The DJ now announces requests from people who turned off Announce my requests too, saying
  it's a request without saying who asked.

## [0.1.16] - 2026-11-26

### Fixed

- A room taken out of the group in the Sonos app stays out. GuildFM used to put it back within
  about 10 seconds, so the Downstairs Arc kept coming back from the TV to GuildFM. It now puts
  rooms back only when the whole group has come apart, as Sonos sometimes does by itself.

## [0.1.15] - 2026-11-25

### Added

- Other ways in for people in the office whose address GuildFM can't see, such as iPhones with
  iCloud Private Relay. The "Connect to TJardinePrivate" page now offers **Confirm my
  location**, which lets them in within 150 m of the office. In Safari on an iPhone, iPad or
  Mac, it also shows how to let GuildFM see the address (Show IP Address), with a picture.
  Either way, that browser gets in until midnight.
- Office location, a new setting: admins set it with **Use where I am now** while in the
  office. Until it's set, nobody gets in by location.

## [0.1.14] - 2026-11-25

### Added

- A "Request a song" button on Now Playing (top right on a desktop, under the song on a
  phone) opens the same search as the Queue page, so you can request without leaving the page. When nobody has requested
  anything, the Queue band and tab offer it too.

## [0.1.13] - 2026-11-25

### Changed

- The "Connect to TJardinePrivate" page tells iPhone users already on the Wi-Fi to turn off
  Limit IP Address Tracking for it. iCloud Private Relay hides their address, so GuildFM
  couldn't tell they were in the office.

## [0.1.12] - 2026-11-23

### Added

- Talk shows can bring in odd facts and funny true stories from this day in past years, with
  the new "Odd facts and history" chip (`[oddities]`), for when the news runs dry.
- Talk shows can have features of their own, such as Real or Fake? or Joke of the Day: one comes
  round each time the DJs talk, in place of the usual banter, with other DJs still dropping in
  now and then. A show with features has no arguments or pranks. Start from GuildFM's ideas or
  write your own, on the show's settings.
- "New hooks every month" on a talk show DJ: overnight, the AI rewrites one of their hooks at a
  time, blank ones first, so each lasts about a month and never comes back. On to start with;
  the switch says which is next and when.

### Changed

- A talk show's odd news now goes back a week instead of a day or two, up to ten stories, newest
  first, so the DJs have more to talk about.
- A talk show remembers every story, fact and joke it told for a week, not just what its last
  three shows were about, so nothing is told twice in that time.

## [0.1.11] - 2026-11-20

### Added

- Making a station is now a few plain steps, starting with what kind of station it is: Just
  music, Music with a DJ, or a Talk show. The type decides the steps after it, so a music
  station never sees DJ settings and a talk show asks for its hosts and the show. Next says
  what's missing, a review lists every choice with Change, and once it's made it can be put on,
  given its own jingles, or left for later. On a wide screen, a card beside the steps fills in
  as you go.
- Each station has its own page, with a card for each part: its type, name and music, DJ or
  hosts, how the DJ talks or the show, and the extras. Change opens just that part and saves it
  on its own. A new type walks through what it needs: turning a station with a DJ into a talk
  show asks for its hosts, then the show. Its cover, its own jingles and Delete are there too.
- DJs are picked from cards that say who they are and which stations they host, with Hear for a
  line in their voice. New DJs are made in place, and a talk show offers only ElevenLabs voices.
- "Suggest one" has the AI write how a talk show's hosts get on, from their personalities and
  hooks.
- A talk show's slider shows an hour as blocks of talk and music, and "Bring in" chips add the
  day's news, weather, football and more to what the show's about, or take them out.
- ElevenLabs voices say what they sound like, such as "British, middle aged, male", when
  ElevenLabs has that.

### Changed

- The station editor is gone: New station opens the steps, and a station's card on Radio opens
  its page. A DJ's pet peeves, soft spots and running obsession are only asked for on talk
  shows, which are the only stations that use them.
- New stations know what's going on (the time, the weather and music news) unless that's
  turned off.

### Fixed

- A display name with a description added, such as "Gary from Nottingham", is now turned down
  every time, however it's capitalised or spelt, with a message saying to leave the description
  out. Before, the check was close to a coin toss for names like these, so trying again or
  changing the capitals got them through. Real names that look a little like that, such as
  "Jan van der Berg" or "Gary Nottingham", and nicknames such as "Big Mike", are still fine.

## [0.1.10] - 2026-11-20

### Changed

- Each show on a talk station gets one or two of each DJ's hooks (pet peeves, soft spots and
  running obsession), different from the ones they had last show. Before, every hook came up in
  every show, so the same few stories came round each day.
- A talk station remembers what its last few shows talked about, and doesn't plan those topics
  again.
- A talk station's script prompt is now a guide rather than a checklist. The DJs keep to its
  spirit but can stray from it for variety, so a show won't always use everything in it.

### Fixed

- After a restart, a talk show planned straight away had no news or football, because what
  GuildFM had found that day was only kept in memory. It's now kept on disk too.
- Putting a station on could leave a gap of about 20 seconds while it picked its first songs.
  If what was playing ended or was skipped in that time, the speakers stopped and Play said
  there was nothing to play. A station now opens straight away with a song it has played
  before, and its new picks follow. A station that has never played anything still waits for
  its picks.
- On a talk station at 40% or 45% talk, the talk before each song was one segment of up to three
  minutes. It took about 80 seconds to write and voice, so it was often ready only after its
  song had started, and was dropped unheard but still paid for. Talk now comes in segments of
  two minutes at most, so the first is ready in time and the rest are made while it plays. A
  show's plan is sized to match, so it neither runs out early nor ends before its running bits
  pay off.
- A talk station's editing pass wasn't told the day or time, so it could guess wrong and change
  a line that had them right. On The Squawk Box's first morning it decided a Friday was a
  Thursday. It's now told, as the writer is.

## [0.1.9] - 2026-11-19

### Changed

- While GuildFM has the speakers, a room that drops out of the group and sits there silent goes
  back in within about 10 seconds. Rooms on the TV or playing something else are left alone. To
  keep a room quiet, turn its volume down rather than taking it out of the group.

### Fixed

- When Sonos split the speakers into separate rooms, GuildFM could take it for someone using the
  Sonos app, say the speakers were overridden and stop until a curator pressed Play. It now
  stays with the rooms playing its queue.

## [0.1.8] - 2026-11-17

### Added

- Talk stations: a station with two or more DJs, each with an ElevenLabs voice, can be mostly
  talk. The DJs chat, bicker and banter, cut each other off and talk over each other, and keep
  running bits going through the show, such as a bet or a score, set up early and paid off
  later. When the station asks for them, they use the day's real odd news, weather, football and
  celebrity birthdays. In the station editor, turn on Mostly talk, set how much of it is talk
  (20% to 100%, with about what an hour costs in ElevenLabs credits), and write a script prompt
  saying what the show is about. The talk stops for each song: the DJs wrap up before it and
  pick up again after it. Requests still play, and a curator can skip a stretch of talk.
- A station can have several DJs, up to six, each on a card that opens and closes. Say how they
  get on, and press Hear them together for half a minute of them talking, played on your device.
- DJ hooks: pet peeves, soft spots and a running obsession, which give the DJs on a talk station
  something to bring out in each other.
- A Talk stations help topic, and the DJs topic covers several DJs and their hooks.
- Skip music when ready, in the monitor mode bar. Each song starts near its end and stops as
  soon as the DJ's next words are ready, so trying out a DJ isn't minutes of beeps.

### Changed

- Station and line-up covers are no longer all an office with a radio in it. OpenAI paints
  each one from its name and its music instead: a play on the name, the mood, or the look of
  the music's era. Press Paint another in a station's editor for a new one.

## [0.1.7] - 2026-11-17

### Added

- When the speakers won't start any songs and GuildFM starts waiting for them, it says so over
  every room, in the announcement voice, sounding a little embarrassed: "Oops, it seems I'm
  having trouble playing songs right now..." It says it at most once an hour, and it shows in the
  announcements log.

### Fixed

- When the speakers stop every song a few seconds in, as they do when they can't get songs from
  Spotify, GuildFM no longer races through the queue. A song that stops like that gets one more
  try and doesn't count as played. After three different songs in a row, GuildFM holds on to
  the same song and tries it every 30 seconds until the speakers play it, and the badge says
  **Won't start**, with a note on Now Playing and the Queue. On 2026-11-17 it went through 29
  songs in five minutes this way, which looked like non-stop skipping.
- GuildFM checks the speakers' own queue before taking songs off it. When its copy had songs
  the speakers had lost, it asked them to remove those again and again, about 50 times near the
  end of every song, and logged that it had taken them off when it hadn't. It could also have
  taken the wrong song off.

## [0.1.6] - 2026-11-16

### Fixed

- Search keeps its Artists and Albums when more songs load. They used to vanish as soon as the
  next 10 songs loaded, which happens straight away when the first 10 fit on the screen.
- Picking an artist in search shows far more of their songs. Spotify only gives 5 songs when
  asked for an artist's, so GuildFM also searches for the artist's name and keeps the songs
  that are theirs.

## [0.1.5] - 2026-11-15

### Added

- An After-hours play setting, under Playback hours: 4 hours to start with. Pressing Play
  outside the playback hours plays for that long, then GuildFM stops again by itself. Settings
  says until when it's playing after hours.

### Changed

- Stations repeat themselves far less. A station doesn't pick a song that's been heard in the
  office in the past week, and the AI is shown that week's songs so it can pick around them. If
  too many of its picks have been heard anyway, it's asked once more before the station falls
  back on songs from before.
- When a station plays songs from before, it starts with the ones not heard for longest,
  instead of the ones it picked most recently. After its own songs and Best Voted, it falls
  back on anything else heard in the office, so a new station doesn't go quiet while the AI
  can't pick.

### Fixed

- Paused music stays paused when the speakers restart, as they sometimes do overnight. GuildFM
  used to take the speakers coming back stopped for its queue running out, and start the next
  song in an empty office.
- Another version of a song that just played, such as a remaster or the single, no longer gets
  past a station. Every version of a song counts as the same song.

## [0.1.4] - 2026-11-12

### Added

- guildfm.com is served through a Cloudflare Tunnel from the office machine, so Android phones
  no longer need Chrome's Local network permission to open it. Visitors who arrive through Cloudflare from
  anywhere but the office's own public address see "Connect to TJardinePrivate" instead of
  GuildFM. The office's address is looked up by the office machine itself, so it can change.
- Admins can rename people on Admin, Users: their display name, the username they sign in
  with, or both. They stay signed in, and sign in with the new username from then on.

### Changed

- Search shows 10 songs at a time, and the next 10 load by themselves when you scroll down to
  them, so GuildFM asks Spotify for less.
- The same search within 10 minutes is answered from memory, and the DJ looks its picks up in
  songs GuildFM has found before, asking Spotify only for new ones.

### Fixed

- When Spotify says GuildFM has asked too much, GuildFM now waits as long as Spotify asks
  before asking again. It used to keep asking, which can make Spotify's wait longer: one in
  November lasted 18 hours. Meanwhile stations play songs from before, without asking the AI
  for picks, and search says when it will work again, such as "Spotify has paused searching
  until 08:47 tomorrow". The journal notes how many calls GuildFM made in the minute before.

## [0.1.3] - 2026-11-06

### Added

- A preview for links to GuildFM in chats: the logo above a radio dial, "The office jukebox"
  and what GuildFM does. Chats that build previews on the sender's phone or computer, such as
  iMessage and WhatsApp, show it for links sent from the office. Slack and Teams build them on
  their own servers, which can't reach GuildFM. `make preview-card` draws the picture again.
- Thumbs up and down for the song that's playing, on Now Playing and at the top of the Queue,
  whether it was a request or came from a playlist or a station. No number of thumbs down stops
  it, but its votes count as they do in the queue: they're kept with it in Played today, and
  enough thumbs up put it in Best Voted. A request's votes from the queue carry on.
- The DJ knows how the office voted, and brings it up now and then: the votes so far on the song
  that just played, the votes on a request coming up, thumbs down on a station's song that
  weren't enough to skip it, and how the song coming up did the last time it played. It only
  knows the numbers, never who voted.
- "What's new in GuildFM": after an update that has something to tell, everyone sees a short
  note about it once, the next time they open GuildFM or come back to it, without signing in
  again. Not every version has one. New accounts don't get the notes from before they joined.

### Changed

- Played today shows the score of songs from a playlist or a station too, not only requests.
- "Made it into Best Voted" in the activity only appears when a song first gets in, not each time
  a song already there plays again.

### Fixed

- After the office machine restarted on 5 November, GuildFM couldn't reach Spotify, OpenAI,
  ElevenLabs or the weather, so searching for songs failed and the DJ and stations' AI went
  quiet. `deploy/setup-https.sh` wrote the machine's nameservers where the old network client
  wiped them as it shut down. It now writes them where they're kept.

## [0.1.2] - 2026-10-30

### Added

- GuildFM at `https://guildfm.com` in the office, with a Let's Encrypt certificate that Caddy
  gets and renews through Route 53. The name points at the office machine's private address, so
  it only works inside the office. `deploy/setup-https.sh` sets it up, and the README says how
  it fits together.
- `PUBLIC_URL` in `.env`: browsers that open a page over plain HTTP by name, such as
  `http://guildfm.local`, are sent there. The speakers, the API and Spotify's sign-in carry on
  as they are.

### Changed

- Long song titles in search results and album track lists wrap onto a second line instead of
  being cut short. A title longer than two lines still ends with "…", so rows stay tidy.

## [0.1.1] - 2026-10-30

### Added

- Names are checked when people pick them, at sign-up and when they change their display name
  on Profile. OpenAI turns down rude names, and display names that aren't plausibly what
  someone is called, such as "bungalistic". A username only has to be clean, since it's for
  signing in. If OpenAI can't be reached within 10 seconds, the name goes through.
- The version GuildFM is running: at the foot of the sidebar on desktop, and first on the
  Admin page.
- This changelog.
- The journal now records when the speakers stop, pause or start again, with where the
  speakers and GuildFM each are in the queue, so a silence can be pieced together afterwards.

### Fixed

- The music stayed off until someone pressed Play when the speakers turned down GuildFM's
  second try at a song that hadn't started. GuildFM now skips that song straight away and
  carries on with the next one.
- GuildFM's second try at a song asked for the wrong place in the speakers' queue when its
  own copy of that queue had drifted from theirs. It now reads the speakers' queue first,
  goes by that, and notes in the journal what had drifted.
- The playback buttons on Now Playing and in the quick controls could stay greyed out for good
  if a command never got an answer. They now give up after 20 seconds and say to check what's
  playing before trying again.
- The song list in "Request a song" scrolled sideways on phones when a title was long. Long
  titles are cut short again.
- Requesters' photos and initials sat below their names on Now Playing. They're now centred
  on the text.

## [0.1.0] - 2026-10-27

The first version, installed on the office machine.
