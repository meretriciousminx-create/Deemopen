# Load — `OOC: load`

Goal: a fresh chat that knows exactly where the story stands, in roughly 20K tokens, without ever loading the whole game. One chat per session.

## 1. Find the game

The project doc `game_repo.md` names the repo in one line (`owner/repo`). If the project has no such doc, ask the player which repo. Game data never comes from other project docs or pasted attachments.

## 2. Attach and clone

1. `add_repo` with the owner, the repo and `access: "push"`. If it's refused, tell the player the reason it gives and stop.
2. Clone exactly as the tool's reply says: one clone, with a generous timeout, into `/home/claude/<repo>`. A shallow clone is fine; `./gm` fetches the save tags and history it needs.
3. `register_repo_root` with that directory.
4. From here on, every `./gm` command runs from the repo root.
5. Before any other `./gm` command, open this chat's first turn, handing over her load message:
   ```
   ./gm turn new start <<'END_TURN'
   ::her
   OOC: load
   END_TURN
   ```
   It prints the turn's id. Every later reply starts with `./gm turn new <the latest id the chat shows>`, handing over your previous reply and her message (`engine/procedures/rewind.md`). If it says turns are tracked automatically, skip it for the rest of the chat.

## 3. Check the state

Run `./gm status`.
- **`in-play` at session 0:** setup was started in another chat and never saved. Do step 4 (it continues session zero), then go back to `engine/procedures/new_game.md`, and pick up where the setup log (`./gm session show`) leaves off. Don't open a scene.
- **`in-play` at session 1 or later:** the last chat ended without saving.
  - Show the player what's in the open log (`./gm session show`).
  - Ask her: pick up from there, or throw it away (`./gm session discard --yes`)? Don't guess.
- **Validation errors:** fix them before play.
- **A warning that a save can't be found:** stop, and fetch more history (the warning gives the command) before anything else. `./gm` re-creates a missing save tag by itself when the save commit is there.
- **`blank`:** this game hasn't been set up. Follow `engine/procedures/new_game.md` instead.

## 4. Start the session

`./gm session start --trailer "<line>" --chat <this chat's id>`

This also puts the clone in play: HEAD is detached (the branch is remembered), every `./gm` command commits locally, and GitHub is kept three turns behind (`engine/procedures/rewind.md`). That's normal; don't check out a branch.

- **`--trailer`**, repeated once per line: the attribution lines your environment asks commit messages to end with, if any. They're stored for this clone, so every later commit uses them without being asked.
- **`--chat`** is optional. Call `recent_chats` with `n: 2`; this chat is the one whose first message is the load message you just received, with the same send time, and its URL ends in the id. The id lets a later chat fill transcript gaps from this one. If you can't tell which chat it is, leave `--chat` off.

## 5. Read, in this order

1. `./gm boot`: the one-page briefing. It covers now, the last session, this game's rules, premise and tone, the whole PC, the active cast, threads, factions offscreen, items and conventions.
2. `engine/player.md`: the player's standing preferences and house rules.
3. `engine/systems/deem_pure.md`: the rulebook.
4. `engine/story.md`: story craft.
5. `game/gm/arc.md`: behind the screen. Then the current episode's plan, wherever `arc.md` says the plans are (its "Episode plans" section, or a line naming the file). Read only the current or next episode, not the whole arc's plans.
6. `./gm transcript tail --n 6`: the last story turns, word for word (OOC turns are skipped), so the voice picks up where it left off. That's the end of the previous session, or, when you're continuing an open session, the end of this one so far.
7. `./gm prep`: cards for everyone `now.md` lists as present, plus the place. You can also name them: `./gm prep kit bo @lantern`.

Don't read all the cards or the full history. Pull what each scene needs, when it needs it.

## 6. Open

Do the tool calls first, then write.
1. `./gm scene "picking up from last session"` logs the opening scene. Add `--day/--time/--place/--present` only if something has changed.
2. Then write your final message, with no tool calls after it:
   - one OOC line: loaded, which session, where we are
   - a "previously" of two or three sentences, only if the player asks or it's been a long time
   - the scene header (`— Day 12 · Friday, March 13 · evening —`), picking up exactly from `now.md`'s Situation
   - stop at the player's first decision

## If this chat gets compressed later

Earlier messages replaced by a summary means context was compressed. Before the next beat:
- Open the turn as always, first: `./gm turn new <the latest id you can see>`, or `./gm turn new latest` if the summary dropped them all.
- Run `./gm resume`. It prints the boot card, the player's rules, the live `now.md` and this session's log.
- Run `./gm prep` for the current scene.
- Re-read the last few turns with `read_conversation("current")` if you need exact wording.

Never trust the summary for canon.
