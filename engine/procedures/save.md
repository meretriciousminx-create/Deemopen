# Save — `OOC: save`

Goal: nothing from the session is lost, and every card says what's true now. This is the one expensive step of a session. Do it properly, from the record, never from memory.

## 0. Sync the transcript

`./gm transcript sync`, then look for `GAP:` lines in `game/history/transcripts/S<n>.md` (`./gm status` counts them). Each marks turns that may be missing: context was compressed before they were exported, the session moved to a new chat, or a reply or message wasn't handed to `./gm turn new`.

In a chat with no local session file there's nothing to sync: each `./gm turn new` recorded your previous reply and her message as play went, and this save's own turn recorded the last story reply.
- Fetch the missing turns with `read_conversation`: `"current"` for this chat, or an id from the log's `chats:` list for an earlier chat. If an earlier chat's id wasn't recorded, `conversation_search` for words from the last turns before the gap finds it.
- Insert them right after the GAP line, in the same `### Player · time` / `### GM · time` format.
- Keep the GAP line itself.

If the game has `store_transcripts: no`, there's no transcript. Gather from the log and from `read_conversation("current")` instead.

## 1. Gather

Read the session log (`./gm session show`), then the transcript, yourself. **Never hand a save to helper agents or parallel workers.** Each one re-reads its own context, so they multiply the cost, and a usage limit hit mid-save strands the work. One agent, in order.

- **Read the transcript in slices** of about 40–60 turns, split at scene breaks (the Read tool's offset and limit).
- **Write down what each slice gave you before reading the next one.** Run `./gm new session` first, and put it straight into `game/history/sessions/S<n>.md` as rough notes under its scene headings; step 2 turns them into the chronicle. Then nothing depends on memory, and a chat compressed partway through the save loses nothing.
- **From each slice, pull out:**
  1. **Scenes:** in-fiction day and time, place, who's present, the beats in order, verbatim lines worth keeping (with speaker), what was revealed and to whom.
  2. **People:** for each NPC who appeared, what changed (feelings toward the PC, wants, where they are, status) and new lines worth keeping. For new people: name, look, role, how they talk, what they want, what they know.
  3. **Knowledge:** every fact established or revealed, and exactly who learned it and how (heard it, saw it, was told by whom), with the scene. Who now suspects what. Who importantly does *not* know.
  4. **The PC:** everything the player stated about the PC (feelings, history, body, looks, attraction, standing procedures), gear gained, lost or stored, money, injuries, every use of a power (declared aloud or silent, target, effect, cost), advancement.
  5. **Player rulings:** every OOC instruction, correction, rule or retcon, verbatim, and what it changed.
  6. **World:** faction moves, news (quote headlines), deadlines, clocks, places established (with layouts), anything said to happen later.
  7. **Small moments:** callbacks, jokes, gifts, texts (verbatim), objects. Anything the player might later ask "did you save the part where...".

  Quote exactly; don't summarize away specifics.

## 2. Write the session chronicle

Turn the notes in `game/history/sessions/S<n>.md` (made by `./gm new session` in step 1) into the chronicle:
- **Front matter:** `title` and `days`, the in-fiction range.
- **Summary:** one paragraph.
- **Scenes:** one `### S<n>.<k> — Day · date · time · place` block per scene. Each has a Present line, the beats in order, verbatim lines (`Speaker: "line"`), what was revealed and to whom, and small moments. These scene numbers are the refs used everywhere else.
- **Rulings:** verbatim where it matters. **Inventions:** everything you made up. **Advancement.** **Loose ends.**

## 3. Update canon

Work through everything that changed.

**Knowledge.**
- New secrets get their own fact: `./gm new fact "Title" --set scope=secret --set "about=[id, id]"`.
- Everyone who learned something: `./gm learn <fact> <who> "how, where (S7.3)"`.
- Everyone who began to suspect something: `./gm suspect <fact> <who> "on what evidence (S7.3)"`.
- Present is not the same as knowing.

**NPCs who appeared or changed.**
- Rewrite Now, Toward the PC, Wants and Last with the PC as current truth. Fold corrections in; don't leave the old version on top. Now is the person's state in two to four sentences, not a recap of the plot: events go in History.
- Add to Look and Character when play reveals something lasting about them, rough edges and private life included, not only what bears on the PC or the plot.
- A ruling she makes about one character goes in campaign.md naming them in its first words ("Keep Ettore authentic: ..."): prep shows every such ruling with that person. A ruling she marks for all games also belongs in Deembase's `engine/player.md`: tell her, and offer to put it there (it needs Deembase attached with push access).
- Add lines worth keeping: `./gm add <id> Voice '"The line." (S7.3)'`.
- Open loops: add new ones, and remove closed ones (note the closing in History).
- Front matter: `./gm set <id> where=<place> last_seen=S7.4 status=<...>`.
- One History line per change that matters: `./gm add <id> History "S7.4: ..."`.
- New people: `./gm name "<Name>"` first, then `./gm new npc "<Name>"`, and fill the card.

**The PC.**
- Rewrite Now, Look, Body, Mind, Resources and Gear as current truth.
- Check Harm (`./gm harm`) against what happened: every injury still biting is there, at the right level.
- Add Standing procedures the player stated.
- Update Bonds and Reputation.
- Record any ding in Special abilities or Actions.
- One History line per change that matters.

**Places, items, factions, threads.**
- Places: layout corrections go in Layout, not in a log.
- Items: current `holder` and `where`.
- Factions: Current move and Next move.
- Threads: clocks and status. Scene clocks in `now.md` that ended with the scene: clear them (`./gm clock done`). Ones still running carry over.
- History lines for each.

**This game's rules.** New rulings and vetoes go in `game/campaign.md`, as current truth, with the session. If the player says a preference applies to every game, write it there marked "(all games)" and tell her it belongs in Deembase's `engine/player.md`. Never edit `engine/` inside a game repo.

**Names.** Names used in passing go in `game/canon/names.md`.

**Now.** Rewrite `game/now.md` for the exact moment:
- front matter: day, date, time, place, present
- Situation
- PC right now: wearing, carrying, holding
- Danger

**Behind the screen.** Update `game/gm/arc.md` if the truth underneath moved. Then the next episode: if it isn't planned yet, or this session changed what it rests on, plan it now from `engine/story.md` ("At each scale"), starting from the new situation rather than defending the old plan. Point `arc.md`'s "Episode plans" at it.

## 4. Check

`./gm audit`.
- Fix every error.
- A warning about a removed Voice, Known-by or History line is fine only if the player ruled it; otherwise put the line back.
- Warnings about missing scene refs: add them where you can.

## 5. Show the player the manifest

Keep it short. It's for her to veto, not a diff:
- What you invented this session (names, places, facts). Does she want to veto any?
- Who learned what.
- Rulings captured.
- Loose ends.

Wait for her OK or her vetoes, and apply the vetoes. If she's away, save anyway and put the manifest in your reply so she can veto later.

## 6. Commit

`./gm save "S<n>: <title>"`. It uses the attribution lines stored at session start. Pass `--trailer "<line>"` to override them.

The command:
- validates and audits
- rebuilds the boot card
- updates the session index
- commits, tags `save-NNNN`, and pushes to GitHub

If it says GitHub has commits this chat doesn't have, stop and tell the player: another chat saved, or the repo was edited on GitHub. With her OK, run `./gm sync`. It commits this chat's unsaved work as a local checkpoint, then merges GitHub's commits in. It never rewrites anything. Then run `./gm validate` and save again.

If both sides changed the same lines, `./gm sync` undoes the merge, so the clone is exactly as it was, and lists the files. Show her those files and ask which version wins, or how to combine them. Then finish by hand:
1. `git merge origin/<branch>`
2. For each listed file:
   - her pick is this chat's version: `git checkout --ours -- <file>`
   - her pick is GitHub's version: `git checkout --theirs -- <file>`
   - she wants them combined: edit the file and delete every `<<<<<<<`, `=======` and `>>>>>>>` line
3. `git add -A`, then `git commit --no-edit`
4. `./gm validate`. It reports any conflict markers left in a file, and nothing commits while they're there.

If the push itself fails, the save is committed, but only in this chat's workspace, which disappears when the chat does. Tell the player, and don't let the chat end until `./gm push` succeeds; it also sends any save tags GitHub is missing.

A warning that GitHub took the commit but not the save tag is harmless: some setups can't push tags, and `./gm` re-creates them from the save commits.

If the commit itself fails, nothing is saved: every file goes back to how it was. Fix the cause that git reports, then save again.

## 7. Report

One or two lines: saved as `save-NNNN` (with the commit link it prints), plus anything that needs her attention.

## Checkpoints

During play, every `./gm` command commits `game/` locally, one commit per turn, so the Claude app never finds loose changes at the end of a reply. GitHub is kept three turns behind: as each of her messages arrives, everything older than the last three turns is pushed in the background. She can regenerate or edit those last turns without a trace on GitHub. If the chat dies, at most those turns are lost, and a save pushes everything.

`./gm checkpoint --now` sends GitHub everything right away, the latest turns included: use it when she says `OOC: checkpoint`. Plain `./gm checkpoint` just makes sure the settled turns are up. Where no turns are tracked (no session file, and no `./gm turn new` in this chat), `./gm checkpoint` commits and pushes as it always did, and `./gm` checkpoints by itself about every 20 minutes of play.
