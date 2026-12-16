# Improvements

# Bugs

# Stretch goals

# Possibly

- **Tell admins when the speakers keep dropping songs.** Stage 32's "Notice it", moved here on 2026-12-16: two dropped songs within an hour show admins a notice on Now Playing naming the room that leads the group and suggesting restarting it, gone after an hour without one. It needs GuildFM to spot a dropped song again (built in 0.4.3, taken out in 0.4.5: the speakers stop with status OK and no error), and the hold-back in 0.4.6 has stopped the drops it was for. It wouldn't catch blips like 2026-12-14's either, where Pod played on and the rooms lost its audio.
- **Hand the group to another room when the leader misbehaves.** Sonos's `DelegateGroupCoordinationTo` (AVTransport) moves the group's leadership, queue included, to another speaker without restarting anything, so the new leader starts fresh. Restarting Pod on 2026-12-08 didn't stop the dropped songs (see Stage 32), so this may not either. Untried on the office speakers: try it once by hand, ideally after hours, before GuildFM does it by itself, say after a second dropped song within an hour.
- **Restart a speaker from GuildFM.** Sonos has no supported way. Older firmware had a hidden restart page on port 1400; unknown whether S2 (98.1) still has one, and finding out means restarting a speaker, so only with Keith's say-so.
