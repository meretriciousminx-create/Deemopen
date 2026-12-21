# New game — `OOC: new game`

Every game gets its own private repo made from Deembase, and its own Claude project with the same generic instructions.

## The player sets up (once per game)

1. **Make the repo.** On GitHub, open Deembase and choose **Use this template → Create a new repository**. Make it private and name it for the game. (No "Use this template" button? In Deembase's Settings, tick "Template repository".)
2. **Make the project.** In Claude, create a project for the game:
   - Paste `engine/project_instructions.md` into its instructions.
   - Add one project doc named `game_repo.md` whose only line is `owner/repo`.
3. **Start.** Open a chat in that project and say `OOC: new game`.

## Session zero (the GM)

1. **Attach and clone** as in `load.md` steps 1–2. `./gm status` should say `blank`.
2. **Start recording.** `./gm session start --trailer "<line>"`, with your environment's attribution lines. On a blank game this opens session zero, so the setup conversation gets a log and a transcript like any session.
3. **Read** `engine/player.md`, `engine/systems/deem_pure.md`, `engine/story.md` and `engine/FORMAT.md`.
4. **Talk it through** with the player, a few questions at a time. Don't dump a questionnaire.
   - **The game:** premise, genre, tone, touchstones, what she wants more of.
   - **The story's shape:** the questions under "Start with the player" in `story_setup.md`.
   - **Content** for this game, beyond `engine/player.md`.
   - **Romance,** if the game has sex or romance in it:
     - how hot, and who's romanceable
     - her list of dynamics and kinks she wants in play, to spread across the people she might end up in bed with
     - casting: the actor she'd cast for each of them, for type and vibe
     - for a dark premise (pledges, captivity, arranged marriages, debts), settle consent behind the screen now: who chose to be there and why, under what pressure, and that no still means no if it ever came to that. Then play can stay intense without anyone clutching pearls.
   - **Tech and feel:** the era and how its technology looks and works, so it holds steady in play.
   - **The system:** Blades in the Dark or Scum and Villainy actions.
   - **The PC:**
     - name (run `./gm name`), concept, look, background, personality
     - action ratings (17 dots, stacked in the core actions she names: see `engine/player.md`) and special abilities
     - how they operate, what they carry
   - **Where it starts:** when, where, who's around.
   - **The calendar** (what date Day 1 is) and naming conventions.
5. **Build it,** in this order.
   1. In `game/campaign.md`, set `title`, `action_set` (`blades` or `scum`) and `romance` (`yes` or `no`) first.
   2. `./gm new pc "<Name>"`. It prints the PC's id and writes the right twelve actions. Fill the card.
   3. Finish `game/campaign.md`: `pcs: [<that id>]` and every section.
   4. Make cards for what the opening needs, and no more:
      - a few people, places, factions and threads
      - in a romance game, an In bed section for each person she might end up in bed with: their vibe, what they're into (from her list), what's off, what's underneath, and how that meets the PC. Tastes, not scripts. Put each person's casting in their GM notes as her word.
      - the facts that matter, with their knowers and `S0` refs
   5. Think the story through with `story_setup.md`, then write `game/gm/arc.md`: the truth underneath. Privately; don't show the player.
   6. Write `game/now.md` for the opening moment, or use `./gm scene`.
6. **Check and save.** With her OK, run the fresh-eyes check in `story_setup.md` and fix what it finds. Then `./gm validate`, then `./gm save --setup "Session zero"`.
7. **Start play.** Either she says `OOC: load` in a new chat, or you carry on here:
   1. `./gm session start`.
   2. Do `load.md` step 5, which covers the boot card and the prep for the opening scene.
   3. Open the scene.
