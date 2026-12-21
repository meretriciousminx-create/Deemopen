# Compact — `OOC: compact`

Run this between sessions, every five sessions or so, or whenever cards feel stale or the boot card gets long. Goal: cards stay short and true, and the boot stays small.

1. **Dormancy.**
   - `./gm list npc --status active`. Anyone not seen for five or more sessions (check `last_seen`) becomes dormant: `./gm set <id> status=dormant`.
   - Threads nobody is pulling on become dormant. Finished threads become resolved.
2. **Principal and recurring cards.** Re-read each against the last few session chronicles.
   - Tighten Now, Wants and Toward the PC to current truth, a few sentences each.
   - Remove Open loops that closed, and note each closing in History.
   - Keep the six to eight Voice lines that best capture them, with range across their history: not just their latest register. The rest stay findable in the transcripts; note "compact: voice trimmed" in History.
3. **Factions.** Refresh Current move and Next move, and advance any clocks the time since has earned.
4. **Behind the screen.** Rewrite `game/gm/arc.md` to current truth: what's really going on, the fronts, where this could go.
5. **This game's rules.** Read `game/campaign.md`'s Rulings and Vetoes.
   - Merge duplicates.
   - Ask the player before dropping anything.
   - Anything marked "(all games)" belongs in Deembase's `engine/player.md`: tell her.
6. **Names.** Make sure `game/canon/names.md` has every name used in passing.
7. **Check and save.** Run `./gm audit`. Voice-trim warnings are expected; errors aren't. Then `./gm save "Compact after S<n>" --edit --trailer "<line>"`.
