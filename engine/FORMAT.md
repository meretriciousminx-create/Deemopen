# Game data format

Everything about one game lives in `game/`. Everything in `engine/` is generic and never holds game data.

The rule underneath all of it: **cards hold current truth; history holds what happened.** A card is rewritten when things change, so the first thing you read is always true now. History is only ever added to.

## Layout

```
game/
  campaign.md          premise, tone, action set, this game's content lines, rulings, vetoes, calendar
  now.md               the exact current moment (session, save number, day, time, place, who's present, scene clocks)
  boot.md              GENERATED at every save by ./gm boot --build. The one-page briefing. Never hand-edit.
  canon/
    pcs/               player characters
    cast/              NPCs
    facts/             secrets and knowledge: what's true, and exactly who knows it
    places/            locations, with layouts and exits
    factions/          groups with goals, current move, next move
    threads/           plot threads, with stakes and clocks
    items/             objects that matter, and who holds them
    documents/         in-world texts, verbatim (letters, bills, text threads)
    world/             setting reference (lore)
    names.md           names used in passing that have no card (all burned)
  gm/
    arc.md             behind the screen: the game's question, the truth, the fronts, where this could go,
                       and which file holds the episode plans (more files here as needed)
  history/
    index.md           one row per saved session
    sessions/S07.md    the session chronicle: scenes, beats, verbatim lines, rulings, inventions
    transcripts/S07.md the full transcript of play, written by ./gm as play goes
    logs/S07.md        the running log the GM keeps during play
    scrapped/          logs and transcripts of discarded or rewound sessions (kept, never canon)
```

## Cards

Every card is a Markdown file named `<id>.md` with a front-matter block and `##` sections. Templates are in `engine/templates/`; make new cards with `./gm new <type> "<Name>"`, which prints the new id.

```markdown
---
id: kit-marrow
type: npc
name: Kit Marrow
aka: [Kit]
tier: principal
status: active
where: the-lantern
last_seen: S6.12
updated: S6
---
# Kit Marrow

## Now
...
```

**Front matter** is one `key: value` per line. Lists use brackets: `aka: [Kit, Mouse]` (no commas inside an item). Leave a value empty rather than writing a placeholder. Only the template's keys are read; `./gm validate` warns about any others.

**Ids** are lowercase words joined by hyphens (`kit-marrow`, `the-lantern`). The id is the filename. Once an id exists, never change it: other cards point to it.

**Sections** are `## Name` headings. Keep the template's section names; `./gm` reads them, and `./gm validate` warns about unknown ones (lore cards are free-form). Text inside `<!-- -->` is guidance for the GM and is ignored by the tool.

### Card types

| Type | Folder | Required front matter | Key sections |
|---|---|---|---|
| `pc` | canon/pcs | id, type, name, action_set (`blades` or `scum`), status | Now, Look, Personality, Actions, Special abilities, Dossier, Standing procedures, Body, Harm, Mind, Resources, Gear, Bonds, History |
| `npc` | canon/cast | id, type, name, tier (`principal`/`recurring`/`minor`), status (`active`/`dormant`/`gone`/`dead`) | Now, Look, Character, Wants, Toward the PC, Voice, Open loops, Last with the PC, GM notes, In bed (romance games only), History |
| `fact` | canon/facts | id, type, title, scope (`public`/`secret`/`gm`) | Truth, Known by, Suspected by, Pointedly unaware, Context, History |
| `place` | canon/places | id, type, name | Now, Layout, Regulars, Details, History |
| `faction` | canon/factions | id, type, name, status | Now, Goal, Current move, Next move, People, Toward the PC, Assets, History |
| `thread` | canon/threads | id, type, name, status (`active`/`dormant`/`resolved`) | Stakes, Now, Next, People, History |
| `item` | canon/items | id, type, name | Now, Description, History (custody) |
| `doc` | canon/documents | id, type, title | Text (verbatim), Context |
| `lore` | canon/world | id, type, title | free-form |

Optional front matter:
- `aka`
- `where`: on an NPC, a place id or plain words
- `last_seen`: a scene ref
- `parent`: on a place
- `clock`: on factions and threads, as `filled/size what it counts toward`, e.g. `5/8 the vote`, with ` · danger` or ` · hidden` after it when they apply. `./gm clock` keeps it. One clock per card.
- `armor_used`: on a PC, the actions whose special armor is spent until her next breather. `./gm resist` and `./gm breather` keep it.
- `holder`: on an item, the id of whoever has it (when someone holds it, leave `where` empty)
- `about`: on a fact, the ids it concerns
- `updated`: the last session that touched the card

**Romance.** `romance: yes` in `campaign.md` front matter turns on the romance kit for a game with sex or romance in it (missing means `no`). With it on, `./gm new npc` gives the card an **In bed** section, and session zero asks the romance questions in `procedures/new_game.md`.

**In bed.** Behind the screen, for someone the PC might end up in bed with: one line each for Vibe (their energy in bed, leaning on their casting), Into (what they like and want, including any dynamic from her list), Off (what turns them off or shuts them down), Underneath (what they want from it and would never say) and With the PC (how all that meets the PC in particular). Their tastes, never a script of what happens. `./gm prep` and `./gm card` hold it back unless you add `--intimate`, so it doesn't tint scenes that aren't sexual. Older cards kept these as GM-notes bullets starting "In bed" or "Kink-coded"; those are held back the same way.

**Casting.** When the player casts an actor for someone, it goes in GM notes as her word ("The player casts her as …: that energy and type, with her own face"), so prep shows it at the top of that person's block in every scene. It's for type and vibe, never a lookalike; write the Look so the casting comes through.

**Action set.** Set `action_set` in `campaign.md` before making the PC; `./gm new pc` copies it onto the card and writes that set's twelve actions. `./gm roll` reads the ratings from the PC card.

**Harm.** A PC's injuries that still bite live in her card's Harm section, one bullet each: `- 2 · gash across the left forearm; can't grip hard` (1 lesser, 2 moderate, 3 severe). `./gm harm` keeps it. Body holds what's lasting but no longer bites.

**Tiers.** Principal: the handful who carry the story. Recurring: people who come back. Minor: everyone else with a card. An NPC not seen for five or more sessions goes `status: dormant` at the next compact. They go back to `active` when they return.

**Never delete a card.** The dead stay dead with `status: dead`, and people who leave go `gone`. `./gm audit` treats a deleted card as an error.

## Knowledge: who knows what

What people know lives in **facts**, and only there. That's what makes it checkable. Each fact lists its knowers:

```markdown
## Known by
- nova-vance: she is the masked vigilante (S0)
- kit-marrow: saw her unmask in the alley behind the Lantern (S3.2)
- the-harbor-guild: their informant sold them the photo (S5.4)
- group:the night-shift dockhands: saw the mask come off (S3.2)

## Suspected by
- bo-chen: the matching bruise on her jaw (S4.1)
```

Each line is `id: how they learned it (scene ref)`. A knower is:
- a PC, NPC or faction id
- `public`
- `group:<name>`, for a group with no card

`./gm learn <fact> <who> "how (S7.3)"` and `./gm suspect ...` add these lines for you, and refuse to guess at a name.

The fact's scope says who knows it by default:

| Scope | Who knows it |
|---|---|
| `public` | Everyone |
| `secret` | Only the listed knowers |
| `gm` | The GM's truth: nobody in the world knows it unless listed |

- **Only `public` is common knowledge.** A misspelled or unknown scope is treated as `secret` until `./gm validate`'s error about it is fixed.
- **A `gm` fact nobody knows** appears in `./gm prep`'s GM-only section when it's about someone or somewhere in the scene. It isn't listed as anyone's blind spot, since no one could act on it.
- **A `gm` fact that later gets knowers** is treated exactly like a secret for them.

**Factions.** A faction as a knower means the institution knows: its records, its leadership. Individual members know only if they're listed themselves. `./gm prep` flags "their faction knows" so you can decide whether this person heard.

An NPC reacts to something only if one of these is true:
- they're a knower of the fact
- the PC said it aloud where they could hear and were paying attention
- they can see or hear it right now

`./gm knows <id>` and `./gm prep` do the lookup.

When someone learns something in play, add them to the fact. Never remove a knower. If it turns out they don't know, that's a retcon: fix it and record it in the session chronicle's Rulings.

## Scene references

`S7.3` is session 7, scene 3, as numbered in `history/sessions/S07.md`. `S0` means backstory or setup. Every Known-by line, voice line and History line carries one. In-fiction days appear in scene headers, not in refs.

## What changes how

| Kind of text | Rule |
|---|---|
| Card sections like Now, Look, Character, Wants, Toward the PC, Dossier, Body, Mind, Resources, Layout, Current move | **Current truth.** Rewrite them at save so they say what's true now. Fold corrections in; never leave the old version sitting on top. |
| Known by, Suspected by, Special abilities, History | **Add only.** New lines go on the end. Removing one is a retcon: allowed when the player rules it, and recorded in the session chronicle. |
| Voice | **Add only, except at compact.** `OOC: compact` may trim a card to its best six to eight lines, and notes the trim in History. Everything trimmed stays findable in the transcripts. |
| Front matter (`where`, `status`, `clock`, `holder`, `last_seen`) | Replace with the current value. |
| `now.md` | Current truth, kept current during play with `./gm scene` and `./gm clock` (its Clocks section: `- 1/4 The alarm · danger`), and rewritten at save. |
| `canon/names.md` | Add only. `./gm log name "..."` adds a name the moment it's used. |
| Everything in `history/` | **Append-only.** Never edit a session file, transcript or log after its session is saved. Adding to one, like filling a transcript gap, is fine. |
| `boot.md` | Generated. Rebuild with `./gm boot --build`; the save does it for you. |

`./gm audit` checks all of this against the last save before anything is committed.

## Writing cards well

- Write plainly enough that a fresh GM understands every line cold. No private shorthand, no "as before", no "see above".
- Be specific: not "wounded" but "gash across the left shoulder; can't lift the arm above chest height".
- Keep cards short. A principal NPC's card should fit on a screen or two. Detail that's only history belongs in the session chronicle, where `./gm recall` will find it.
- Voice lines are verbatim, with a scene ref. Prep shows a spread across the character's history, not only the newest lines, so their range survives a long arc.
- A ruling about one character names them in its first words ("Keep Ettore authentic: ..."). `./gm prep` and `./gm card` show every such ruling from campaign.md, and GM-notes lines that record the player's word, at the top of that person's block.
- One fact per secret. If two people know different halves, that's two facts.
