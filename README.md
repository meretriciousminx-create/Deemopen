# Deembase

A blank, reusable home for Deem Pure tabletop games played with Claude. The engine is generic; each game keeps its own world in its own repo.

## Play in ChatGPT

For a standalone game, attach [Deem-Pure.md](Deem-Pure.md) in ChatGPT and say “Run this playbook. New game.” This versioned snapshot includes the player profile and full rules. Refresh it when those sources change.

In a GitHub-connected chat, say “Read CHATGPT_PROJECT_INSTRUCTIONS.md and engine/procedures/chatgpt.md in meretriciousminx-create/Deemopen and run a new Deem Pure game here.” For repeat play, copy the [project instructions](CHATGPT_PROJECT_INSTRUCTIONS.md) into your project. Use a chat with Python and file tools for dice and portable saves.

Say **checkpoint** during play or **save** at the end. Keep the returned campaign file and attach it next time with **resume**. It contains GM spoilers. The public template stays blank. Regenerating a reply cannot undo a saved file. Say **redo that** instead. See the [ChatGPT procedure](engine/procedures/chatgpt.md).

## How it works in Claude

- **One repo per game**, made from this template. Claude clones it at the start of every chat and saves back to it with git.
- **Cards hold what's true now** (people, places, secrets, threads). **History holds what happened**: a chronicle for every session plus the full transcript, append-only.
- **Claude looks things up with `./gm` instead of remembering:** who's in the scene, what each person knows, where a door leads, what someone said three months ago.
- **Every save is a commit tagged `save-0001`, `save-0002`, …** You can see exactly what changed, and go back to any save. (If your setup can't push tags to GitHub, `./gm` re-creates them from the save commits.) During play every turn is committed as it happens, and GitHub is kept three turns behind, so a dead chat loses at most the last three turns.
- **Regenerate freely.** Regenerating a reply, or editing and resending a message, undoes everything the replaced attempt wrote to the repo (log lines, rolls, scene moves, card edits), and the transcript keeps only the version the chat shows. Within the last three turns it never reaches GitHub at all.

## Start a new game

1. **Make the repo.** On GitHub: Deembase → **Use this template** → **Create a new repository**. Make it private and name it for the game. If you don't see "Use this template", tick **Template repository** in Deembase's Settings first.
2. **Make the Claude project.**
   - Paste [`engine/project_instructions.md`](engine/project_instructions.md) into its instructions.
   - Add one project doc named `game_repo.md` containing just `owner/repo-name`.
3. **Start.** In a chat in that project, say `OOC: new game`.

## Playing

| Say | What happens |
|---|---|
| `OOC: load` | Start every chat with this. One chat per session. |
| `OOC: save` | End of session. Claude writes the chronicle and updates the cards. You see a short list of what it invented and what changed, veto anything, and it commits. |
| `OOC: checkpoint` | Puts everything so far on GitHub right now, the last three turns included. |
| `OOC: recall <thing>` | Claude looks it up and tells you where it found it. |
| `OOC: who knows <thing>` | Exactly who knows or suspects it. |
| `OOC: ding` | Advancement. |
| `OOC: scrap this session` | Back to the last save. The scrapped session is kept, not canon. |
| `OOC: redo that` | Undoes Claude's last reply in the files and replays the beat your way. (Or just regenerate.) |
| `OOC: rewind` | Back to any earlier save. Nothing is ever deleted. |
| `OOC: compact` | A tune-up every five sessions or so. |
| `OOC: audit` | Checks that nothing's been lost. |
| `OOC: update the engine` | Between sessions: pulls the latest Deembase engine into this game. |

## What's where

```
engine/                      generic, identical in every game
  project_instructions.md    paste into each game's Claude project
  player.md                  your standing preferences, for every game
  systems/deem_pure.md       the rulebook
  story.md                   story craft: what makes an arc, an episode and a scene worth playing
  procedures/                load, save, compact, new game, story setup, rewind, engine updates
  FORMAT.md                  how cards work
  templates/                 blank cards
  tools/gm.py                the ./gm tool (tests in engine/tests)
game/                        this game only (blank here in Deembase)
  campaign.md                premise, tone, this game's rulings and vetoes
  now.md                     the exact current moment
  boot.md                    the one-page briefing, rebuilt at every save
  canon/                     the cards
  gm/arc.md                  the GM's side of the screen
  history/                   session chronicles, full transcripts, play logs
```

## Keeping games up to date

Improve the engine here in Deembase, then run `./gm engine-update` in each game. It copies the new engine over and never touches `game/`. If `engine/project_instructions.md` changed, Claude gives you the new version ready to copy; paste it into that game's project in place of the old one.

## Good to know

- `game/gm/` is the GM's side of the screen. Peek at your own risk.
- A check runs on GitHub after every push. A red ✗ means a file is malformed; Claude can fix it with `./gm validate`.
- GitHub's acceptable-use rules cover private repos too, including a ban on graphic sexual content. For a game that goes there, set `store_transcripts: no` in its `campaign.md` so the verbatim transcript isn't stored, and keep the chronicles descriptive rather than graphic.
- Run the engine tests with `python3 -m unittest discover -s engine/tests`.
