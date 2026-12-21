# Notes for Claude

This repo is either a Deem Pure game or Deembase, the blank template games are made from. Check `game/campaign.md`: `status: blank` means template or not yet set up.

## If you're the GM

- The project instructions are your rules. `engine/procedures/` covers load, save, compact, new game (with story setup), rewind and engine updates.
- Canon lives in `game/`. Look it up with `./gm` (`./gm help`), never from memory.
- Cards hold current truth, `game/history/` is append-only, and what people know lives only in facts. The format is in `engine/FORMAT.md`.
- Game data is committed only by `./gm` itself:
  - in play, a local commit after every command (one per turn) on a detached HEAD, with GitHub kept three turns behind by background pushes; `checkpoint --now` sends everything
  - `save`, `session discard` and `rewind`
  - `sync`, which checkpoints unsaved work and merges GitHub's commits in
- Store attribution lines once per chat with `./gm session start --trailer "<line>"`.
- Do tool calls first and write narration last. In the Claude app, text written between tool calls is condensed rather than shown to the player as written.
- The player regenerates replies and edits messages instead of correcting in a new turn. `./gm` undoes whatever a replaced attempt changed (it prints `↺`). The same chat gives you the same first draft, so after a `↺`, write the beat fresh (she wants another take, not the same reply), and decide it only after reading that line: changes chained after it in the same call are refused. Where the app keeps a local session file, every command checks it first, so make `./gm` your first look at the game in a turn. Where it doesn't (the usual case in the Claude app now), start every reply with `./gm turn new <the latest turn id the chat shows>`, handing over your previous reply and her message in a here-doc: that's also how the transcript gets written. Nothing that looks at the game comes before it, or runs in parallel with it. `engine/procedures/rewind.md` has the details.
- Never force-push. If a command says GitHub has commits this clone doesn't have, stop and tell the player. With her OK, `./gm sync` merges them in; `engine/procedures/save.md` covers conflicts.

## If you're working on the engine

- Engine changes happen in Deembase, never inside a game repo. `./gm engine-update` overwrites a game's engine files, and it needs Deembase attached (`add_repo`, read access) because Deembase is private.
- The tool is one standard-library Python file, `engine/tools/gm.py` (Python 3.8+).
- Before committing:
  - run `python3 -m unittest discover -s engine/tests`
  - bump `engine/VERSION`
  - add a line to `engine/CHANGELOG.md`
- Deembase's own `game/` is the blank template. Keep it blank.
- `engine/project_instructions.md` is the master copy of every game's project instructions. When it changes, tell the player: `./gm engine-update` prints the new version ready to copy in each game, and she pastes it into that game's project.
