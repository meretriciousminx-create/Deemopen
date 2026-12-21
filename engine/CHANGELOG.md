# Engine changelog

## 0.13.1 — 2026-12-21

ChatGPT play now loads the player and story guides, checks knowledge against facts, supports portable checkpoints and provides a Python dice fallback. Native game files and rules are unchanged.

## 0.13.0 — 2026-12-18

**Encounters sized to the stakes (her request, trialled first in one game).** The rulebook gains "Encounters: sized to the stakes", after "Resistance comes before the win", plus a line in the quick reference.
- Encounters come in four tiers: brush, fight, set piece and boss.
- A boss gets three clocks (a gate, the boss itself, and the boss's own plan ticking every exchange nobody presses it) and a turn at half.
- A roll's ticks land on one clock and don't spill over. A critical buys an opening but never ends a boss from below half.
- Tiers set clocks, not dice: position and effect stay judged from the fiction. Limited effect needs a real gimmick or edge, and the right approach is better effect the ordinary way.
- A hidden weakness is never gated behind one action.

`story.md` adds encounter tiers and starting clocks to what an episode plan holds.

## 0.12.3 — 2026-12-12

**Stock tells go (her request).** `player.md` no longer lists "legs shaking" among real reactions in sex scenes (a listed example gets used as a tic). The narration note now cuts the weird stock tells as a group: red or pink ears, blushing to the ears, stammering, trembling or shaking with nerves, want or anticipation; feelings show in what people say and do.

## 0.12.2 — 2026-12-12

**Two notes from Concord S6, for every game (her request).** `player.md`: no trembling or shaking as a tell of nerves, want or anticipation, next to the red ears and stammering ban; a real physical reaction at a peak is still fine. And traits are written literally, with limits and costs, never as a label or metonym that later beats inflate (Celerine's "mimic" grew into a superpower). Nothing to do in a game beyond `./gm engine-update`.

## 0.12.1 — 2026-12-10

**Skulk, not Finesse.** The Scum and Villainy action set listed Finesse, a Blades action, where Scum and Villainy's own sneaking action, Skulk (sneaking, picking locks and pockets, sleight of hand), belongs. Violet caught it while setting up a Starfinder game. `gm.py` and the rulebook now list Helm · Scramble · Scrap · Skulk. A Scum and Villainy PC card written before this still says Finesse: `./gm validate` names the rename, and renaming Finesse to Skulk on the card keeps its rating. Blades games are untouched.

## 0.12.0 — 2026-12-09

**Story craft.** The engine had real craft for prose (Phase 2: what goes wrong, and why) but only a setup checklist and a pile of vetoes for story, plus rules that pushed the wrong way. A review of Concord (S0 to S5) found:
- The rulebook said "After every success ask: was that too easy? If yes, complicate now", the hard stops said "Success without real obstacles? Add friction", and player.md repeated it. Nothing kept it inside the action, so it fired after wins. In S4.5, with Quietus won, the leak proved and the captured pilot testifying on a herald's band, the herald raised the bar of proof, an ops commander laid out a multi-step plan to meet it, and the herald set off to question an ally. Her veto: "let a win be a win."
- `story_setup.md` asked "Why doesn't the easy way work?" of every shortcut, so arcs started with blocks built in against her smart moves.
- She asked nine times across Concord's six sessions (two of them before play began) for the game not to turn into intrigue. The S1.5 ruling marked it for all games; it never reached the engine.
- Episode plans lived in `game/gm/arc1.md`, which load never read and prep never shows.
- Episode 1's plan had two rescues competing for her and a turn midway. Episode 4's was a straight line of single rolls.

What changes:
- **New `engine/story.md`,** read at every load and before planning. The core (something she cares about in play, an open outcome, what happens next follows and still surprises). The game's question: genre is which question the story keeps asking, and intrigue and investigation are genres, not defaults. Seven principles, each with how it goes wrong: start from someone else's plan (the hurdle sequence); ask what the dice can't answer (the empty win); turn it (the predictable episode); therefore and but (the convenient world, the blind invention); wins change the world (the reopened win); rhythm (manufactured friction, the stall); shape and escalation (the samey episode). Then secrets and reveals (the leak and the wall), plans are bets, and the arc, the episode and the scene.
- **Rulebook:** "Obstacles before success" becomes "Resistance comes before the win": big goals take more than one roll because the opposition is competent and has a plan; once she's won, it's won. Hard stops: the plot-hook line now targets destiny nothing in the world caused; new: something that happened because the scene needed it; "Success without real obstacles? Add friction" becomes "A win reopened, or a catch bolted onto it? Let it stand." "Mysteries simmer" is gone. Two new drift patterns.
- **player.md:** "After every success, ask whether it was too easy" becomes: the challenge is built into the plan before she gets there, and once she's won something it stays won.
- **Project instructions:** `story.md` in the repo list; a new Every Response step 5, *Story*, and self-check item 5; an invention that touches the plot checks the plan first; "Several meaningful obstacles before major success" now says why, and that a win stays won.
- **story_setup.md:** her answer about what sessions should feel like sets the game's question, written at the top of `arc.md`. "What happens if she takes the easy way?" replaces "Why doesn't the easy way work?": sometimes it simply works. Episodes are built from plans.
- **Episode plans get read.** The `arc.md` template gains "The question" and "Episode plans"; load reads `story.md` and the current episode's plan; the save plans the next episode from the new situation instead of defending the old plan.
- **`./gm engine-update` hands over the project instructions** (her request). It checks whether `engine/project_instructions.md` actually changed. If it did, it prints the new version in a code fence, ready to copy, and the GM puts that block in its reply exactly as printed; if not, it says there's nothing to paste. `./gm engine-update --instructions` prints the current ones on demand and changes nothing.
- Updating a game: `./gm engine-update` between sessions. This one update still runs on the game's old tool, which won't print the instructions, so afterward run `./gm engine-update --instructions` and give her the block to paste into that game's project. At its next save, add "The question" and "Episode plans" sections to its `game/gm/arc.md` (Concord's plans are in `game/gm/arc1.md`).

## 0.11.0 — 2026-12-07

**The romance kit,** from the rules built up in the Haremorharm game, minus that game's specifics.
- **`romance: yes/no`** in `campaign.md` front matter (missing means no). With it on, `./gm new npc` gives the card an **In bed** section: one line each for Vibe, Into, Off, Underneath and With the PC. Tastes and vibe, never a script.
- **`./gm prep` and `./gm card` hold In bed notes back** unless `--intimate`, so they don't tint scenes that aren't sexual; prep says whose are held. Older cards' GM-notes bullets starting "In bed" or "Kink-coded" are held back the same way. The rulebook's "Sex scenes stay on the page" says to prep with `--intimate` before one.
- **player.md:** a "Sex and bodies" section (plain words, bodies to scale, real reactions in proportion, no decorative clichés, true-to-life details, the real-body test, clothes hide things, orgasms never rushed, no clock pressure); describing people in depth, men too; casting for type and vibe only; a "Her character" section (brief OOC authenticity notes on her PC; no coddling her for playing someone unlike herself); never roll to seduce or to be liked (also in the rulebook's "When to roll").
- **Session zero** asks the romance questions (heat, who's romanceable, her list of dynamics to spread across them, casting, consent settled behind the screen for a dark premise) and settles the tech and feel. FORMAT.md documents the switch, In bed and casting.
- Updating a game: `./gm engine-update`. For a romance game, set `romance: yes` in its campaign.md with the player's say-so. The project instructions didn't change.

## 0.10.0 — 2026-11-28

**People first.** Across four games (Guy, Rail-, Aire-, Male) she asked about eighty times for characters to be kept authentic: "keep him authentic", "don't flatten", "no flanderizing", "as I seemingly must constantly remind", "why must I repeat this". The rules were in each campaign.md. The engine kept them out of sight and pointed the GM at everything else:
- Every checklist run before voicing an NPC (Lock 2, the rulebook's memory check, NPC consistency) said to read their goals, relationship and voice. None said to read who they are.
- `./gm prep` printed the card in card order: Now, by then a recap of the plot, first; then the newest eight voice lines, so the latest arc's register became the whole voice; then a page of open loops and notes. It never showed her rulings about the person.
- Her "Authenticity (all games)" ruling was marked "belongs in Deembase's engine/player.md" in the Guy game's S1.4 and never got there, so every new game started without it.

What changes:
- **`./gm prep` leads with the person.** Each NPC block opens with *Her word on <name>*: every campaign ruling and veto about them (named in its first words, or an authenticity ruling naming them anywhere) and GM-notes lines that record her word. Then *Who they are*: Character, Look, and Voice lines spread across their whole history, first to last. Then *What's happening to them*: Now, Toward the PC, Wants, loops, notes. Her general rulings about people (authentic, no tropes, no flanderizing) print once above the cast, with a short frame: their own nature drives them, not the plot, the latest events, or what she or her character wants. `./gm card` leads the same way, with every voice line.
- **player.md gets "People are people"**: authentic always; no drift toward what she wants (no generic dom, saint, hand-wringer or romance-novel lover); no flanderizing; plot doesn't overwrite people. Also her "Gloves off (all games)" content rule from the same game.
- **The checklists start with who they are**: Lock 2's reading order, a new *People* step in Every Response, a self-check item, the rulebook's memory check and NPC consistency, and three named drifts in "NPCs are whole people" (plot rollover, drift to the ideal, the tic takeover).
- **Cards**: Character asks for rough edges and a life apart from the PC and the plot; Now is the person's state, not a recap. The save writes a ruling about one character naming them in its first words, offers to move all-games rulings into player.md, and compact keeps voice range.
- Updating a game: `./gm engine-update` between sessions, then paste the new `engine/project_instructions.md` into that game's project. No card changes needed: prep finds her existing rulings by name.

## 0.9.5 — 2026-11-28

A review of 0.9.3–0.9.4 found three holes.
- **Regenerating the same reply again asks for a new direction.** The notice was the same on every regenerate, and the chat was too, so take 3 came out like take 2. The tool now counts the takes of a reply (by the last turn the chat kept and her message): the first regenerate still asks for another take that may keep the beat, and from the third take on the notice says she has passed on that many versions, so the beat itself is likely what isn't landing. Going back and regenerating an older reply carries on its count; an edited message starts its own.
- **A refused command says which it was.** After an undo, the `✗ Not done` line now names the command it refused, so the GM can re-run what was still right. Session 6 shows the GM logging a veto from her message in the same call as `./gm turn new`; on a regenerated turn, 0.9.4 would have refused it without saying which command, and it was easy to lose.
- **The notice comes even when the replaced reply changed no files** (an OOC answer before a session starts, say). It used to print only when the undo changed something, so those regenerates got no notice and came back the same.
- Wording: "fresh inventions where you'd invent anyway" replaces "new specifics", which could read as renaming canon.
- Updating a game: `./gm engine-update` between sessions, then paste the new `engine/project_instructions.md` into that game's project.

## 0.9.4 — 2026-11-28

- **A regenerate asks for another take, not a ban on the first idea.** 0.9.3 told the GM to name its first idea and do something else, which would throw out a beat she liked when all she wanted was a rephrase. Now the `↺` line says she wants another take: keep what the beat needs, but write it fresh, with new wording, new specifics (names, histories, images, what people say) and a different angle where one serves. The same reply is what's ruled out, not the same beat. For an edit: answer the message as it stands, reaching for new specifics over the obvious ones. The chain guard is unchanged.
- Updating a game: `./gm engine-update` between sessions, then paste the new `engine/project_instructions.md` into that game's project.

## 0.9.3 — 2026-11-28

- **A regenerate now asks for a different reply, not just a clean slate.** Since 0.9.2 the files carry nothing of a replaced attempt, but regenerates still came back as the same reply, details and all. The cause was the model, not the files: the new attempt gets the same chat, so it has the same first idea. In session 6 of the Guy game, a regenerate re-invented the same burned great-great-grandmother in the same cathedral square, before it had read a single file. The `↺` line now says which it was. For a regenerate (her message unchanged, or resent word for word, even from several turns back): name your first idea for the beat to yourself and take another (a different turn for the NPC, different inventions, a different place to stop), keeping canon and her message. For an edit (other words in the same place): answer the message as it stands, and reach past the first idea where it leaves room. It still names nothing from the old attempt.
- **Changes chained after an undo are refused.** The GM often plans the whole beat before its first tool call and chains its logs right after `./gm turn new`; the same session shows a regenerated beat logged in the same call that undid the old one, before the `↺` line could be read. Now, when a command undoes a replaced attempt, every roll, log, scene move or other change run after it in the same shell (the same Bash call) is refused with `✗ Not done`. Lookups still run, and the GM's next call, a new shell, goes through. Ordinary turns aren't affected. Linux only (it reads `/proc`); `DEEM_CHAIN_GUARD=off` turns it off.
- Updating a game: `./gm engine-update` between sessions, then paste the new `engine/project_instructions.md` into that game's project.

## 0.9.2 — 2026-11-23

- **A regenerated or edited turn no longer leaks into the new attempt.** The undo itself was sound, but the `↺` line told the new attempt what it undid: her old message, quoted up to 70 characters (the whole thing, for a short edit), and the cards the old attempt made, by file name. Card names are their content (`cast/ines-vey`, `facts/ines-poisoned-the-mayor`), so the new attempt read the old one's NPCs, places and reveals before writing a word, and used them. Edit a line out, and the reply answered it anyway. The `↺` line now says only that something was undone. Ids of undone turns are kept without her words, and `./gm turn` and `./gm resume` no longer quote her message; `./gm turn` counts changed files instead of naming them.
- **`./gm turn new` catches a regenerate even when it's given a stale id.** After compression, the old instructions said to run `./gm resume` first and pass the latest id on record. If she had regenerated that very turn, nothing was undone, and `resume` had already printed the discarded attempt's log. Each turn now keeps a fingerprint of the reply and message that opened it: when the GM names the newest turn but hands over the same words that opened it (or, with no reply after compression, the same message), that turn is undone too. `./gm turn new latest` is for when a summary dropped every id. A message she sends twice in a row is safe, since a different reply comes before it.
- **`./gm turn new` comes before anything else that looks at the game**, never in a parallel call beside it, and after compression it comes before `./gm resume`. Until it runs, the files may still hold the attempt she threw away. Play logs showed lookups run ahead of it.
- Updating a game: `./gm engine-update` between sessions, then paste the new `engine/project_instructions.md` into that game's project.

## 0.9.1 — 2026-11-18

- **New crutch: motif latching** (Phase 2, #23 in `engine/systems/deem_pure.md`). A detail that landed once kept coming back every beat and in every mouth until it was a tic: one session used the same habit 35 times across six characters, plus a ticking clock, folded hands and a run of horse similes. A detail, image, gesture, prop or phrase now gets one strong appearance and is spent unless repeating it does work (a dream remixing the day, a character knowingly quoting someone, a callback that turns something). Traits stay with their owners; no recurring props as filler; vary simile families; scan against the last several replies before sending. Also added to the crutch list and the Every Response scan in `engine/project_instructions.md`: paste the new project instructions into each game's project.

## 0.9.0 — 2026-11-13

- **Transcripts are back in chats with no local session file.** Since the Claude app stopped leaving a copy of the chat in the workspace, sessions were saved without their word-for-word transcript. Now the GM hands the words over: every `./gm turn new` takes a here-doc with `::reply` (the GM's previous reply, exactly as she saw it) and `::her` (her new message), and appends both to `game/history/transcripts/S<n>.md`. They're written as part of the new turn, so a regenerated reply or an edited message takes them out with everything else, and the new attempt records them again: the transcript only ever holds the version of the chat she kept. Costs roughly 300 output tokens a turn (session 2's replies averaged about 1,100 characters).
- Whatever isn't handed over gets a GAP line and a `⚠ Transcript` note: a reply the summary swallowed after compression, a missing message, the last reply of a previous chat when a session carries on in a new one (marked once, by the new chat's first turn). The save fills GAP lines from the chat, as before. `./gm status` counts turns and GAP lines.
- OOC replies run `./gm turn new` too now; a reply that skips it leaves its exchange out of the transcript. `./gm transcript sync` says there's nothing to sync in these chats. Chats with a local session file keep exporting from it, unchanged.
- Not covered: sessions already saved without a transcript stay that way; their chats are still readable with `read_conversation`.
- Updating a game: `./gm engine-update` between sessions, then paste the new `engine/project_instructions.md` into that game's project. Until then the old instructions leave a GAP line on every turn.

## 0.8.0 — 2026-11-11

- **Regenerated replies are undone again in chats with no local session file.** The Claude app now keeps the conversation on Anthropic's side and only runs tools in the workspace, so `./gm` had nothing to read and couldn't tell a regenerated or edited turn from a new one. Now the GM tells it: every reply starts with `./gm turn new <id>`, passing the id from the latest `Turn … begins` line the chat still shows (`start` on a chat's first reply). A regenerate or an edit takes that turn and every later one out of the GM's view, so the id passed is older than the newest on record, and everything after it is undone, as before: purely local within the last three turns, committed on top beyond them. Unknown ids and ids that were undone earlier undo nothing and say so.
- `./gm turn` and `./gm turn undo` work the same way in these chats. `./gm status` and `./gm resume` show the latest turn on record. Chats that do have a session file keep working as before, and `./gm turn new` says it isn't needed there.
- Not covered: saves in these chats still don't include the word-for-word transcript, since only the app's file had your replies. Chronicles and play logs are unaffected.
- Updating a game: `./gm engine-update` between sessions, then paste the new `engine/project_instructions.md` into that game's project. It adds `./gm turn new` to every reply.

## 0.7.0 — 2026-11-10

- **Story setup.** New `engine/procedures/story_setup.md`: how to think through a new game's story in any genre. Questions to settle with the player, ten questions to answer behind the screen, planning over time (arcs, a calendar, clocks, chapters), principles, where each answer goes, and a checklist for before the first scene. Drawn from how Magical was set up, with its specifics left out.
- `new_game.md` points to it in steps 4 to 6, including an optional fresh-eyes check of the design before the setup save. The `arc.md` template points to it and gains a "Where things stand" section.
- Updating a game: nothing to do. It only matters when setting up a new game. Project instructions are unchanged.

## 0.6.1 — 2026-10-07

- **GitHub Actions no longer runs on every turn.** In play, `./gm` pushes settled turns to GitHub about once a turn, and the `check` workflow ran on every push, roughly two billed minutes each, enough to use most of a month's free minutes in a week of play. It now runs only when engine files (`engine/`, `gm`, `.github/`) change, cancels a superseded run, and can be started by hand. Game data is still validated locally by `./gm`.
- Updating a game: `./gm engine-update` brings the new workflow. Until then, disable the `check` workflow in that game's Actions tab.

## 0.6.0 — 2026-10-02

- **Consequences are fiction first.** The rulebook and the player profile now say it plainly: the consequence is what this situation would honestly do to her. Several may be honest (a swordfight: a cut, or unhurt but backed into a worse spot), sometimes only one is (a gun to her head: harm). No bad stuff from thin air, no harm by default, and variety comes second to honesty. Stop where the consequence lands.
- **Harm counts only where it gets in the way** (a sore arm doesn't touch Survey), and heals with care at breathers, not on a calendar: lesser goes at a breather, moderate drops with real care, severe needs a doctor or better. New `./gm harm add | heal | list`, kept in the PC card's new Harm section; every roll shows her injuries.
- **Special armor:** every action at 4+ resists one consequence per breather, by two steps, three for a great description; never the action that caused it; no roll; what it leaves behind stays. New `./gm resist`, and rolls remind you which armor is ready.
- **Breathers:** she calls them. `./gm breather` refreshes armor and heals lesser harm, and lists what needs care.
- Project instructions: `OOC: I resist with…` and `OOC: breather`, and the fiction-first consequence step. Paste them into each game's project.
- Updating a game: move any injury that still bites from the PC card's Body section into `./gm harm add`.

## 0.5.0 — 2026-10-02

- **Position, effect, consequences and clocks, rewritten.** In Newgameplus 23 of 24 rolls were risky and standard, the tool's defaults, stakes were menus of possible disasters, and no challenge in a scene had a clock. The rulebook now has decision tests for position and effect (quality, scale, potency; trading position for effect; zero effect means no roll), one stake per roll, an outcome table by position, five consequence kinds sized minor, standard and serious, harm levels with what they do to later rolls, one roll per response, and full guidance on when and how to use clocks, following Blades in the Dark.
- `./gm roll` requires `--pos`, `--eff` and `--stakes` (fortune rolls excepted), refuses zero effect, and prints what the result calls for at that position. `--clock` ticks a progress clock by effect on a success (a critical adds one; a fortune roll ticks 1, 2, 3 or 5).
- New `./gm clock`: `new` (scene clocks in `now.md`'s new Clocks section, or `--on` a thread or faction card), `tick`, `done` and a list. Every change is logged, `prep` and the boot card show clocks, a scene move reminds you of open ones, and `validate` flags clocks it can't read.
- Project instructions: the adjudication steps and self-check now cover judging position and effect, clocks, one roll per response and showing the cost. Paste them into each game's project.

## 0.4.5 — 2026-10-02

- A reply's fingerprint now runs through its first tool call, whose id the API makes new for every attempt and which is in the chat file before its command runs. Two attempts that open with word-for-word identical text are told apart, and identical turns at different points in the chat are never confused. Records made under 0.4.4 keep working; only their old fingerprint is ignored.

## 0.4.4 — 2026-10-02

- **Edits and regenerates are caught however the app numbers them.** The app's record ids are deterministic, so an edited message, or a regenerated reply, can reuse the old attempt's ids. In Newgameplus an edit slipped through that way and the GM had to stop and ask which version was canon. Turns are now recognized by her message's words and timestamp plus a fingerprint of the reply's content, which is new on every attempt; reused ids, new messages hung under old ones, and rebuilt files that dropped the old branch are all caught. A rebuilt file with new ids but the same words and replies undoes nothing.
- Transcripts take only the occurrence of a reused id that the live chat uses, so a replaced attempt never leaks in.
- An undo is no longer blocked by a sync or an engine update in between: what the sync brought in is kept, and the undo is committed on top. Only a save, discard or rewind stops it.

## 0.4.3 — 2026-10-01

- Player profile: saved text must be plain (no metonyms, euphemisms or private shorthand; a fresh chat has only the files), and no real-world religious gestures or institutions in invented worlds.

## 0.4.2 — 2026-10-01

- Player profile: new PCs start with 17 action dots, stacked in the core actions she names. `new_game.md` points to it.

## 0.4.1 — 2026-10-01

- Project instructions: the two-call limit is gone. Fidelity comes first (never guess to save a call); batching is only how calls are grouped. New names are checked with `&&` before the logs that use them, and a `✗` in chained output is called out. Paste them into each game's project.
- `./gm name` exiting on a clash no longer skips the local turn commit.

## 0.4.0 — 2026-10-01

- **No more "commit and push" stops.** The Claude app checks the repo at the end of every reply and made the GM commit and push the turn in progress, every turn. Now `./gm session start` puts the clone in play: HEAD is detached (the branch is remembered in `git config deem.branch`), every `./gm` command commits `game/` locally (one commit per turn, amended as it goes), and GitHub is kept three turns behind by a background push as each new message arrives (`DEEM_TURN_BUFFER` changes the three). Redoing any of the last three turns just drops local commits; going further back commits the undo on top. Saves, `./gm push` and `./gm checkpoint --now` send everything.
- Project instructions: two tool calls a turn at most (lookups, then writes, `./gm` commands chained with `;`), `OOC: checkpoint` is `./gm checkpoint --now`, and the GM no longer checkpoints after big moments. Paste them into each game's project.
- The queued checkpoint from 0.3.1 is gone; play mode replaces it.

## 0.3.1 — 2026-10-01

- Checkpoints hold only settled turns: a turn settles when the player's next message arrives. The automatic checkpoint runs at the first command of her new turn (before it changes anything), and `./gm checkpoint` mid-turn is queued until then, dropped if she regenerates instead (`--now` overrides). A regenerated reply never has to be undone on GitHub; going back over an already-checkpointed sequence commits the undo on top as `undo replaced turns`.

## 0.3.0 — 2026-10-01

- **Regenerate freely.** Before every command, `./gm` reads the chat's session file as the tree it is and notices any attempt the player replaced (a regenerated reply, or a message edited and resent, even several turns back). It puts `game/` back to how it was when that attempt began, so its log lines, rolls, scene moves, card edits and burned names vanish with it, and prints a `↺` line. Snapshots are local git trees under `refs/deem/turns/`, never pushed. An attempt that saved, discarded, rewound, synced or updated the engine is never undone silently: the GM is told to ask. If the replaced attempt had checkpointed, the undo is committed on top.
- Transcripts follow only the live branch of the chat: replaced attempts never reach them.
- `./gm turn` shows what this turn has changed; `./gm turn undo` goes back to before the last reply, for "OOC: redo that".
- Sex scenes are played on the page, human and unflinching, not as erotica, and never stopped "at the door": a new rulebook section, a line in the player profile and in Lock 3 of the project instructions (paste them into each game's project). The player profile also notes that regenerated rolls are simply rolled again.

## 0.2.2 — 2026-10-01

- Saves are done by one agent, never helper agents: the GM reads the transcript in slices and writes each slice's notes into the session file before reading on. The player profile gains a Budget section: no helper or parallel agents unless she asks or agrees.

## 0.2.1 — 2026-10-01

- Pushes send the branch first and the save tags separately. A setup that refuses tag pushes no longer blocks saves; the tags are re-created from the save commits.

## 0.2.0 — 2026-09-30

- NPC cards gain a `Character` section (temperament, habits, backstory, the people in their life), and `./gm prep` shows it.

## 0.1.1 — 2026-09-30

- Uses Deembase's canonical name (`meretriciousminx-create/Deembase`) for engine updates and `add_repo`.

## 0.1.0 — 2026-09-30

First version of Deembase: generic engine, blank game format.

**Data model.** Cards hold current truth, with append-only history. Knowledge lives in facts, each with knowers and scene refs, and scopes public, secret and gm. Only `public` is common knowledge; an unknown scope counts as secret.

**`./gm`:**
- Lookups:
  - `prep`: cast, knowledge, ranked blind spots, hazards, place secrets. Names in `now.md` never get a guess.
  - `card`, `knows`
  - `recall`: accent-folding, with spoiler labels on GM-only and secret hits
  - `name`: fuzzy collision check
- Session: `scene` (keeps now.md current), `log`, `roll` (reads the PC's ratings), session zero, `resume` for after compression.
- Transcript export from the live chat, with GAP markers for compression and for a session continued in a new chat.
- Safety:
  - `validate` and `audit`, including leftover git conflict markers
  - `save`, `checkpoint` and automatic checkpoints. A save or rewind whose commit fails changes nothing.
  - `discard` and `rewind`: git-backed and tagged `save-NNNN`. Tags are fetched automatically, and re-created from the save commits if lost. The remote is checked first.
  - `sync`: checkpoints unsaved work, then merges. A conflict is undone, never left in a card.
  - stored commit trailers
- Writes never guess at a name.
- `engine-update` from Deembase: removes deleted files, and refuses engine files that match no Deembase version.

**Docs.**
- Procedures for load, save, compact, new game, rewind and engine updates.
- The Deem Pure rulebook and the player profile.
- Generic project instructions ("tools first, write last").
