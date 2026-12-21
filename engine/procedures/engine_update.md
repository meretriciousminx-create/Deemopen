# Keeping a game's engine current

Deembase holds the master copy of everything generic:
- `engine/`
- `README.md`, `CLAUDE.md` and the `gm` launcher
- `.github/`, `.gitignore` and `.gitattributes`

Each game repo has its own copy of these, and **never edits it**. A game's own files live only in `game/`.

## Update a game to the latest engine

Do this between sessions, from the game repo's root.

1. **Attach Deembase** so this session can read it: `add_repo` for `meretriciousminx-create/Deembase` with read access. It's private, so without this the fetch fails.
2. **Run** `./gm engine-update`, then `./gm push`.
   - It copies Deembase's engine files over the game's copy, removes engine files Deembase no longer has, commits, and shows the version change and the changelog. It also says whether `engine/project_instructions.md` changed, and if it did, prints the new version in a code fence, ready to copy.
   - It never touches `game/`.
   - It refuses if the game's engine files were edited here, committed or not: that is, if they don't match any version of Deembase. It lists the files. Engine changes belong in Deembase, so move the change there first. A change that was reverted doesn't count. `--force` overwrites the edits.
3. **Give the player the new project instructions** whenever the update says they changed. Put the whole fenced block it printed into your final message, exactly as printed (the fence included, so the app gives her a copy button), with one line saying to paste it into this game's Claude project instructions in place of the old ones. Never summarize, tidy or retype it from memory. If the update says they didn't change, say so in a line. `./gm engine-update --instructions` prints the current ones the same way without changing anything, for when she asks for them.

## Improve the engine

Make the change in Deembase, never in a game.

1. Attach Deembase (`add_repo meretriciousminx-create/Deembase`, push access) and clone it.
2. Edit, then run the tests: `python3 -m unittest discover -s engine/tests`.
3. Bump `engine/VERSION` and add a line to `engine/CHANGELOG.md`.
4. Commit and push.
5. Update each game as above.

Deembase's own `game/` folder is the blank template. Leave it blank.
