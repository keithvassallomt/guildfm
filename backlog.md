# Improvements

# Bugs

# Stretch goals

# Possibly

- **Hand the group to another room when the leader misbehaves.** Sonos's `DelegateGroupCoordinationTo` (AVTransport) moves the group's leadership, queue included, to another speaker without restarting anything, so the new leader starts fresh. Restarting Pod on 2026-12-08 didn't stop the dropped songs (see Stage 32), so this may not either. Untried on the office speakers: try it once by hand, ideally after hours, before GuildFM does it by itself, say after a second dropped song within an hour.
- **Restart a speaker from GuildFM.** Sonos has no supported way. Older firmware had a hidden restart page on port 1400; unknown whether S2 (98.1) still has one, and finding out means restarting a speaker, so only with Keith's say-so.
