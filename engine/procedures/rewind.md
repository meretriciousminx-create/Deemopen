# Rewind and discard

Nothing is ever really deleted: sessions that stop being canon move to `game/history/scrapped/`, and git keeps every save. Discarding and rewinding both change canon, so confirm with the player before running either. Undoing a single turn doesn't need confirming.

## A regenerated reply or an edited message

`./gm` notices an attempt the player replaced in one of two ways.

**When the chat has no local session file** (the Claude app keeps the conversation on Anthropic's side and only runs tools in the workspace), `./gm` can't see the chat, so you tell it where the chat stands, and hand it the words for the transcript. Start every reply, OOC ones included, with `./gm turn new <id>` and a here-doc, then your lookups on the lines after it:

```
./gm turn new T14-qx <<'END_TURN'
::reply
(your previous reply, copied exactly as she saw it: the final message only, OOC lines included)
::her
(her message, copied exactly as she sent it)
END_TURN
```

Pass the id from the latest `Turn … begins` line the chat still shows you. On the chat's first reply, pass `start` and only `::her`. Nothing that looks at the game comes before it: no other `./gm` command, file read or grep, and nothing in a parallel call beside it. Until it runs, the files may still hold the attempt she threw away.
- A regenerated reply or an edited message takes that turn, and every later one, out of what you can see. So the id you pass is older than the newest on record, and `./gm` undoes every turn after it, then opens a new one and prints its id for the next reply.
- If the id you pass is the newest on record but she regenerated that very turn (the id came from `./gm resume` or a summary), the words give it away: the same previous reply and the same message that opened it, or, with no reply to hand over, the same message. That turn is undone too.
- The `↺` line never quotes her old message or names what the attempt made, because the new attempt reads it before writing a word. It does say whether she regenerated your reply (her message is the same) or edited her message (other words in the same place).
- Hiding the old attempt isn't enough: the new attempt has the same chat, so its first draft comes out close to the reply she threw away. On a regenerate she wants another take: keep what the beat needs, but write it fresh, with new wording, fresh inventions and a different angle where one serves. The line counts the takes of a reply: from the third, the beat itself is likely what isn't landing, so change it, not just its wording. On an edit, answer the message as it now stands, reaching for fresh inventions over the obvious ones. The line comes even when the replaced reply changed no files.
- Decide the beat after reading what `./gm turn new` printed. When it undoes something, any roll, log or other change chained after it in the same Bash call is refused (`✗ Not done`, naming the command): it was planned before you knew. Lookups still run, and the next call goes through: re-run whatever of it is still right, like a veto from her message. (Linux only; `DEEM_CHAIN_GUARD=off` turns it off.)
- The two texts go into `game/history/transcripts/S<n>.md` as part of the new turn, so an undo takes them out with everything else, and the new attempt hands them over again. The transcript only ever holds the version of the chat she kept.
- Run it once per reply. A second run in the same reply with the same id would look like a regenerate and undo the reply's own work.
- A reply that runs no `./gm` command opens no turn. The next reply passes the same id again, nothing is undone, and that exchange is missing from the transcript without a GAP line. That's why OOC replies run it too.
- Whatever isn't handed over (no `::reply` after compression, no `::her`) gets a GAP line and a `⚠ Transcript` note. The save fills GAP lines from the chat.
- An id that isn't on record undoes nothing and says so (`⚠`). So does an id that was undone earlier, which means she has gone back to a version of the chat whose changes are gone: tell her, and ask.
- After compression, `./gm turn new` still comes first: with the latest id you can see, or `./gm turn new latest` if the summary dropped them all. Then `./gm resume`. Hand over your previous reply only if you can still see it word for word.

**When the app keeps a local session file**, there's nothing to do, and `./gm turn new` says so. Before every command, `./gm` checks the chat for an attempt the player replaced (she regenerated your reply, or edited and resent her message, even several turns back) and puts `game/` back to how it was when that attempt began: log lines, rolls, scene moves, card edits, burned names, transcript. It prints a `↺` line when it does, saying whether she regenerated or edited. Write it fresh, as above, and don't mention it. Changes chained in the same call as the command that undid it are refused, as above.

- It walks the turns on record in order and stops at the first one whose message or reply the chat no longer shows: the last turn before it is the anchor, and everything from there on is undone. Each turn is checked at its own place in the chat, by her message's words and timestamp and by your reply up to its first tool call, whose id the API makes new for every attempt. So identical replies are never confused, and the app reusing record ids doesn't matter.
- A sync or an engine update in between doesn't stop it: what the sync brought in is kept, and the undo is committed on top. Only a save, discard or rewind in the replaced attempt stops it; the `⚠` line says what it did. Tell the player and ask.
- GitHub is kept three turns behind, so redoing any of the last three turns only drops local commits. If she goes back further, over turns GitHub already has, the undo is committed on top as `checkpoint S<n>: undo replaced turns`. History on GitHub is never rewritten.
- `./gm turn` shows what this turn has changed so far.

## Undo the last beat on request

Use this when she asks in a new message ("OOC: redo that", "scratch that last bit").

`./gm turn undo` puts `game/` back to how it was when her previous message arrived, which undoes your last reply's changes and anything done so far this turn. Then replay the beat the way she wants. `--turns 2` goes back one more turn; `--turns 0` only undoes this turn so far.

## Throw away the session in progress

Use this for "scrap this session" or "let's redo that".

`./gm session discard --yes --trailer "<line>"`

- `game/` goes back to the last save.
- The session's log, transcript and any chronicle move to `history/scrapped/`, kept but never canon.
- The next `./gm session start` reuses the same session number.

## Go back to an earlier save

Use this for "rewind to before X".

1. `./gm rewind` lists the saves with their dates and titles.
2. Confirm with the player which save she means, and that every session saved after it stops being canon.
3. `./gm rewind save-000N --yes --trailer "<line>"`
   - `game/` goes back to that save.
   - Later sessions' files move to `history/scrapped/`.
   - The rewind is recorded as a new save, so the save numbers keep counting up.

A session has to be saved or discarded before you can rewind.
