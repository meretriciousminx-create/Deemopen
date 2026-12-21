"""End-to-end tests for engine/tools/gm.py.

Each test builds a throwaway game repo (a copy of engine/ plus a blank game/) with a
local bare repo standing in for GitHub, then drives ./gm the way a GM would.
Run: python3 -m unittest discover -s engine/tests -v
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def sh(cwd, *cmd, check=True):
    r = subprocess.run(list(cmd), cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise AssertionError(f"{' '.join(cmd)} failed:\n{r.stdout}\n{r.stderr}")
    return r


def blank_game(dest: Path):
    """A fresh game/ built from the templates, whatever state the real repo's game/ is in."""
    t = REPO / "engine" / "templates"
    for sub in ("canon/pcs", "canon/cast", "canon/facts", "canon/places", "canon/factions", "canon/threads",
                "canon/items", "canon/documents", "canon/world", "gm", "history/sessions", "history/logs",
                "history/transcripts", "history/scrapped"):
        (dest / sub).mkdir(parents=True, exist_ok=True)
        (dest / sub / ".gitkeep").write_text("")
    shutil.copy(t / "campaign.md", dest / "campaign.md")
    shutil.copy(t / "now.md", dest / "now.md")
    shutil.copy(t / "arc.md", dest / "gm" / "arc.md")
    shutil.copy(t / "index.md", dest / "history" / "index.md")
    shutil.copy(t / "names.md", dest / "canon" / "names.md")


def jsonl(path: Path, records):
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n")


def ts(sec):
    """A timestamp that's always later than any session start."""
    return f"2999-01-01T00:{sec // 60:02d}:{sec % 60:02d}.000Z"


class GameRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="deem-test-"))
        self.root = self.tmp / "game-repo"
        self.root.mkdir()
        shutil.copytree(REPO / "engine", self.root / "engine", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(REPO / "gm", self.root / "gm")
        blank_game(self.root / "game")
        self.remote = self.tmp / "remote.git"
        sh(self.tmp, "git", "init", "-q", "--bare", "-b", "main", str(self.remote))
        self.git_init(self.root)
        sh(self.root, "git", "remote", "add", "origin", str(self.remote))
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "blank game")
        sh(self.root, "git", "push", "-q", "origin", "main")
        self.env = dict(os.environ, DEEM_TRANSCRIPT_JSONL=str(self.tmp / "no-such.jsonl"),
                        DEEM_AUTO_CHECKPOINT_MINUTES="off", DEEM_BACKGROUND_PUSH="off")
        self.env.pop("DEEM_TURN_BUFFER", None)
        self.env.pop("DEEM_ROOT", None)
        self.env.pop("DEEM_TEST_DICE", None)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # -- helpers
    @staticmethod
    def git_init(where):
        sh(where, "git", "init", "-q", "-b", "main")
        sh(where, "git", "config", "user.name", "Test GM")
        sh(where, "git", "config", "user.email", "gm@example.invalid")

    def gm(self, *args, code=0, root=None, input=None):
        root = root or self.root
        r = subprocess.run([sys.executable, str(root / "engine" / "tools" / "gm.py"), *args],
                           cwd=root, env=self.env, capture_output=True, text=True, input=input,
                           stdin=subprocess.DEVNULL if input is None else None)
        if code is not None and r.returncode != code:
            raise AssertionError(f"./gm {' '.join(args)} exited {r.returncode}, wanted {code}:\n{r.stdout}\n{r.stderr}")
        return r.stdout + r.stderr

    def path(self, rel):
        return self.root / rel

    def edit(self, rel, old, new, root=None):
        p = (root or self.root) / rel
        text = p.read_text()
        self.assertIn(old, text, f"{rel} doesn't contain {old!r}")
        p.write_text(text.replace(old, new, 1))

    def set_up_game(self):
        self.gm("new", "pc", "Nova Vance")
        self.edit("game/canon/pcs/nova-vance.md", "Survey 0", "Survey 2")
        self.edit("game/canon/pcs/nova-vance.md", "Sway 0", "Sway 3")
        self.edit("game/campaign.md", "title:\n", "title: Test Game\n")
        self.edit("game/campaign.md", "pcs: []", "pcs: [nova-vance]")
        self.gm("new", "place", "The Lantern Bar")
        self.gm("save", "--setup", "Session zero")

    def play_and_save_session(self, title="One"):
        self.gm("session", "start")
        self.gm("new", "session")
        n = self.path("game/now.md").read_text().split("session: ")[1].split("\n")[0]
        self.edit(f"game/history/sessions/S{int(n):02d}.md", "title:\n", f"title: {title}\n")
        self.gm("save", f"S{n}: {title}")

    def clone(self, name, *flags):
        dest = self.tmp / name
        sh(self.tmp, "git", "clone", "-q", *flags, str(self.remote) if "--depth" not in flags
           else f"file://{self.remote}", str(dest))
        sh(dest, "git", "config", "user.name", "Other")
        sh(dest, "git", "config", "user.email", "o@example.invalid")
        return dest

    # -- setup and session zero
    def test_blank_game_is_valid(self):
        self.assertIn("0 error(s)", self.gm("validate"))
        self.assertIn("This game is blank", self.gm("prep"))
        out = self.gm("save", "S1: nope", code=1)
        self.assertIn("session zero", out)

    def test_session_zero(self):
        out = self.gm("session", "start")
        self.assertIn("Session zero started", out)
        self.assertTrue(self.path("game/history/logs/S00.md").exists())
        self.gm("log", "note", "we talked about the premise")
        self.gm("new", "pc", "Nova Vance")
        self.edit("game/campaign.md", "title:\n", "title: Test Game\n")
        self.edit("game/campaign.md", "pcs: []", "pcs: [nova-vance]")
        out = self.gm("save", "S0: nope", code=1)
        self.assertIn("--setup", out)
        self.gm("save", "--setup", "Session zero")
        now = self.path("game/now.md").read_text()
        self.assertIn("status: saved", now)
        self.assertIn("session: 0", now)
        self.assertIn("status: active", self.path("game/campaign.md").read_text())
        self.gm("session", "start")
        self.assertTrue(self.path("game/history/logs/S01.md").exists())
        out = self.gm("save", "--setup", "again", code=1)
        self.assertIn("past it", out)

    def test_setup_save(self):
        self.set_up_game()
        self.assertIn("status: saved", self.path("game/now.md").read_text())
        self.assertIn("save: 1", self.path("game/now.md").read_text())
        self.assertIn("status: active", self.path("game/campaign.md").read_text())
        self.assertIn("save-0001", sh(self.root, "git", "tag").stdout.split())
        self.assertIn("save-0001", sh(self.tmp, "git", "--git-dir", str(self.remote), "tag").stdout.split())
        self.assertIn("| S00 |", self.path("game/history/index.md").read_text())
        boot = self.path("game/boot.md").read_text()
        self.assertIn("Test Game", boot)
        self.assertIn("Survey 2", boot)

    def test_scum_game_gets_scum_actions(self):
        self.edit("game/campaign.md", "action_set: blades", "action_set: scum")
        self.gm("new", "pc", "Rook Ashby")
        card = self.path("game/canon/pcs/rook-ashby.md").read_text()
        self.assertIn("action_set: scum", card)
        self.assertIn("Helm 0", card)
        self.assertNotIn("Hunt 0", card)
        self.assertIn("Skulk 0", card)
        self.assertNotIn("Finesse 0", card)
        self.assertIn("[HELM (0)", self.gm("roll", "helm", "--pos", "risky", "--eff", "standard", "--stakes", "x"))
        self.assertNotIn("✗", self.gm("validate"))
        # A card written before 0.12.1 still says Finesse: validate names the rename.
        self.edit("game/canon/pcs/rook-ashby.md", "Skulk 0", "Finesse 0")
        self.assertIn("Rename Finesse to Skulk", self.gm("validate", code=1))

    # -- lookups
    def test_names(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("new", "npc", "Kit Marrow")
        out = self.gm("name", "Anne Merrow", code=3)
        self.assertIn("merrow", out)
        self.assertIn("marrow", out)
        out = self.gm("name", "Dr. Kit Oyelaran", code=2)
        self.assertIn("'kit' is already used", out)
        self.gm("name", "Tomas Reyes")
        out = self.gm("new", "npc", "Kit Oyelaran", code=1)
        self.assertIn("Name collision", out)
        self.gm("new", "npc", "Kit Oyelaran", "--force")
        with self.path("game/canon/names.md").open("a") as fh:
            fh.write("- Mr. Sanders (S1.1, a teacher nobody has met)\n")
        self.gm("name", "Rhea Sanders", code=2)
        # a name used in passing is burned the moment it's logged
        self.gm("log", "name", "Fergus Doyle, the ferryman")
        self.gm("name", "Fergus Byrne", code=2)
        self.gm("name", "Tomas Ferryman")  # only the name is burned, not the description
        # apostrophes and accents
        self.gm("new", "npc", "Siobhán O'Brien")
        self.assertTrue(self.path("game/canon/cast/siobhan-obrien.md").exists())
        self.gm("name", "Liam OBrien", code=2)

    def test_knowledge_prep_and_hazards(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("new", "npc", "Kit Marrow", "--set", "tier=principal")
        self.gm("new", "npc", "Bo Chen")
        self.gm("new", "fact", "Nova is the masked vigilante", "--id", "nova-is-the-mask", "--set", "about=[nova-vance]")
        self.gm("learn", "nova-is-the-mask", "nova-vance", "she is (S0)")
        self.gm("learn", "nova-is-the-mask", "Kit Marrow", "saw her unmask in the alley (S1.1)")
        self.gm("suspect", "nova-is-the-mask", "bo-chen", "the matching bruise (S1.2)")
        self.assertIn("Nova is the masked vigilante", self.gm("knows", "kit-marrow"))
        out = self.gm("knows", "nova-is-the-mask")
        self.assertIn("Kit Marrow", out)
        self.assertIn("saw her unmask", out)
        self.gm("new", "npc", "Dee Okonkwo")
        out = self.gm("prep", "kit", "bo-chen", "dee-okonkwo", "@lantern")
        self.assertIn("HAZARDS", out)
        self.assertRegex(out, r"Nova is the masked vigilante.*NOT by Dee Okonkwo")
        self.assertNotRegex(out, r"NOT by [^\n]*Bo Chen")
        self.assertIn("The Lantern Bar", out)
        self.assertIn("Doesn't know:", out)
        self.assertIn("canon is silent", self.gm("prep", "Nobody Here"))
        # a bare name means the person, even when a fact's title shares the word
        self.gm("new", "fact", "Kit keeps a second ledger", "--id", "kit-ledger")
        self.assertIn("▸ Kit Marrow (kit-marrow)", self.gm("card", "kit"))
        # a place's GM-only truths and secrets show up in prep; boot uses names, not ids
        self.gm("new", "fact", "The bar has a tunnel", "--id", "bar-tunnel", "--set", "scope=gm",
                "--set", "about=[the-lantern-bar]")
        self.gm("new", "fact", "The till is short", "--id", "till-short", "--set", "about=[the-lantern-bar]")
        self.gm("learn", "till-short", "kit-marrow", "counted it (S1.2)")
        out = self.gm("prep", "kit", "@lantern")
        self.assertIn("The bar has a tunnel", out)
        self.assertIn("Secret here: The till is short [till-short] — known by Kit Marrow", out)
        self.gm("set", "kit-marrow", "where=the-lantern-bar")
        self.gm("boot", "--build")
        self.assertIn("at The Lantern Bar", self.path("game/boot.md").read_text())
        # a gm-scope fact with a listed knower is a hazard like any secret
        self.gm("learn", "bar-tunnel", "kit-marrow", "found it (S1.3)")
        out = self.gm("prep", "kit", "dee", "@lantern")
        self.assertRegex(out, r"The bar has a tunnel.*NOT by Dee Okonkwo")
        self.assertIn("known only by Kit Marrow", out)
        # malformed and unknown knowers are caught
        self.gm("add", "nova-is-the-mask", "Known by", "Kit Marow: typo (S1.3)")
        self.assertIn("can't read", self.gm("validate", code=1))
        self.edit("game/canon/facts/nova-is-the-mask.md", "- Kit Marow: typo (S1.3)", "- kit-marow: typo (S1.3)")
        self.assertIn("did you mean kit-marrow", self.gm("validate", code=1))

    def test_prep_items_people_factions_and_two_pcs(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("new", "npc", "Kit Marrow", "--set", "where=the-lantern-bar")
        self.gm("new", "npc", "Bo Chen")
        self.gm("new", "item", "Brass key", "--set", "where=the-lantern-bar")
        self.gm("new", "faction", "The Harbor Guild")
        self.gm("add", "the-harbor-guild", "People", "bo-chen: dock warden")
        self.gm("new", "fact", "The audit is rigged", "--id", "rigged")
        self.gm("learn", "rigged", "the-harbor-guild", "they rigged it (S0)")
        self.gm("learn", "rigged", "nova-vance", "overheard it (S0)")
        out = self.gm("prep", "bo", "@lantern")
        self.assertIn("Items here: Brass key", out)
        self.assertIn("Kit Marrow [kit-marrow]", out)
        self.assertIn("their faction knows: The Harbor Guild", out)
        self.assertIn("Member of: The Harbor Guild", out)
        # a second PC isn't assumed present when now.md names who's there
        self.gm("new", "pc", "Dara Quinn")
        self.gm("scene", "--present", "nova-vance,bo-chen", "--place", "the-lantern-bar")
        self.gm("learn", "rigged", "dara-quinn", "heard it at home (S0)")
        out = self.gm("prep")
        self.assertNotIn("Dara Quinn", out)

    def test_prep_shows_character(self):
        self.set_up_game()
        self.gm("new", "npc", "Kit Marrow")
        self.edit("game/canon/cast/kit-marrow.md", "## Character\n", "## Character\nTurns a mug a quarter turn when she's lying.\n")
        self.assertNotIn("unknown section", self.gm("validate"))
        out = self.gm("prep", "kit")
        self.assertIn("Character:", out)
        self.assertIn("quarter turn", out)

    def test_prep_leads_with_the_person_and_her_word_on_them(self):
        """People were written from their goals, their newest register and what she wanted, and her rulings
        about them sat in campaign.md where prep never showed them. Prep now leads with her word on each person,
        then Character, Look and a spread of their Voice; what's happening to them comes after."""
        self.set_up_game()
        self.gm("new", "npc", "Ettore Rocca")
        self.gm("new", "npc", "Teo Marsh")
        card = "game/canon/cast/ettore-rocca.md"
        self.edit(card, "## Character\n", "## Character\nA gambler who holds grudges with a smile.\n")
        self.edit(card, "## Now\n", "## Now\nRecap: the vault, the bridge, the race.\n")
        self.edit(card, "## Voice\n", "## Voice\nEasy and teasing.\n"
                  + "".join(f'- "Line {i:02d}." (S{i}.1)\n' for i in range(1, 13)))
        self.edit(card, "## GM notes\n", "## GM notes\n- Rough, never mushy (player ruling, S3.2).\n- Keeps a revolver.\n")
        self.edit("game/campaign.md", "## Rulings\n", "## Rulings\n"
                  "- Keep Ettore authentic, never a generic dom (S1.22).\n"
                  "- People: Rocca never says sorry outright (S2.1).\n"
                  "- The race runs north along the river past three old towns, and Ettore's crew follows (S0).\n"
                  "- Teo is Teo, not 'the donkey' (S2.7).\n"
                  "- Characters act like people, not tropes; keep everyone authentic (S0).\n")
        self.edit("game/campaign.md", "## Vetoes\n", "## Vetoes\n- Don't drift Ettore toward a saintly lover (S3.4).\n")
        out = self.gm("prep", "ettore")
        block = out.split("▸ Ettore Rocca", 1)[1]
        word = block.split("WHO THEY ARE", 1)[0]
        self.assertIn("Her word on Ettore Rocca", word)
        self.assertIn("Keep Ettore authentic, never a generic dom", word)
        self.assertIn("People: Rocca never says sorry", word)  # by surname, after a short label
        self.assertIn("Veto: Don't drift Ettore toward a saintly lover", word)
        self.assertIn("Rough, never mushy (player ruling, S3.2)", word)  # her word, lifted from the GM notes
        self.assertNotIn("The race runs north", out)  # a passing mention isn't a ruling about him
        self.assertNotIn("Teo is Teo", out)  # about someone who isn't here
        self.assertEqual(out.count("Rough, never mushy"), 1)  # lifted, not repeated in GM notes
        self.assertIn("Keeps a revolver", block)
        # general rulings about people come once, above the cast
        self.assertIn("Her word on people in this game:\n  - Characters act like people, not tropes", out)
        # the person first, the situation after
        self.assertLess(block.index("Character:"), block.index("Now:"))
        self.assertLess(block.index("Voice:"), block.index("Now:"))
        self.assertIn("WHAT'S HAPPENING TO THEM", block)
        # voice: a spread from first to last, not only the newest
        self.assertIn('"Line 01."', block)
        self.assertIn('"Line 12."', block)
        self.assertNotIn('"Line 02."', block)
        self.assertIn("a spread across their history; +4 more", block)
        # ./gm card leads the same way, with every voice line in order
        out = self.gm("card", "ettore")
        self.assertLess(out.index("Her word on Ettore Rocca"), out.index("Character:"))
        self.assertLess(out.index('"Line 02."'), out.index('"Line 03."'))
        self.assertNotIn("more: ./gm card", out)
        self.assertIn("0 error(s)", self.gm("validate"))

    def test_in_bed_notes_held_back_until_intimate(self):
        """A romance game keeps each person's In bed notes on their card. Shown in every scene, they tinted
        people toward sex they weren't having, so prep and card hold them back until --intimate."""
        self.set_up_game()
        self.gm("new", "npc", "Teo Marsh")  # romance is off by default: no In bed section
        self.assertNotIn("## In bed", self.path("game/canon/cast/teo-marsh.md").read_text())
        self.edit("game/campaign.md", "romance: no\n", "romance: yes\n")
        self.gm("new", "npc", "Ettore Rocca")
        card = "game/canon/cast/ettore-rocca.md"
        self.assertIn("## In bed", self.path(card).read_text())
        self.edit(card, "## In bed\n", "## In bed\n- Vibe: lazy heat, all patience.\n")
        self.edit(card, "## GM notes\n", "## GM notes\n- Kink-coded per the player's list: praise.\n"
                  "- In bed (older cards kept it here): likes the lamps on.\n- Keeps a revolver.\n")
        out = self.gm("prep", "ettore")
        for held in ("lazy heat", "praise", "lamps on"):
            self.assertNotIn(held, out)
        self.assertIn("Keeps a revolver", out)
        self.assertIn("In bed notes held back for Ettore Rocca", out)
        out = self.gm("prep", "ettore", "--intimate")
        bed = out.split("IN BED", 1)[1]
        for shown in ("lazy heat", "Kink-coded per the player's list: praise", "lamps on"):
            self.assertIn(shown, bed)
        self.assertEqual(out.count("praise"), 1)  # not also in her word or the GM notes
        self.assertNotIn("held back", out)
        out = self.gm("card", "ettore")
        self.assertNotIn("lazy heat", out)
        self.assertIn("./gm card ettore-rocca --intimate", out)
        self.assertIn("lazy heat", self.gm("card", "ettore", "--intimate"))
        out = self.gm("validate")
        self.assertIn("0 error(s)", out)
        self.assertNotIn("unknown section", out)
        self.edit("game/campaign.md", "romance: yes\n", "romance: maybe\n")
        self.assertIn("romance should be yes or no", self.gm("validate"))

    def test_dice(self):
        self.set_up_game()
        out = self.gm("roll", "survey", "--pos", "desperate", "--eff", "great", "--stakes", "the guard sees")
        self.assertIn("[SURVEY (2) | Desperate | Great]", out)
        self.assertIn("At stake: the guard sees", out)
        self.assertRegex(out, r"2d6: \[\d, \d\] → \d")
        self.assertIn("2d6 (take lowest)", self.gm("roll", "hunt", "--pos", "risky", "--eff", "standard", "--stakes", "x"))
        out = self.gm("roll", "sway", "--bonus", "1", "--pos", "risky", "--eff", "standard", "--stakes", "x")
        self.assertIn("[SWAY (3) +1d", out)
        self.assertRegex(out, r"4d6: \[\d, \d, \d, \d\]")
        self.gm("roll", "helm", code=1)
        self.gm("roll", "3", "--fortune")

    def test_rolls_are_judged_every_time(self):
        self.set_up_game()
        out = self.gm("roll", "sway", code=1)
        self.assertIn("Missing --pos, --eff, --stakes", out)
        self.assertIn("Zero effect: don't roll", self.gm("roll", "sway", "--pos", "risky", "--eff", "zero",
                                                         "--stakes", "x", code=1))
        self.env["DEEM_TEST_DICE"] = "5,2,1"
        out = self.gm("roll", "sway", "--pos", "desperate", "--eff", "standard", "--stakes", "he calls the guard")
        self.assertIn("→ 5 → **SUCCESS WITH CONSEQUENCE**", out)
        self.assertIn("GM (not for the page): It works, with a serious consequence", out)
        self.env["DEEM_TEST_DICE"] = "1,2,3"
        self.assertIn("she's unhurt", self.gm("roll", "sway", "--pos", "controlled", "--eff", "great", "--stakes", "x"))
        self.env["DEEM_TEST_DICE"] = "6,6,1"
        self.assertIn("increased effect and no cost", self.gm("roll", "sway", "--pos", "risky", "--eff", "limited",
                                                              "--stakes", "x"))
        self.env.pop("DEEM_TEST_DICE")
        self.assertNotIn("GM (not for the page)", self.gm("roll", "2", "--fortune"))

    def test_clocks(self):
        self.set_up_game()
        self.gm("new", "thread", "The vote")
        self.gm("new", "faction", "The Watch")
        self.gm("session", "start")
        self.assertIn("No clocks", self.gm("clock"))
        out = self.gm("clock", "new", "Interior patrols", "6")
        self.assertIn("**Interior patrols: 0/6** (progress)", out)
        self.assertIn("Put it on the page", out)
        self.gm("clock", "new", "The alarm", "4", "--danger")
        self.gm("clock", "new", "The Watch's sweep", "8", "--on", "the-watch", "--hidden")
        self.assertIn("already a clock", self.gm("clock", "new", "the alarm", "4", code=1))
        now = self.path("game/now.md").read_text()
        self.assertIn("- 0/6 Interior patrols\n", now)
        self.assertIn("- 0/4 The alarm · danger\n", now)
        self.assertIn("clock: 0/8 The Watch's sweep", self.path("game/canon/factions/the-watch.md").read_text())
        # a success ticks a progress clock by effect; a failure doesn't
        self.env["DEEM_TEST_DICE"] = "4,1"
        out = self.gm("roll", "survey", "--pos", "risky", "--eff", "great", "--stakes", "x", "--clock", "interior")
        self.assertIn("**Interior patrols: 3/6** (progress)  (+3)", out)
        self.env["DEEM_TEST_DICE"] = "2,1"
        self.assertIn("No tick", self.gm("roll", "survey", "--pos", "risky", "--eff", "great", "--stakes", "x",
                                         "--clock", "interior"))
        self.env["DEEM_TEST_DICE"] = "6,6"
        out = self.gm("roll", "survey", "--pos", "risky", "--eff", "standard", "--stakes", "x", "--clock",
                      "Interior patrols")
        self.assertIn("6/6", out)  # standard 2 + critical 1
        self.assertIn("FULL: it happens now. The obstacle is beaten", out)
        # consequences tick danger clocks; a fortune roll ticks a faction's clock
        out = self.gm("clock", "tick", "The alarm", "2", "--why", "the guard heard the glass")
        self.assertIn("**The alarm: 2/4** (danger)", out)
        out = self.gm("clock", "tick", "alarm", "5")
        self.assertIn("4/4", out)
        self.assertIn("The danger arrives", out)
        self.env["DEEM_TEST_DICE"] = "5,3"
        out = self.gm("roll", "2", "--fortune", "--clock", "the-watch")
        self.assertIn("2/8", out)
        self.assertIn("behind the screen", out)
        self.env.pop("DEEM_TEST_DICE")
        self.assertIn("1/8", self.gm("clock", "tick", "The Watch's sweep", "-1"))
        log = self.path("game/history/logs/S01.md").read_text()
        self.assertIn("**CLOCK** The alarm 0/4 → 2/4 — the guard heard the glass", log)
        self.assertIn("**CLOCK** new: 0/6 Interior patrols", log)
        # prep and the boot card show them; moving on reminds you to clear scene clocks
        self.assertIn("**The alarm: 4/4** (danger)", self.gm("prep"))
        self.gm("new", "place", "The Docks")
        self.assertIn("Scene clocks still open", self.gm("scene", "--place", "the-docks"))
        self.gm("clock", "done", "Interior patrols")
        self.assertNotIn("Interior patrols", self.path("game/now.md").read_text())
        self.assertIn("The alarm 4/4 (danger)", self.gm("boot", "--build") + self.path("game/boot.md").read_text())
        # a card clock that isn't in N/M form is flagged, not guessed at
        self.gm("set", "the-vote", "clock=the vote is soon")
        self.assertIn("isn't in N/M form", self.gm("clock", "tick", "the-vote", code=1))
        self.assertIn("isn't `filled/size", self.gm("validate"))
        self.assertIn("matches more than one", self.gm("clock", "tick", "the", code=1))

    def test_harm_armor_and_breathers(self):
        self.set_up_game()
        pc = "game/canon/pcs/nova-vance.md"
        self.edit(pc, "Hunt 0", "Hunt 4")
        self.edit(pc, "Prowl 0", "Prowl 4")
        self.gm("session", "start")
        self.assertIn("unhurt", self.gm("harm"))
        self.assertIn("Give the level", self.gm("harm", "add", "a cut", code=1))
        self.assertIn("(moderate, −1d)", self.gm("harm", "add", "gash across the left forearm; can't grip hard", "2"))
        self.gm("harm", "add", "bruised ribs", "1")
        card = self.path(pc).read_text()
        self.assertIn("- 2 · gash across the left forearm; can't grip hard\n- 1 · bruised ribs", card)
        self.assertLess(card.index("## Harm"), card.index("## Mind"))
        # every roll shows her injuries, and the armor she could resist with
        self.env["DEEM_TEST_DICE"] = "4,1,1,1"
        out = self.gm("roll", "prowl", "--pos", "risky", "--eff", "standard", "--stakes", "the patrol sees her")
        self.env.pop("DEEM_TEST_DICE")
        self.assertIn("Her injuries: gash across the left forearm", out)
        self.assertIn("Apply one only if it gets in the way", out)
        self.assertIn("She can resist with special armor: Hunt. It's her call.", out)
        # armor: 4+ only, never the action rolled for the consequence, one use per breather
        self.assertIn("can't resist its own action", self.gm("resist", "prowl", "she ducks", code=1))
        self.assertIn("Sway is 3; special armor needs 4", self.gm("resist", "sway", "she talks", code=1))
        self.assertIn("Say what she resists", self.gm("resist", "hunt", code=1))
        out = self.gm("resist", "hunt", "spotted: she drops the two watchers and moves", "--steps", "3")
        self.assertIn("Anything is gone", out)
        self.assertIn("spent until her next breather", self.gm("resist", "hunt", "again", code=1))
        self.assertIn("Special armor: Prowl (ready), Hunt (spent)", self.gm("resist"))
        self.assertIn("Hunt (spent)", self.gm("prep"))
        self.assertIn("(lesser, reduced effect)", self.gm("harm", "heal", "gash", "1"))
        # a breather: armor back, lesser harm gone, moderate waits for care
        self.gm("harm", "add", "sprained ankle", "2")
        out = self.gm("breather")
        self.assertIn("Special armor ready: Hunt, Prowl", out)
        self.assertIn("Healed: bruised ribs", out)
        self.assertIn("Healed: gash across the left forearm", out)
        self.assertIn("sprained ankle (moderate, −1d): drops a level only if it got real care", out)
        self.assertIn("Prowl (ready)", self.gm("resist"))
        self.assertIn("Hunt (ready)", self.gm("resist"))
        self.gm("harm", "heal", "ankle", "--why", "Ines strapped it")
        log = self.path("game/history/logs/S01.md").read_text()
        self.assertIn("**RESIST** Nova Vance resists with Hunt (3 steps)", log)
        self.assertIn("**BREATHER** Nova Vance: armor refreshed (Hunt)", log)
        self.assertIn("**HARM** Nova Vance: sprained ankle level 2 → 1 — Ines strapped it", log)
        self.assertIn("0 error(s)", self.gm("validate"))
        self.gm("boot", "--build")
        self.assertIn("Special armor: Hunt (ready), Prowl (ready)", self.path("game/boot.md").read_text())

    def test_recall_folds_accents_and_labels_secrets(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("new", "npc", "José Álvarez")
        self.gm("add", "jose-alvarez", "Voice", "\"Nobody reads the O'Brien file.\" (S1.1)")
        self.gm("new", "fact", "José was framed", "--id", "jose-framed", "--set", "scope=gm")
        out = self.gm("recall", "jose")
        self.assertIn("jose-alvarez.md", out)
        self.assertIn("[GM-ONLY]", out)
        self.assertIn("jose-framed.md", out)
        self.assertIn("O'Brien", self.gm("recall", "obrien"))

    # -- editing guards
    def test_writes_never_guess(self):
        self.set_up_game()
        self.gm("new", "npc", "Bo Chen")
        self.gm("new", "fact", "The tunnel", "--id", "tunnel")
        before = self.path("game/canon/facts/tunnel.md").read_text()
        out = self.gm("learn", "tunnel", "Bob", "saw the trapdoor (S1.1)", code=1)
        self.assertIn("Did you mean: Bo Chen (bo-chen)?", out)
        self.assertEqual(before, self.path("game/canon/facts/tunnel.md").read_text())
        self.gm("set", "Bom", "status=gone", code=1)
        out = self.gm("add", "bo-chen", "Vioce", "\"hi\" (S1.1)", code=1)
        self.assertIn("did you mean 'voice'", out)
        out = self.gm("add", "bo-chen", "Known by", "tunnel (S1.1)", code=1)
        self.assertIn("lives in facts", out)
        out = self.gm("set", "bo-chen", "teir=minor", code=1)
        self.assertIn("did you mean 'tier'", out)
        self.gm("set", "bo-chen", "tier=legendary", code=1)

    def test_malformed_files_are_reported_not_fatal(self):
        self.set_up_game()
        self.gm("new", "npc", "Bo Chen")
        self.edit("game/canon/cast/bo-chen.md", "status: active", "status: [active]")
        out = self.gm("validate", code=1)
        self.assertIn("status '[active]' isn't one of", out)
        self.assertNotIn("Traceback", out)
        self.edit("game/canon/cast/bo-chen.md", "status: [active]", "status: active")
        self.edit("game/canon/cast/bo-chen.md", "tier: recurring", "tier recurring")
        out = self.gm("validate", code=1)
        self.assertIn("has no colon", out)
        self.assertIn("▸ Bo Chen (bo-chen)", self.gm("card", "bo"))  # the card still loads
        # a BOM and Windows line endings are fine
        p = self.path("game/canon/cast/bo-chen.md")
        p.write_bytes(b"\xef\xbb\xbf" + p.read_text().replace("tier recurring", "tier: recurring").replace("\n", "\r\n").encode())
        self.assertNotIn("✗", self.gm("validate"))
        self.assertNotIn("Traceback", self.gm("status"))

    # -- sessions, saves and the audit
    def test_full_session_save_and_audit(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("scene", "--day", "1", "--time", "night", "--place", "lantern", "Kit is waiting")
        self.gm("log", "quote", 'Kit: "You owe me a window."')
        self.gm("new", "npc", "Kit Marrow", "--set", "tier=principal", "--set", "where=the-lantern-bar")
        self.gm("add", "kit-marrow", "Voice", '"You owe me a window." (S1.1)')
        self.gm("add", "nova-vance", "Gear/Carrying", "a borrowed lighter (S1.1)")
        self.assertRegex(self.path("game/canon/pcs/nova-vance.md").read_text(),
                         r"### Carrying\n(?:<!--.*-->\n)?- a borrowed lighter \(S1\.1\)\n### Stored")
        self.gm("roll", "sway", "--pos", "risky", "--eff", "standard", "--stakes", "x")
        log = self.path("game/history/logs/S01.md").read_text()
        self.assertIn("**SCENE** Day 1 · night · The Lantern Bar", log)
        self.assertIn("**ROLL**", log)
        self.assertIn("place: the-lantern-bar", self.path("game/now.md").read_text())
        self.assertIn("Write the session chronicle first", self.gm("save", "S1: test", code=1))
        self.gm("new", "session")
        sess = self.path("game/history/sessions/S01.md")
        sess.write_text(sess.read_text().replace("title:\n", "title: The window\n")
                        .replace("## Scenes\n", "## Scenes\n### S1.1 — Day 1 · night · The Lantern Bar\n- Kit is owed a window.\n"))
        # a bad scene ref in this session is caught before the save, not after
        self.gm("add", "kit-marrow", "History", "S1.7: never happened")
        self.assertIn("S1.7 doesn't match", self.gm("validate"))
        self.edit("game/canon/cast/kit-marrow.md", "- S1.7: never happened\n", "")
        self.gm("checkpoint", "mid-session")
        out = self.gm("save", "S1: The window", "--trailer", "Co-Authored-By: Test <t@example.invalid>")
        self.assertIn("Saved save-0002", out)
        self.assertIn("Co-Authored-By: Test", sh(self.root, "git", "log", "-1", "--format=%B").stdout)
        self.assertIn("| S01 |", self.path("game/history/index.md").read_text())
        boot = self.path("game/boot.md").read_text()
        self.assertIn("Kit Marrow", boot)
        self.assertIn("The window", boot)
        # saving again with nothing changed does nothing
        self.assertIn("Nothing changed", self.gm("save", "again", "--edit"))
        self.assertIn("save: 2", self.path("game/now.md").read_text())
        # history is append-only
        self.edit("game/history/sessions/S01.md", "- Kit is owed a window.", "- Kit is owed two windows.")
        self.assertIn("history rewritten", self.gm("audit", code=1))
        sh(self.root, "git", "checkout", "--", "game/history/sessions/S01.md")
        with self.path("game/history/sessions/S01.md").open("a") as fh:
            fh.write("\n- (added later) Kit also kept the glass.\n")
        self.gm("audit")
        sh(self.root, "git", "checkout", "--", "game/history/sessions/S01.md")
        # removing a voice line is a warning; deleting a card is an error
        self.edit("game/canon/cast/kit-marrow.md", '- "You owe me a window." (S1.1)\n', "")
        self.assertIn("removed from Voice", self.gm("audit"))
        sh(self.root, "git", "checkout", "--", "game/canon/cast/kit-marrow.md")
        self.path("game/canon/cast/kit-marrow.md").unlink()
        self.assertIn("card deleted", self.gm("audit", code=1))
        sh(self.root, "git", "checkout", "--", "game/canon/cast/kit-marrow.md")

    def test_scene_updates_now_and_resume_shows_it(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("new", "npc", "Kit Marrow")
        out = self.gm("scene", "--day", "3", "--date", "Tuesday, June 16", "--time", "dusk", "--place", "The Lantern Bar",
                      "--present", "kit, nova-vance", "--pc-now", "Soaked coat, lighter in her fist.", "Kit arrives")
        self.assertIn("Day 3 · Tuesday, June 16 · dusk · The Lantern Bar — Kit Marrow, Nova Vance — Kit arrives", out)
        now = self.path("game/now.md").read_text()
        self.assertIn("present: [kit-marrow, nova-vance]", now)
        self.assertIn("Soaked coat, lighter in her fist.", now)
        self.assertIn("<!--", now.split("## PC right now")[1].split("##")[0])  # guidance comment kept
        out = self.gm("resume")
        self.assertIn("Soaked coat", out)
        self.assertIn("No detective NPCs", out)  # the player's standing rules come back after compression
        self.assertIn("Kit arrives", out)
        self.assertIn("Kit Marrow", self.gm("prep"))

    def test_stored_trailers_and_auto_checkpoint(self):
        self.set_up_game()
        self.gm("session", "start", "--trailer", "Claude-Session: https://example.invalid/s/1")
        self.env["DEEM_AUTO_CHECKPOINT_MINUTES"] = "0"
        self.gm("log", "note", "something worth keeping")
        subject = sh(self.root, "git", "log", "-1", "--format=%s").stdout.strip()
        self.assertEqual(subject, "checkpoint S1: auto")
        body = sh(self.root, "git", "log", "-1", "--format=%B").stdout
        self.assertIn("Claude-Session: https://example.invalid/s/1", body)
        self.assertIn("checkpoint S1: auto", sh(self.tmp, "git", "--git-dir", str(self.remote), "log", "-1",
                                                "--format=%s", "main").stdout)

    def test_discard_session(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("new", "npc", "Temp Person")
        self.gm("log", "note", "this session will be scrapped")
        self.gm("checkpoint", "wip")
        self.assertIn("--yes", self.gm("session", "discard", code=1))
        self.gm("session", "discard", "--yes")
        self.assertFalse(self.path("game/canon/cast/temp-person.md").exists())
        now = self.path("game/now.md").read_text()
        self.assertIn("status: saved", now)
        self.assertIn("session: 0", now)
        scrapped = list(self.path("game/history/scrapped").glob("S01-discarded-*"))
        self.assertTrue(any("scrapped" in p.read_text() for p in scrapped))
        self.gm("session", "start")
        self.assertTrue(self.path("game/history/logs/S01.md").exists())
        self.gm("validate")

    def test_clone_without_tags_never_discards_to_blank(self):
        self.set_up_game()
        self.play_and_save_session()
        for flags in (("--no-tags",), ("--depth", "1")):
            other = self.clone("other-" + flags[0].strip("-"), *flags)
            self.assertIn("last save save-0002", self.gm("status", root=other))
            self.gm("session", "start", root=other)
            self.gm("new", "npc", "Temp Person", root=other)
            self.gm("session", "discard", "--yes", "--no-push", root=other)
            self.assertIn("title: Test Game", (other / "game/campaign.md").read_text())
            now = (other / "game/now.md").read_text()
            self.assertIn("save: 2", now)
            self.assertIn("status: saved", now)
            self.assertFalse((other / "game/canon/cast/temp-person.md").exists())
            self.assertTrue((other / "game/history/sessions/S01.md").exists())

    def test_discard_checks_github_first(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("new", "npc", "Temp Person")
        other = self.clone("other-chat")
        (other / "game/canon/names.md").write_text("# Names in use\n- Someone Else (S1.1)\n")
        sh(other, "git", "commit", "-qam", "edited on another chat")
        sh(other, "git", "push", "-q", "origin", "main")
        out = self.gm("session", "discard", "--yes", code=1)
        self.assertIn("another chat saved", out)
        self.assertTrue(self.path("game/canon/cast/temp-person.md").exists())
        self.assertIn("status: in-play", self.path("game/now.md").read_text())
        self.assertFalse(list(self.path("game/history/scrapped").glob("S01-*")))
        # ./gm sync brings the other chat's work in (a merge), and then the session can be saved
        self.gm("sync")
        self.assertIn("Someone Else", self.path("game/canon/names.md").read_text())
        self.gm("new", "session")
        self.edit("game/history/sessions/S01.md", "title:\n", "title: Merged\n")
        self.gm("save", "S1: Merged")

    def test_rewind(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("new", "npc", "Later Person")
        self.gm("new", "session")
        self.edit("game/history/sessions/S01.md", "title:\n", "title: One\n")
        self.gm("save", "S1: One")
        out = self.gm("rewind")
        self.assertLess(out.index("save-0002"), out.index("save-0001"))
        self.gm("rewind", "1", code=1)
        # unsaved edits block a rewind instead of vanishing
        with self.path("game/gm/arc.md").open("a") as fh:
            fh.write("\nA thought worth keeping.\n")
        self.assertIn("unsaved edits", self.gm("rewind", "1", "--yes", code=1))
        self.assertIn("A thought worth keeping", self.path("game/gm/arc.md").read_text())
        self.gm("save", "notes", "--edit")
        self.gm("rewind", "1", "--yes")
        self.assertFalse(self.path("game/canon/cast/later-person.md").exists())
        self.assertFalse(self.path("game/history/sessions/S01.md").exists())
        self.assertTrue(list(self.path("game/history/scrapped").glob("S01-rewound-*")))
        now = self.path("game/now.md").read_text()
        self.assertIn("save: 4", now)
        self.assertIn("session: 0", now)
        self.assertIn("save-0004", sh(self.root, "git", "tag").stdout)
        self.gm("audit")

    def test_remote_guard(self):
        self.set_up_game()
        other = self.clone("other-chat")
        (other / "game" / "canon" / "names.md").write_text("# Names in use\n- Someone Else (S1.1)\n")
        sh(other, "git", "commit", "-qam", "edited on another chat")
        sh(other, "git", "push", "-q", "origin", "main")
        self.gm("session", "start")
        self.gm("new", "session")
        self.edit("game/history/sessions/S01.md", "title:\n", "title: Clash\n")
        out = self.gm("save", "S1: Clash", code=1)
        self.assertIn("another chat saved", out)
        self.assertIn("status: in-play", self.path("game/now.md").read_text())

    def test_failed_push_keeps_the_save(self):
        self.set_up_game()
        hook = self.remote / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\necho 'rejected by policy' >&2\nexit 1\n")
        hook.chmod(0o755)
        self.gm("session", "start")
        self.gm("new", "session")
        self.edit("game/history/sessions/S01.md", "title:\n", "title: Offline\n")
        out = self.gm("save", "S1: Offline")
        self.assertIn("push to GitHub failed", out)
        self.assertIn("save-0002", sh(self.root, "git", "tag").stdout)
        self.assertIn("status: saved", self.path("game/now.md").read_text())
        hook.unlink()
        self.gm("push")
        self.assertIn("save-0002", sh(self.tmp, "git", "--git-dir", str(self.remote), "tag").stdout)

    def test_remote_that_refuses_tags(self):
        """Some setups refuse tag pushes outright. Saves must still reach GitHub, and the tags come back."""
        self.set_up_game()
        hook = self.remote / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nwhile read old new ref; do case \"$ref\" in refs/tags/*) "
                        "echo 'tags refused' >&2; exit 1;; esac; done\nexit 0\n")
        hook.chmod(0o755)
        self.gm("session", "start")
        self.gm("new", "session")
        self.edit("game/history/sessions/S01.md", "title:\n", "title: Tagless\n")
        out = self.gm("save", "S1: Tagless")
        self.assertIn("not the save tag", out)
        self.assertIn("pushed", out)
        head = sh(self.root, "git", "rev-parse", "HEAD").stdout.strip()
        self.assertEqual(sh(self.tmp, "git", "--git-dir", str(self.remote), "rev-parse", "main").stdout.strip(), head)
        other = self.clone("fresh")
        self.assertIn("last save save-0002", self.gm("status", root=other))

    def test_sessions_sort_by_number(self):
        self.set_up_game()
        for n, title in ((99, "Ninety-nine"), (100, "One hundred")):
            p = self.path(f"game/history/sessions/S{n}.md")
            p.write_text(f"---\nsession: {n}\ntitle: {title}\n---\n# Session {n}\n\n## Summary\n{title}.\n")
        self.gm("boot", "--build")
        self.assertIn("## Last session (S100)", self.path("game/boot.md").read_text())

    # -- transcripts
    def test_transcript_sync(self):
        self.set_up_game()
        self.gm("session", "start")
        jl = self.tmp / "session.jsonl"
        recs = [
            {"type": "user", "turnOrigin": "human", "timestamp": ts(1),
             "message": {"role": "user", "content": "<system-reminder>ignore me</system-reminder>I open the door."}},
            {"type": "assistant", "timestamp": ts(2), "message": {"content": [{"type": "text", "text": "Rain needles the windows."}]}},
            {"type": "assistant", "timestamp": ts(3),
             "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "./gm log scene x"}}]}},
            {"type": "user", "turnOrigin": None, "timestamp": ts(4),
             "message": {"content": [{"type": "tool_result", "content": "..."}]}},
            {"type": "assistant", "timestamp": ts(5), "message": {"content": [{"type": "text", "text": "The door sticks, then gives."}]}},
            {"type": "user", "turnOrigin": "human", "timestamp": ts(6),
             "message": {"content": [{"type": "text", "text": "OOC: save soon"}]}},
            {"type": "assistant", "timestamp": ts(7), "message": {"content": [
                {"type": "tool_use", "name": "SendUserMessage", "input": {"message": "Saving after this scene."}}]}},
        ]
        jsonl(jl, recs)
        self.env["DEEM_TRANSCRIPT_JSONL"] = str(jl)
        self.assertIn("+4 turns", self.gm("transcript", "sync"))
        text = self.path("game/history/transcripts/S01.md").read_text()
        self.assertIn("I open the door.", text)
        self.assertNotIn("ignore me", text)
        self.assertIn("Rain needles the windows.", text)  # narration before a tool call is kept
        self.assertIn("The door sticks, then gives.", text)
        self.assertIn("Saving after this scene.", text)
        self.assertEqual(text.count("### Player"), 2)
        self.assertIn("nothing new", self.gm("transcript", "sync"))
        # compression wipes the local file: new turns still append, and the uncertain window is marked once
        recs2 = [
            {"type": "user", "turnOrigin": "human", "isCompactSummary": True, "timestamp": ts(20),
             "message": {"content": "This session is being continued..."}},
            {"type": "user", "turnOrigin": "human", "timestamp": ts(21), "message": {"content": "I sit down."}},
            {"type": "assistant", "timestamp": ts(22), "message": {"content": [{"type": "text", "text": "The chair creaks."}]}},
        ]
        jsonl(jl, recs2)
        self.gm("transcript", "sync")
        self.gm("transcript", "sync")
        text = self.path("game/history/transcripts/S01.md").read_text()
        self.assertIn("I sit down.", text)
        self.assertEqual(text.count("GAP:"), 1)
        self.assertIn("gaps: 1", text)
        # a second compression after a later sync gets its own GAP line
        jsonl(jl, recs2 + [{"type": "assistant", "timestamp": ts(39), "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": "./gm log note x"}}]}}])
        self.gm("transcript", "sync")
        jsonl(jl, [
            {"type": "user", "turnOrigin": "human", "isCompactSummary": True, "timestamp": ts(40),
             "message": {"content": "continued"}},
            {"type": "user", "turnOrigin": "human", "timestamp": ts(41), "message": {"content": "I leave."}},
        ])
        self.gm("transcript", "sync")
        self.gm("transcript", "sync")
        text = self.path("game/history/transcripts/S01.md").read_text()
        self.assertEqual(text.count("GAP:"), 2)
        self.assertIn("I leave.", text)
        self.assertEqual(text.count("I sit down."), 1)
        # re-running session start in the same chat adds no GAP
        self.gm("session", "start")
        self.assertEqual(self.path("game/history/transcripts/S01.md").read_text().count("GAP:"), 2)
        # continuing the session in a new chat (a new local session file) marks the gap once
        jl2 = self.tmp / "second-chat.jsonl"
        jsonl(jl2, [])
        self.env["DEEM_TRANSCRIPT_JSONL"] = str(jl2)
        self.gm("session", "start", "--chat", "https://claude.ai/chat/11111111-2222-3333-4444-555555555555")
        text = self.path("game/history/transcripts/S01.md").read_text()
        self.assertEqual(text.count("GAP:"), 3)
        self.assertIn("continued in a new chat", text)
        self.assertIn("chats: [https://claude.ai/chat/11111111-2222-3333-4444-555555555555]",
                      self.path("game/history/logs/S01.md").read_text())
        # ...and not again from that chat, even with its id written differently, or with none
        self.gm("session", "start", "--chat", "11111111-2222-3333-4444-555555555555")
        self.gm("session", "start")
        self.assertEqual(self.path("game/history/transcripts/S01.md").read_text().count("GAP:"), 3)
        # while continuing, tail shows this session's own story so far
        self.assertIn("I leave.", self.gm("transcript", "tail", "--n", "2"))
        # save accepts the transcript's growth
        self.gm("new", "session")
        self.edit("game/history/sessions/S01.md", "title:\n", "title: Doors\n")
        self.gm("save", "S1: Doors")
        # at the next load, tail shows the last session's story turns, not the OOC ones
        self.gm("session", "start")
        out = self.gm("transcript", "tail", "--n", "3")
        self.assertIn("S01.md", out)
        self.assertIn("I leave.", out)
        self.assertNotIn("Saving after this scene.", out)
        self.assertIn("Saving after this scene.", self.gm("transcript", "tail", "--n", "10", "--all", "--session", "1"))

    def test_transcripts_off(self):
        self.edit("game/campaign.md", "store_transcripts: yes", "store_transcripts: no")
        self.set_up_game()
        self.gm("session", "start")
        self.assertIn("Transcripts are off", self.gm("transcript", "sync"))
        self.assertFalse(self.path("game/history/transcripts/S01.md").exists())

    # -- engine updates
    def make_upstream(self, version="9.9.9", drop=None, append=None):
        upstream = self.tmp / "deembase.git"
        work = self.tmp / "deembase-work"
        if upstream.exists():
            shutil.rmtree(upstream)
            shutil.rmtree(work)
        sh(self.tmp, "git", "init", "-q", "--bare", "-b", "main", str(upstream))
        work.mkdir()
        shutil.copytree(REPO / "engine", work / "engine", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(REPO / "gm", work / "gm")
        blank_game(work / "game")
        self.git_init(work)
        (work / "engine" / "VERSION").write_text(f"{version}\n")
        (work / "game" / "campaign.md").write_text("upstream must never overwrite this\n")
        if drop:
            (work / drop).unlink()
        for rel, extra in (append or {}).items():
            with (work / rel).open("a") as fh:
                fh.write(extra)
        sh(work, "git", "add", "-A")
        sh(work, "git", "commit", "-qm", f"engine {version}")
        sh(work, "git", "remote", "add", "origin", str(upstream))
        sh(work, "git", "push", "-q", "origin", "main")
        return upstream

    def test_engine_update(self):
        self.set_up_game()
        upstream = self.make_upstream(drop="engine/procedures/compact.md")
        out = self.gm("engine-update", "--url", str(upstream))
        self.assertIn("→ 9.9.9", out)
        self.assertEqual(self.path("engine/VERSION").read_text().strip(), "9.9.9")
        self.assertFalse(self.path("engine/procedures/compact.md").exists())
        self.assertIn("title: Test Game", self.path("game/campaign.md").read_text())
        self.assertIn("engine: update from deembase", sh(self.root, "git", "log", "-1", "--format=%s").stdout)
        # an engine edit committed inside the game is refused, not silently overwritten
        with self.path("engine/player.md").open("a") as fh:
            fh.write("\n- a local tweak\n")
        sh(self.root, "git", "commit", "-qam", "tweak the player file")
        upstream = self.make_upstream(version="9.9.10")
        self.assertIn("belong in Deembase", self.gm("engine-update", "--url", str(upstream), code=1))
        self.gm("engine-update", "--url", str(upstream), "--force")
        self.assertNotIn("a local tweak", self.path("engine/player.md").read_text())
        # something that isn't Deembase is refused
        bogus = self.tmp / "bogus.git"
        sh(self.tmp, "git", "init", "-q", "--bare", "-b", "main", str(bogus))
        bw = self.tmp / "bogus-work"
        bw.mkdir()
        self.git_init(bw)
        (bw / "README.md").write_text("not deembase\n")
        sh(bw, "git", "add", "-A")
        sh(bw, "git", "commit", "-qm", "x")
        sh(bw, "git", "push", "-q", str(bogus), "main")
        self.assertIn("doesn't look like Deembase", self.gm("engine-update", "--url", str(bogus), code=1))

    def test_engine_update_prints_changed_project_instructions(self):
        self.set_up_game()
        # unchanged instructions: nothing to paste
        out = self.gm("engine-update", "--url", str(self.make_upstream(version="9.9.20")))
        self.assertIn("didn't change: nothing for the player to paste", out)
        self.assertNotIn("```markdown", out)
        # changed instructions: the whole new file, in a fence longer than the ``` blocks inside it
        upstream = self.make_upstream(version="9.9.21", append={"engine/project_instructions.md": "\n- A new rule.\n"})
        out = self.gm("engine-update", "--url", str(upstream))
        self.assertIn("project_instructions.md changed", out)
        block = out[out.index("````markdown\n"):]
        self.assertIn("# PROJECT INSTRUCTIONS", block)
        self.assertIn("- A new rule.\n````", block)
        new_text = self.path("engine/project_instructions.md").read_text()
        self.assertEqual(block[len("````markdown\n"):block.rindex("\n````")], new_text.rstrip())
        # on demand, changing nothing
        head = sh(self.root, "git", "rev-parse", "HEAD").stdout
        out = self.gm("engine-update", "--instructions")
        self.assertIn("- A new rule.\n````", out)
        self.assertEqual(sh(self.root, "git", "rev-parse", "HEAD").stdout, head)

    def test_engine_update_after_a_revert(self):
        self.set_up_game()
        with self.path("engine/player.md").open("a") as fh:
            fh.write("\n- a local tweak\n")
        sh(self.root, "git", "commit", "-qam", "tweak the player file")
        sh(self.root, "git", "revert", "--no-edit", "HEAD")
        upstream = self.make_upstream(version="9.9.11")
        out = self.gm("engine-update", "--url", str(upstream))  # the engine is pristine again: no --force needed
        self.assertIn("→ 9.9.11", out)
        self.assertIn("Engine already matches", self.gm("engine-update", "--url", str(upstream)))

    def test_engine_update_for_a_game_cloned_from_deembase(self):
        upstream = self.make_upstream(version="9.9.1")
        game2 = self.tmp / "cloned-game"
        sh(self.tmp, "git", "clone", "-q", str(upstream), str(game2))
        sh(game2, "git", "remote", "set-url", "origin", str(self.remote))  # its own repo now, not Deembase
        work = self.tmp / "deembase-work"
        (work / "engine" / "VERSION").write_text("9.9.2\n")
        sh(work, "git", "commit", "-qam", "engine 9.9.2")
        sh(work, "git", "push", "-q", "origin", "main")
        out = self.gm("engine-update", "--url", str(upstream), root=game2)
        self.assertIn("9.9.1 → 9.9.2", out)
        self.assertEqual((game2 / "engine" / "VERSION").read_text().strip(), "9.9.2")

    # -- second review
    def test_sync_never_leaves_conflict_markers(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("new", "npc", "José Álvarez")
        self.edit("game/canon/cast/jose-alvarez.md", "## Look\n", "## Look\nA green cardigan.\n")
        self.gm("checkpoint", "jose")
        other = self.clone("other-chat")
        self.edit("game/canon/cast/jose-alvarez.md", "A green cardigan.", "A GREY cardigan.", root=other)
        sh(other, "git", "commit", "-qam", "edited on GitHub")
        sh(other, "git", "push", "-q", "origin", "main")
        self.edit("game/canon/cast/jose-alvarez.md", "A green cardigan.", "A BLUE cardigan.")  # left uncommitted
        out = self.gm("sync", code=1)
        self.assertIn("can't be combined", out)
        self.assertIn("jose-alvarez.md", out)
        card = self.path("game/canon/cast/jose-alvarez.md").read_text()
        self.assertIn("A BLUE cardigan.", card)  # the local work is intact, and in a checkpoint
        self.assertNotIn("<<<<<<<", card)
        self.assertEqual(sh(self.root, "git", "status", "--porcelain").stdout.strip(), "")
        self.assertEqual(sh(self.root, "git", "stash", "list").stdout.strip(), "")
        self.assertIn("checkpoint S1: before sync", sh(self.root, "git", "log", "-1", "--format=%s").stdout)
        # markers left in a card (a merge finished by hand, badly) are an error, and nothing commits them
        self.edit("game/canon/cast/jose-alvarez.md", "A BLUE cardigan.\n",
                  "<<<<<<< HEAD\nA BLUE cardigan.\n=======\nA GREY cardigan.\n>>>>>>> origin/main\n")
        self.assertIn("git conflict markers", self.gm("validate", code=1))
        self.assertIn("conflict markers", self.gm("checkpoint", "oops", code=1))
        self.assertIn("<<<<<<<", self.path("game/canon/cast/jose-alvarez.md").read_text())  # nothing lost either
        sh(self.root, "git", "checkout", "--", "game")
        # finishing by hand (save.md): merge, and while it's half-done nothing commits or validates
        self.assertNotEqual(sh(self.root, "git", "merge", "origin/main", check=False).returncode, 0)
        self.assertIn("unfinished git merge", self.gm("validate", code=1))
        self.assertIn("half-done", self.gm("checkpoint", "mid-merge", code=1))
        self.assertIn("half-done", self.gm("sync", code=1))
        sh(self.root, "git", "checkout", "--theirs", "--", "game/canon/cast/jose-alvarez.md")  # she picked GitHub's
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "--no-edit")
        self.assertIn("A GREY cardigan.", self.path("game/canon/cast/jose-alvarez.md").read_text())
        self.assertIn("0 error(s)", self.gm("validate"))
        self.gm("checkpoint", "settled")
        # a sync with no overlap brings the other side in and keeps local work
        sh(other, "git", "pull", "-q", "--no-rebase", "--no-edit", "origin", "main")
        (other / "game/canon/names.md").write_text("# Names in use\n- Someone Else (S1.1)\n")
        sh(other, "git", "commit", "-qam", "a name")
        sh(other, "git", "push", "-q", "origin", "main")
        self.gm("log", "note", "unsaved local line")
        self.gm("trailers", "Claude-Session: https://example.invalid/s/2")
        out = self.gm("sync")
        self.assertIn("Brought in from GitHub", out)
        self.assertIn("Pushed the merged history", out)
        self.assertIn("Someone Else", self.path("game/canon/names.md").read_text())
        self.assertIn("unsaved local line", self.path("game/history/logs/S01.md").read_text())
        self.assertIn("0 error(s)", self.gm("validate"))
        remote_log = sh(self.tmp, "git", "--git-dir", str(self.remote), "log", "-1", "--format=%B", "main").stdout
        self.assertIn("sync: merge GitHub's main", remote_log)
        self.assertIn("Claude-Session: https://example.invalid/s/2", remote_log)

    def test_checkpoint_pushes_what_github_lacks(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("log", "note", "x")
        self.gm("checkpoint", "offline", "--no-push")
        self.assertIn("pushed the commits GitHub didn't have", self.gm("checkpoint"))
        self.assertIn("checkpoint S1: offline", sh(self.tmp, "git", "--git-dir", str(self.remote), "log", "-1",
                                                   "--format=%s", "main").stdout)

    def test_failed_commit_saves_nothing(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("new", "session")
        self.edit("game/history/sessions/S01.md", "title:\n", "title: Fog\n")
        watched = ["game/now.md", "game/history/sessions/S01.md", "game/history/index.md", "game/boot.md"]
        before = {p: self.path(p).read_bytes() for p in watched}
        hook = self.path(".git/hooks/pre-commit")
        hook.write_text("#!/bin/sh\necho 'signing helper is down' >&2\nexit 1\n")
        hook.chmod(0o755)
        out = self.gm("save", "S1: Fog", code=1)
        self.assertIn("nothing was saved", out)
        self.assertIn("signing helper is down", out)
        for p in watched:
            self.assertEqual(before[p], self.path(p).read_bytes(), p)
        hook.unlink()
        self.assertIn("Saved save-0002", self.gm("save", "S1: Fog"))
        # a rewind is all or nothing too
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.assertIn("nothing was rewound", self.gm("rewind", "1", "--yes", code=1))
        self.assertTrue(self.path("game/history/sessions/S01.md").exists())
        self.assertIn("save: 2", self.path("game/now.md").read_text())
        self.assertFalse(list(self.path("game/history/scrapped").glob("S01-rewound-*")))
        self.assertEqual(sh(self.root, "git", "status", "--porcelain").stdout.strip(), "")
        hook.unlink()

    def test_quoted_markers_in_a_transcript_dont_block_commits(self):
        self.set_up_game()
        self.gm("session", "start")
        jl = self.tmp / "live.jsonl"
        jsonl(jl, [
            {"type": "user", "turnOrigin": "human", "timestamp": ts(1), "message": {"content": "OOC: what clashed?"}},
            {"type": "assistant", "timestamp": ts(2), "message": {"content": [{"type": "text", "text":
                "This:\n```\n<<<<<<< HEAD\nA BLUE cardigan.\n=======\nA GREY cardigan.\n>>>>>>> origin/main\n```"}]}},
        ])
        self.env["DEEM_TRANSCRIPT_JSONL"] = str(jl)
        self.gm("log", "note", "talked about the clash")
        self.assertIn("\n <<<<<<< HEAD\n", self.path("game/history/transcripts/S01.md").read_text())
        self.gm("checkpoint", "after the clash talk")
        self.assertIn("0 error(s)", self.gm("validate"))

    def test_engine_guard_names_the_edits_even_in_a_shallow_clone(self):
        self.set_up_game()
        with self.path("engine/player.md").open("a") as fh:
            fh.write("\n- a local tweak\n")
        sh(self.root, "git", "commit", "-qam", "tweak the player file")
        sh(self.root, "git", "push", "-q", "origin", "main")
        upstream = self.make_upstream(version="9.9.12")
        out = self.gm("engine-update", "--url", str(upstream), code=1)
        self.assertIn("engine/player.md", out)
        self.assertNotIn("engine/VERSION", out)  # the template commit is the closest pristine version
        shallow = self.clone("shallow", "--depth", "1")
        out = self.gm("engine-update", "--url", str(upstream), code=1, root=shallow)
        self.assertIn("engine/player.md", out)
        self.assertIn("a local tweak", (shallow / "engine" / "player.md").read_text())

    def test_sync_when_two_chats_made_the_same_save(self):
        self.set_up_game()
        other = self.clone("other-chat")
        self.play_and_save_session("Ours")  # save-0002 on GitHub
        self.gm("session", "start", root=other)
        self.gm("new", "session", root=other)
        self.edit("game/history/sessions/S01.md", "title:\n", "title: Theirs\n", root=other)
        self.gm("save", "S1: Theirs", "--no-push", root=other)  # another save-0002, never pushed
        theirs = sh(other, "git", "rev-parse", "HEAD").stdout.strip()
        self.assertIn("another chat saved", self.gm("push", root=other, code=1))
        out = self.gm("sync", root=other, code=None)
        self.assertNotIn("Couldn't fetch", out)
        self.assertIn("each made a save-0002", out)
        github = sh(self.tmp, "git", "--git-dir", str(self.remote), "rev-parse", "save-0002^{commit}").stdout.strip()
        self.assertEqual(sh(other, "git", "rev-parse", "save-0002^{commit}").stdout.strip(), github)
        self.assertEqual(sh(other, "git", "merge-base", "--is-ancestor", theirs, "HEAD", check=False).returncode, 0)

    def test_transcript_sync_only_into_the_open_session(self):
        self.set_up_game()
        self.play_and_save_session()
        self.gm("session", "start")
        jl = self.tmp / "live.jsonl"
        jsonl(jl, [{"type": "user", "turnOrigin": "human", "timestamp": ts(1), "message": {"content": "Hi."}}])
        self.env["DEEM_TRANSCRIPT_JSONL"] = str(jl)
        out = self.gm("transcript", "sync", "--session", "1", code=1)
        self.assertIn("Only the open session's transcript", out)
        self.assertFalse(self.path("game/history/transcripts/S01.md").exists())
        self.assertIn("+1 turns", self.gm("transcript", "sync", "--session", "2"))

    def test_unknown_scope_stays_secret(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("new", "npc", "Bo Chen")
        self.gm("new", "npc", "Kit Marrow")
        self.gm("new", "fact", "The tunnel", "--id", "tunnel", "--set", "about=[the-lantern-bar]")
        self.gm("learn", "tunnel", "kit-marrow", "dug it (S0)")
        self.edit("game/canon/facts/tunnel.md", "scope: secret", "scope: Secret")
        out = self.gm("prep", "bo-chen", "kit-marrow", "@the-lantern-bar")
        self.assertIn("Secret here: The tunnel", out)
        self.assertRegex(out, r"The tunnel \[tunnel\] — known here by Kit Marrow; NOT by Bo Chen")
        self.assertNotIn("public fact", self.gm("knows", "bo-chen"))
        self.edit("game/canon/facts/tunnel.md", "scope: Secret", "scope: secrett")
        self.assertIn("isn't one of", self.gm("validate", code=1))
        self.assertIn("NOT by Bo Chen", self.gm("prep", "bo-chen", "kit-marrow"))

    def test_prep_resolves_names_carefully(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("new", "npc", "Bo Chen")
        out = self.gm("scene", "--present", "nova-vance, Bob")
        self.assertIn("Kept 'Bob' as plain words", out)
        out = self.gm("prep")
        self.assertNotIn("▸ Bo Chen", out)  # now.md never gets a guess
        self.assertIn("No person matches 'Bob'", out)
        out = self.gm("prep", "Bob")
        self.assertIn("(matched 'Bob' → Bo Chen [bo-chen])", out)  # a typed name may, and says so
        self.assertIn("▸ Bo Chen", out)

    def test_prep_blind_spots_ranking_and_pcs(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("new", "npc", "Ana Sousa")
        self.gm("new", "npc", "Kit Marrow")
        # a GM-only truth nobody knows isn't anyone's blind spot; it's in the GM-only section
        self.gm("new", "fact", "Nova is the lost heir", "--id", "lost-heir", "--set", "scope=gm",
                "--set", "about=[nova-vance]")
        # about someone here, but nobody here knows it
        self.gm("new", "fact", "Ana's brother lied", "--id", "brother-lied", "--set", "about=[ana-sousa]")
        # someone else here knows it
        self.gm("new", "fact", "Kit owes the Guild", "--id", "kit-debt")
        self.gm("learn", "kit-debt", "kit-marrow", "signed the note (S0)")
        out = self.gm("prep", "ana", "kit")
        ana = out.split("▸ Ana Sousa")[1].split("▸ Kit Marrow")[0]
        blind = ana.split("Doesn't know:")[1]
        self.assertNotIn("lost heir", blind)
        self.assertLess(blind.index("Kit owes the Guild"), blind.index("Ana's brother lied"))
        self.assertIn("GM-ONLY TRUTHS", out)
        self.assertIn("Nova is the lost heir [lost-heir] — nobody in the world knows", out)
        self.assertNotRegex(out, r"nobody in the world knows: *\n")
        self.assertRegex(out, r"Kit owes the Guild \[kit-debt\] — known here by Kit Marrow; NOT by Ana Sousa, "
                              r"Nova Vance \(PC\)")
        # named PCs override now.md's
        self.gm("new", "pc", "Dara Quinn")
        self.gm("learn", "brother-lied", "dara-quinn", "saw the letter (S0)")
        self.gm("scene", "--present", "nova-vance, dara-quinn, ana-sousa")
        self.assertIn("known here by Dara Quinn", self.gm("prep"))
        out = self.gm("prep", "nova", "ana")
        self.assertNotIn("Dara Quinn", out)

    def test_missing_save_tag_is_recovered(self):
        self.set_up_game()
        self.play_and_save_session()
        # the tag push failed in a chat that's gone: the commit reached GitHub, the tag didn't
        sh(self.root, "git", "tag", "-d", "save-0002")
        sh(self.tmp, "git", "--git-dir", str(self.remote), "tag", "-d", "save-0002")
        other = self.clone("fresh")
        out = self.gm("status", root=other)
        self.assertIn("Re-created missing save tag save-0002", out)
        self.assertIn("last save save-0002", out)
        self.gm("session", "start", root=other)
        self.gm("new", "npc", "Temp Person", root=other)
        self.gm("session", "discard", "--yes", root=other)
        self.assertIn("save: 2", (other / "game/now.md").read_text())
        self.assertTrue((other / "game/history/sessions/S01.md").exists())
        self.assertIn("save-0002", sh(self.tmp, "git", "--git-dir", str(self.remote), "tag").stdout)

    def test_save_edit_after_a_checkpoint_between_sessions(self):
        self.set_up_game()
        with self.path("game/gm/arc.md").open("a") as fh:
            fh.write("\nA new truth underneath.\n")
        self.gm("checkpoint", "arc notes")
        self.assertIn("Saved save-0002", self.gm("save", "arc notes", "--edit"))

    def test_recall_labels_history_that_mentions_gm_truths(self):
        self.set_up_game()
        self.gm("session", "start")
        self.gm("new", "npc", "Mary Dunne")
        self.gm("new", "fact", "Mary framed Nova", "--id", "mary-framed-nova", "--set", "scope=gm")
        self.gm("learn", "mary-framed-nova", "mary-dunne", "she did it (S0)")
        out = self.gm("recall", "framed")
        self.assertRegex(out, r"\[GM-ONLY\] game/history/logs/S01\.md")
        self.assertIn("Labels: [GM-ONLY] behind the screen", out)

    def test_polish(self):
        self.edit("game/campaign.md", "action_set: blades", "action_set: blades-ish")
        self.gm("new", "pc", "Nova Vance")
        self.assertNotIn("differs from campaign.md", self.gm("validate", code=1))
        self.edit("game/campaign.md", "action_set: blades-ish", "action_set: blades")
        self.edit("game/campaign.md", "title:\n", "title: Test Game\n")
        self.edit("game/campaign.md", "pcs: []", "pcs: [nova-vance]")
        self.gm("new", "npc", "Kit Marrow", "--set", "tier=principal")
        self.gm("new", "npc", "Kit Oyelaran", "--force", "--set", "tier=principal")
        self.gm("boot", "--build")
        boot = self.path("game/boot.md").read_text()
        self.assertIn("- **Kit Marrow** (kit-marrow, principal)\n", boot)
        self.assertIn("**Nova Vance** (nova-vance)\n", boot)
        self.gm("save", "--setup", "Session zero")
        self.gm("session", "start")
        self.assertIn("matches more than one", self.gm("scene", "--present", "kit"))

    # -- regenerated replies and edited messages
    def start_chat(self):
        """A game in play, driven from a fake chat whose session file forks like the real one."""
        self.set_up_game()
        c = Chat(self.tmp / "chat.jsonl")
        self.env["DEEM_TRANSCRIPT_JSONL"] = str(c.path)
        h = c.player(None, "OOC: load")
        r = c.run(h, self, "session", "start")
        g = c.text(r, "Loaded. The Lantern is loud tonight.")
        return c, g

    def log_text(self):
        return self.path("game/history/logs/S01.md").read_text()

    def test_regenerated_reply_is_undone(self):
        c, g = self.start_chat()
        h = c.player(g, "I slide onto the stool.")
        r = c.run(h, self, "log", "note", "first attempt: the stool wobbles")
        r = c.run(r, self, "roll", "sway", "--pos", "risky", "--eff", "standard", "--stakes", "she gets thrown out")
        r = c.run(r, self, "scene", "--time", "midnight", "the bartender looks over")
        c.text(r, "FIRST ATTEMPT narration.")
        self.assertIn("first attempt", self.log_text())
        # she regenerates: her message is sent again from the same point, and the old attempt is a dead branch
        h2 = c.player(g, "I slide onto the stool.")
        out = c.run_out(h2, self, "prep")
        self.assertIn("↺", out)
        self.assertNotIn("the session log", out)  # what it undid isn't named
        self.assertNotIn("stool", out)
        log = self.log_text()
        self.assertNotIn("first attempt", log)
        self.assertNotIn("SWAY", log)
        self.assertNotIn("midnight", self.path("game/now.md").read_text())
        # the new attempt's work stays, and later calls in the same attempt undo nothing
        r = c.run(c.last, self, "log", "note", "second attempt: the stool holds")
        out = c.run_out(r, self, "roll", "sway", "--pos", "risky", "--eff", "standard", "--stakes", "x")
        self.assertNotIn("↺", out)
        self.assertIn("second attempt", self.log_text())
        c.text(c.last, "SECOND ATTEMPT narration.")
        # the next turn carries on normally, and the transcript only has what the chat still shows
        h3 = c.player(c.last, "I order a gin.")
        out = c.run_out(h3, self, "transcript", "sync")
        self.assertNotIn("↺", out)
        self.assertIn("SWAY", self.log_text())
        text = self.path("game/history/transcripts/S01.md").read_text()
        self.assertIn("SECOND ATTEMPT", text)
        self.assertNotIn("FIRST ATTEMPT", text)
        self.assertEqual(text.count("I slide onto the stool."), 1)

    def test_regenerated_reply_under_the_same_message(self):
        c, g = self.start_chat()
        h = c.player(g, "I order a drink.")
        r = c.run(h, self, "log", "gear", "old attempt: a gin")
        c.text(r, "OLD.")
        # the app may keep her message and fork the reply under it instead
        out = c.run_out(h, self, "turn")
        self.assertIn("↺", out)
        self.assertNotIn("old attempt", self.log_text())
        self.assertIn("Changed since: nothing", out)

    def test_edited_earlier_message_undoes_every_later_turn(self):
        c, g = self.start_chat()
        h2 = c.player(g, "I sit by the window.")
        r = c.run(h2, self, "log", "note", "turn two happened")
        g2 = c.text(r, "Rain on the glass.")
        h3 = c.player(g2, "I wave at Kit.")
        r = c.run(h3, self, "log", "note", "turn three happened")
        c.text(r, "Kit waves back.")
        # she edits her message from two turns ago: everything after it is gone from the chat
        h2e = c.player(g, "I sit at the bar instead.")
        out = c.run_out(h2e, self, "log", "note", "the edited turn")
        self.assertIn("↺", out)
        self.assertNotIn("I sit by the window.", out)  # the old words never reach the new attempt
        log = self.log_text()
        self.assertNotIn("turn two happened", log)
        self.assertNotIn("turn three happened", log)
        self.assertIn("the edited turn", log)

    def head_subject(self):
        return sh(self.root, "git", "log", "-1", "--format=%s").stdout.strip()

    def remote_sha(self):
        return sh(self.tmp, "git", "--git-dir", str(self.remote), "rev-parse", "main").stdout.strip()

    def remote_log(self):
        return sh(self.tmp, "git", "--git-dir", str(self.remote), "show", "main:game/history/logs/S01.md",
                  check=False).stdout

    def assert_app_check_passes(self):
        """What the Claude app checks at the end of every reply: no loose changes, and (on a branch) nothing
        unpushed. In play the clone is detached, so only the first part applies."""
        self.assertEqual(sh(self.root, "git", "status", "--porcelain").stdout, "")
        self.assertEqual(sh(self.root, "git", "branch", "--show-current").stdout.strip(), "")

    def play_beats(self, c, prev, labels):
        """One turn per label: her message, two log calls, the GM's narration. Returns the last narration."""
        for label in labels:
            r = c.run(c.player(prev, f"{label}."), self, "log", "note", f"{label} line")
            r = c.run(r, self, "log", "note", f"{label} second line")
            self.assert_app_check_passes()
            prev = c.text(r, f"Narration for {label}.")
        return prev

    def test_play_keeps_github_three_turns_behind(self):
        c, g = self.start_chat()
        self.assert_app_check_passes()
        g4 = self.play_beats(c, g, ["beat one", "beat two", "beat three", "beat four"])
        self.play_beats(c, g4, ["beat five"])
        # one local commit per turn, however many commands it took
        subjects = sh(self.root, "git", "log", "--format=%s", "origin/main..HEAD").stdout.split("\n")
        self.assertEqual(len([x for x in subjects if x.startswith("turn S1")]), 4)
        # GitHub has everything up to three turns back, and nothing newer
        self.assertIn("beat one line", self.remote_log())
        self.assertNotIn("beat two line", self.remote_log())
        # regenerating the latest reply is purely local
        remote = self.remote_sha()
        out = c.run_out(c.player(g4, "beat five."), self, "prep")
        self.assertIn("↺", out)
        self.assertNotIn("beat five", self.log_text())
        self.assertEqual(self.remote_sha(), remote)
        self.assertNotIn("undo", sh(self.root, "git", "log", "--format=%s").stdout)
        self.assert_app_check_passes()
        # so is editing a message three turns back: those commits are simply dropped
        three_back = next(r["uuid"] for r in c.recs if r["type"] == "assistant"
                          and r["message"]["content"][0].get("text") == "Narration for beat two.")
        out = c.run_out(c.player(three_back, "beat three, differently."), self, "log", "note", "new three")
        self.assertIn("↺", out)
        log = self.log_text()
        self.assertNotIn("beat three line", log)
        self.assertNotIn("beat four line", log)
        self.assertIn("new three", log)
        self.assertNotIn("undo", sh(self.root, "git", "log", "--format=%s").stdout)
        self.assertEqual(self.remote_sha(), remote)
        # going back over a turn GitHub already has: the undo is committed on top, never rewritten
        out = c.run_out(c.player(g, "beat one, differently."), self, "prep")
        self.assertIn("↺", out)
        self.assertEqual(self.head_subject(), "checkpoint S1: undo replaced turns")
        self.assertNotIn("beat one line", self.log_text())
        self.assert_app_check_passes()
        # a hand edit after the last command is committed with that turn when the next one starts
        r = c.last
        self.path("game/canon/names.md").write_text(self.path("game/canon/names.md").read_text() + "- Hand Edit (S1)\n")
        c.run(c.player(c.text(r, "Narration."), "Next."), self, "prep")
        self.assertIn("Hand Edit", sh(self.root, "git", "show", "HEAD:game/canon/names.md").stdout)
        self.assert_app_check_passes()
        # --now sends everything, this turn included
        c.run(c.last, self, "log", "note", "sent right away")
        self.assertIn("this turn included", c.run_out(c.last, self, "checkpoint", "--now"))
        self.assertIn("sent right away", self.remote_log())
        # a save pushes everything and leaves the clone in play
        self.gm("new", "session")
        self.edit("game/history/sessions/S01.md", "title:\n", "title: Beats\n")
        self.gm("save", "S1: Beats")
        self.assertEqual(self.remote_sha(), sh(self.root, "git", "rev-parse", "HEAD").stdout.strip())
        self.assert_app_check_passes()

    def test_settled_turns_push_in_the_background(self):
        c, g = self.start_chat()
        self.env["DEEM_BACKGROUND_PUSH"] = "on"
        self.env["DEEM_TURN_BUFFER"] = "1"
        self.play_beats(c, g, ["first", "second", "third"])
        pid = self.root / ".git" / "deem" / "push.pid"
        for _ in range(100):
            if not pid.exists():
                break
            time.sleep(0.05)
        self.assertIn("first line", self.remote_log())
        self.assertNotIn("third line", self.remote_log())

    def test_regenerated_reply_that_saved_is_left_alone(self):
        c, g = self.start_chat()
        h = c.player(g, "OOC: save")
        a = c.call(h)
        self.gm("log", "note", "saving now")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "--allow-empty", "-m", "save-0002 · S1: Stools")
        c.text(c.result(a), "Saved.")
        out = c.run_out(c.player(g, "OOC: save"), self, "prep")
        self.assertIn("can't be undone automatically", out)
        self.assertIn("save-0002", out)
        self.assertIn("saving now", self.log_text())
        # it's said once, not on every command after
        self.assertNotIn("can't be undone", c.run_out(c.last, self, "prep"))

    def mirror_turn(self, c):
        """Three turns, the last of which logs things she'll replace. Returns (parent of that last message,
        her message id, the first record of the GM's reply)."""
        c2 = c
        r = c2.run(c2.player(self.g, "Ooc looks great."), self, "log", "note", "tone notes")
        g1 = c2.text(r, "The whistle.")
        g2 = c2.text(c2.player(g1, "If there's a reflection, I look through my scope."), "The wardrobe mirror.")
        p3 = c2.player(g2, "Ooc oh, I meant I'd jump into that mirror")
        a = c2.call(p3)
        self.gm("log", "invent", "wardrobe mirror at the rim")
        r = c2.result(a)
        r = c2.run(r, self, "log", "fact", "she traded places with her reflection")
        c2.text(r, "From inside the glass: a handcar.")
        return g2, p3, a

    def assert_mirror_undone(self, out):
        self.assertIn("↺", out)
        self.assertNotIn("mirror", out)  # her replaced message isn't quoted back
        self.assertNotIn("wardrobe mirror", self.log_text())
        self.assertNotIn("traded places", self.log_text())

    def test_edits_and_regenerates_however_the_app_numbers_them(self):
        # 1. an edit whose new message reuses the old message's id
        c, self.g = self.start_chat()
        g2, p3, a = self.mirror_turn(c)
        c.player(g2, "We should return."); c.reuse(p3)
        out = c.run_out(c.last, self, "prep")
        self.assert_mirror_undone(out)
        text = self.path("game/history/transcripts/S01.md").read_text() if self.path(
            "game/history/transcripts/S01.md").exists() else ""
        self.assertNotIn("From inside the glass", text)
        # 2. ...and whose reply reuses the old reply's first id too (this is what slipped through in play)
        self.tearDown(); self.setUp()
        c, self.g = self.start_chat()
        g2, p3, a = self.mirror_turn(c)
        c.player(g2, "We should return."); c.reuse(p3)
        c.add("assistant", p3, [{"type": "thinking", "thinking": "a different reply"}]); c.reuse(a)
        out = c.run_out(c.last, self, "prep")
        self.assert_mirror_undone(out)
        # 3. a regenerated reply whose records reuse the old ids
        self.tearDown(); self.setUp()
        c, self.g = self.start_chat()
        g2, p3, a = self.mirror_turn(c)
        c.add("assistant", p3, [{"type": "thinking", "thinking": "take two"}]); c.reuse(a)
        out = c.run_out(c.last, self, "prep")
        self.assert_mirror_undone(out)
        # 4. the edited message hangs under the old one
        self.tearDown(); self.setUp()
        c, self.g = self.start_chat()
        g2, p3, a = self.mirror_turn(c)
        out = c.run_out(c.player(p3, "We should return."), self, "prep")
        self.assert_mirror_undone(out)
        # 5. a rebuilt file that dropped the old branch entirely
        self.tearDown(); self.setUp()
        c, self.g = self.start_chat()
        g2, p3, a = self.mirror_turn(c)
        cut = [r["uuid"] for r in c.recs].index(p3)
        c.recs = c.recs[:cut]
        out = c.run_out(c.player(g2, "We should return."), self, "prep")
        self.assert_mirror_undone(out)

    def test_identical_replies_are_still_told_apart(self):
        c, g = self.start_chat()
        h = c.player(g, "I wait.")
        same = [{"type": "text", "text": "OOC: give me a second."}]  # word-for-word the same opening, no thinking
        c.add("assistant", h, same)
        r = c.run(c.last, self, "log", "note", "first attempt")
        c.text(r, "You wait.")
        # she regenerates, and the new reply opens with exactly the same words, under reused ids
        first = [x["uuid"] for x in c.recs if x["type"] == "assistant" and x["message"]["content"] == same][0]
        c.add("assistant", h, same); c.reuse(first)
        out = c.run_out(c.last, self, "prep")
        self.assertIn("↺", out)
        self.assertNotIn("first attempt", self.log_text())
        # two identical turns at different points in the chat are never mistaken for each other
        r = c.run(c.last, self, "log", "note", "kept")
        g2 = c.text(r, "You wait.")
        h2 = c.player(g2, "I wait.")
        c.add("assistant", h2, same)
        r = c.run(c.last, self, "log", "note", "also kept")
        g3 = c.text(r, "You wait.")
        out = c.run_out(c.player(g3, "I wait."), self, "prep")
        self.assertNotIn("↺", out)
        self.assertIn("also kept", self.log_text())

    def test_rebuilt_file_with_new_ids_undoes_nothing(self):
        c, g = self.start_chat()
        r = c.run(c.player(g, "I sit down."), self, "log", "note", "kept line")
        g2 = c.text(r, "The chair creaks.")
        # the app rebuilds the file and every record gets a new id, words and replies unchanged
        old = {}
        for i, rec in enumerate(c.recs):
            old[rec["uuid"]] = f"new-{i:04d}"
        for rec in c.recs:
            rec["uuid"] = old[rec["uuid"]]
            rec["parentUuid"] = old.get(rec["parentUuid"])
        jsonl(c.path, c.recs)
        out = c.run_out(c.player(old[g2], "I stand up."), self, "prep")
        self.assertNotIn("↺", out)
        self.assertIn("kept line", self.log_text())

    def test_undo_goes_over_an_engine_update_and_keeps_a_sync(self):
        c, g = self.start_chat()
        h = c.player(g, "I pocket the matchbook.")
        r = c.run(h, self, "log", "gear", "matchbook")
        # mid-turn, an engine update and a sync land (another chat pushed to GitHub)
        sh(self.root, "git", "commit", "-q", "--allow-empty", "-m", "engine: update from deembase abc (0.4.3 → 0.4.4)")
        names = self.path("game/canon/names.md")
        other = self.clone("other")
        (other / "game/canon/names.md").write_text(names.read_text() + "- From Another Chat (S1)\n")
        sh(other, "git", "commit", "-qam", "names from another chat")
        sh(other, "git", "push", "-q", "origin", "main")
        self.gm("sync")
        c.text(c.last, "You pocket it.")
        out = c.run_out(c.player(g, "I leave the matchbook."), self, "prep")
        self.assertIn("↺", out)
        self.assertNotIn("matchbook", self.log_text())
        self.assertIn("From Another Chat", names.read_text())
        self.assertEqual(self.head_subject(), "checkpoint S1: undo replaced turns")

    def test_turn_undo(self):
        c, g = self.start_chat()
        h2 = c.player(g, "I sit down.")
        r = c.run(h2, self, "log", "note", "kept line")
        g2 = c.text(r, "The chair creaks.")
        h3 = c.player(g2, "I light a cigarette.")
        r = c.run(h3, self, "log", "note", "unwanted line")
        g3 = c.text(r, "Smoke curls up.")
        h4 = c.player(g3, "OOC: scratch that last beat, she doesn't smoke")
        out = c.run_out(h4, self, "turn", "undo")
        self.assertIn("I light a cigarette.", out)
        log = self.log_text()
        self.assertIn("kept line", log)
        self.assertNotIn("unwanted line", log)
        # a reply that changed nothing leaves nothing to undo, and the undo doesn't reach past it
        g4 = c.text(c.last, "Fair. No cigarette.")
        h5 = c.player(g4, "I look around.")
        g5 = c.text(h5, "A quiet room.")
        out = c.run_out(c.player(g5, "OOC: redo that"), self, "turn", "undo")
        self.assertIn("I look around.", out)
        self.assertIn("Nothing had changed since", out)
        self.assertIn("kept line", self.log_text())
        self.assertIn("earlier message(s) of hers", self.gm("turn", "undo", "--turns", "9", code=1))

    # -- turns the GM reports (no local session file)
    def told(self, after, said="", check=True, reply=None, stdin=None):
        """The GM opens a reply with ./gm turn new, handing over her message and (after the chat's first
        reply) the previous reply on stdin, as the project instructions say. Returns (the new turn's id,
        the output)."""
        if stdin is None:
            parts = []
            if after.lower() != "start":
                parts.append("::reply\n" + (reply if reply is not None else f"(the GM's reply before “{said}”)"))
            if said:
                parts.append("::her\n" + said)
            stdin = "\n".join(parts) + "\n" if parts else ""
        out = self.gm("turn", "new", after, input=stdin)
        m = re.search(r"Turn (T\d+-[a-z]{2}) begins", out)
        if check:
            self.assertIsNotNone(m, out)
        return (m.group(1) if m else None), out

    def start_told(self):
        self.set_up_game()
        t1, _ = self.told("start", "OOC: load")
        self.gm("session", "start")
        return t1

    def test_no_session_file_asks_for_turn_ids(self):
        self.set_up_game()
        self.gm("session", "start")
        self.assertIn("turn new", self.gm("turn"))
        self.assertIn("./gm turn new <latest turn id>", self.gm("status"))
        self.assertIn("Say which turn", self.gm("turn", "new", code=1))
        t1, _ = self.told("start", "OOC: load")
        self.assertIn(f"latest {t1}", self.gm("status"))
        self.assertIn(f"Latest turn on record: {t1}", self.gm("resume"))

    def test_told_regenerated_reply_is_undone(self):
        t1 = self.start_told()
        t2, out = self.told(t1, "I slide onto the stool.")
        self.assertIn(f"./gm turn new {t2}", out)
        self.gm("log", "note", "first attempt: the stool wobbles")
        self.gm("roll", "sway", "--pos", "risky", "--eff", "standard", "--stakes", "she gets thrown out")
        self.gm("scene", "--time", "midnight", "the bartender looks over")
        self.assert_app_check_passes()
        # she regenerates: the chat no longer shows t2, so the GM's latest visible turn is t1 again
        t2b, out = self.told(t1, "I slide onto the stool.")
        self.assertIn("↺", out)
        self.assertNotIn("stool", out)  # nothing of the replaced turn is quoted back
        self.assertNotEqual(t2b, t2)
        log = self.log_text()
        self.assertNotIn("first attempt", log)
        self.assertNotIn("SWAY", log)
        self.assertNotIn("midnight", self.path("game/now.md").read_text())
        # the new attempt's work stays, and later calls in the same reply undo nothing
        self.gm("log", "note", "second attempt: the stool holds")
        self.assertNotIn("↺", self.gm("roll", "sway", "--pos", "risky", "--eff", "standard", "--stakes", "x"))
        # the next turn carries on normally
        _, out = self.told(t2b, "I order a gin.")
        self.assertNotIn("↺", out)
        self.assertIn("second attempt", self.log_text())
        self.assertIn("SWAY", self.log_text())
        self.assert_app_check_passes()

    def test_told_edited_earlier_message_undoes_every_later_turn(self):
        t1 = self.start_told()
        t2, _ = self.told(t1, "I sit by the window.")
        self.gm("log", "note", "turn two happened")
        t3, _ = self.told(t2, "I wave at Kit.")
        self.gm("log", "note", "turn three happened")
        # she edits her message from two turns ago: the chat now ends at t1
        t4, out = self.told(t1, "I sit at the bar instead.")
        self.assertIn("↺ She edited her message from 2 turns back", out)
        self.assertNotIn("window", out)
        self.assertNotIn("Kit", out)
        self.gm("log", "note", "the edited turn")
        log = self.log_text()
        self.assertNotIn("turn two happened", log)
        self.assertNotIn("turn three happened", log)
        self.assertIn("the edited turn", log)
        # a reply that ran no command opens no turn: the next reply passes the same id, and nothing is undone
        _, out = self.told(t4, "I look around.")
        self.assertNotIn("↺", out)
        self.assertIn("the edited turn", self.log_text())

    def test_told_ids_that_dont_fit_undo_nothing(self):
        t1 = self.start_told()
        t2, _ = self.told(t1, "I sit down.")
        self.gm("log", "note", "kept line")
        t3, out = self.told("T99-zz", "I stand up.")
        self.assertIn("No turn T99-zz is on record", out)
        self.assertIn(f"latest on record is {t2}", out)
        self.assertNotIn("↺", out)
        self.assertIn("kept line", self.log_text())
        # an id that was undone gets its own answer, and undoes nothing
        self.gm("log", "note", "replaced line")
        t3b, _ = self.told(t2, "I stand up slowly.")
        self.assertNotIn("replaced line", self.log_text())
        _, out = self.told(t3, "Back to the old version.")
        self.assertIn("was undone earlier", out)
        self.assertNotIn("↺", out)
        # ids are matched whatever their case, and the numbers keep counting
        _, out = self.told(t3b.upper().replace("T", "t", 1), "Next.")
        self.assertNotIn("No turn", out)

    def test_told_undo_notice_names_nothing_from_the_replaced_attempt(self):
        """The new attempt reads the ↺ line before it writes a word, so it must carry nothing of the old one:
        not her old message, and not the cards it made, whose file names are their content."""
        t1 = self.start_told()
        self.told(t1, "I wave the bartender over.\n\nOoc lol calling Hollis an ape")
        self.gm("new", "npc", "Ines Vey")
        self.gm("new", "place", "The Smuggler Cellar")
        self.gm("new", "fact", "Ines poisoned the mayor")
        self.gm("log", "invent", "Ines Vey, bartender with a burned left hand")
        _, out = self.told(t1, "I wave the bartender over.")  # edited: the ape line is gone
        self.assertIn("↺ She edited her message,", out)
        for leak in ("ines", "smuggler", "mayor", "cellar", "ape", "bartender", "cast/", "facts/"):
            self.assertNotIn(leak, out.lower())
        self.assertFalse(self.path("game/canon/cast/ines-vey.md").exists())
        self.assertFalse(self.path("game/canon/facts/ines-poisoned-the-mayor.md").exists())
        self.assertNotIn("Ines", self.log_text())
        # ./gm turn, run before a reply's turn new, counts what changed instead of naming it
        self.gm("new", "npc", "Ines Vey")
        out = self.gm("turn")
        self.assertIn("Changed since: ", out)
        self.assertNotIn("ines", out.lower())

    def test_told_undo_notice_says_what_kind_and_asks_for_another_take(self):
        """The new attempt has the same chat, so its first draft comes out close to the reply she threw away.
        The notice tells a regenerate from an edit, and asks for another take, still naming nothing."""
        t1 = self.start_told()
        t2, _ = self.told(t1, "msg A", reply="R0")
        self.gm("log", "note", "attempt one")
        t2b, out = self.told(t1, "msg A", reply="R0")
        self.assertIn("↺ She regenerated your reply:", out)
        self.assertIn("another take", out)
        self.assertIn("write it fresh", out)
        self.assertNotIn("attempt one", out)
        # she goes back two turns and resends the same message: a regenerate from there
        self.gm("log", "note", "kept A")
        t3, _ = self.told(t2b, "msg B", reply="R1")
        self.gm("log", "note", "turn B")
        _, out = self.told(t1, "msg A", reply="R0")
        self.assertIn("↺ She went back 2 turns and regenerated your reply from there", out)
        self.assertNotIn("kept A", self.log_text())
        # different words in the same place: an edit
        t4, _ = self.told(self.latest_told(), "msg C", reply="R2")
        self.gm("log", "note", "turn C")
        _, out = self.told(self.turn_before(t4), "msg C, said differently", reply="R2")
        self.assertIn("↺ She edited her message,", out)
        self.assertIn("as it stands now", out)

    def test_told_regenerating_the_same_reply_again_asks_for_a_new_direction(self):
        """The same chat and the same notice would bring the same second take every time. So the notice counts
        the takes of a reply, and from the third on asks for a different beat, not just new wording."""
        t1 = self.start_told()
        self.told(t1, "msg A", reply="R0")
        _, out = self.told(t1, "msg A", reply="R0")
        self.assertIn("another take", out)
        self.assertNotIn("take 3", out)
        _, out = self.told(t1, "msg A", reply="R0")
        self.assertIn("this is take 3", out)
        self.assertIn("passed on 2 versions", out)
        self.assertIn("genuinely different", out)
        # the next message starts its own count
        t2b = self.latest_told()
        self.told(t2b, "msg B", reply="R1")
        _, out = self.told(t2b, "msg B", reply="R1")
        self.assertIn("another take", out)
        # going back to A and regenerating it once more carries on A's count
        _, out = self.told(t1, "msg A", reply="R0")
        self.assertIn("went back 2 turns and regenerated your reply from there: this is take 4", out)
        # an edit counts nothing: the edited message is new, and its first regenerate is take 2
        t2c = self.latest_told()
        self.told(t1, "msg A, but different", reply="R0")
        _, out = self.told(t1, "msg A, but different", reply="R0")
        self.assertIn("another take", out)
        self.assertNotIn(t2c, out)

    def test_told_regenerate_that_changed_no_files_still_says_so(self):
        """A reply that changed nothing (an OOC answer before the session starts) still had a version she
        passed on, so the new attempt still hears she wants another take."""
        self.set_up_game()
        self.told("start", "OOC: what does a breather do?")
        _, out = self.told("start", "OOC: what does a breather do?")
        self.assertIn("↺ She regenerated your reply", out)

    def latest_told(self):
        return re.search(r"Latest turn on record: (T\d+-[a-z]{2})", self.gm("turn")).group(1)

    def turn_before(self, tid):
        st = json.loads((self.root / ".git" / "deem" / "turns.json").read_text())
        ids = [t["id"] for t in st["turns"]]
        return ids[ids.index(tid) - 1]

    def shell(self, script):
        """Run a script in one shell, the way one Bash call of the GM's runs."""
        r = subprocess.run(["bash", "-c", script], cwd=self.root, env=self.env, capture_output=True, text=True)
        return r.stdout + r.stderr

    @unittest.skipUnless(Path("/proc/self/stat").exists(), "the chain guard reads /proc")
    def test_changes_chained_after_an_undo_are_refused_until_the_next_call(self):
        """A beat planned before the first tool call is the first instinct a regenerate warns about. After an
        undo, changes chained in the same shell are refused; reads aren't, and the next call goes through."""
        t1 = self.start_told()
        # an ordinary turn: chaining logs after turn new is fine
        out = self.shell(f"./gm turn new {t1} <<'END_TURN'\n::reply\nR0\n::her\nmsg A\nEND_TURN\n"
                         "./gm log note 'planned beat one'")
        self.assertNotIn("✗", out)
        self.assertIn("planned beat one", self.log_text())
        # she regenerates: the GM chains the beat it planned before reading the ↺ line
        out = self.shell(f"./gm turn new {t1} <<'END_TURN'\n::reply\nR0\n::her\nmsg A\nEND_TURN\n"
                         "./gm log note 'planned beat two'; ./gm roll sway --pos risky --eff standard --stakes x; "
                         "./gm scene --time midnight 'moved'; ./gm clock new 'Watch' 4; ./gm prep; ./gm clock; "
                         "./gm recall beat")
        self.assertIn("↺ She regenerated your reply", out)
        self.assertEqual(out.count("✗ Not done: "), 4, out)
        self.assertIn("✗ Not done: ./gm log note 'planned beat two'", out)  # it says which, so a veto isn't lost
        self.assertIn("✗ Not done: ./gm roll sway --pos risky", out)
        log = self.log_text()
        self.assertNotIn("planned beat", log)
        self.assertNotIn("SWAY", log)
        self.assertNotIn("midnight", self.path("game/now.md").read_text())
        # the next call is a new shell: it goes through
        out = self.shell("./gm log note 'decided after reading'; ./gm roll sway --pos risky --eff standard --stakes x")
        self.assertNotIn("✗", out)
        self.assertIn("decided after reading", self.log_text())
        self.assertIn("SWAY", self.log_text())
        # and it can be switched off
        self.env["DEEM_CHAIN_GUARD"] = "off"
        out = self.shell(f"./gm turn new {self.turn_before(self.latest_told())} <<'END_TURN'\n::reply\nR0\n::her\nmsg A\n"
                         "END_TURN\n./gm log note 'unguarded'")
        self.assertIn("↺", out)
        self.assertIn("unguarded", self.log_text())

    def test_told_regenerate_caught_from_the_words_when_the_id_is_stale(self):
        """An id from ./gm resume or a summary can be the very turn she regenerated. The words handed over
        give it away: the same previous reply and the same message that opened it."""
        t1 = self.start_told()
        t2, _ = self.told(t1, "msg A", reply="R0")
        self.gm("log", "note", "first attempt at A")
        # she regenerates, and the GM wrongly passes t2, the newest on record
        t2b, out = self.told(t2, "msg A", reply="R0  ")  # spacing a copy changes doesn't matter
        self.assertIn("↺", out)
        self.assertNotIn("first attempt at A", self.log_text())
        self.assertEqual(self.transcript().count("msg A"), 1)
        self.gm("log", "note", "second attempt at A")
        # the next real turn hands over the new reply: nothing is undone
        t3, out = self.told(t2b, "msg B", reply="R1")
        self.assertNotIn("↺", out)
        self.assertIn("second attempt at A", self.log_text())
        # she sends the same words again as a new message: a different reply comes before them, so it stays
        self.gm("log", "note", "turn B happened")
        _, out = self.told(t3, "msg B", reply="R2")
        self.assertNotIn("↺", out)
        self.assertIn("turn B happened", self.log_text())

    def test_told_latest_after_compression(self):
        """When a summary dropped every id, ./gm turn new latest anchors on the newest turn on record, and
        her message alone tells whether that turn is the one she regenerated."""
        t1 = self.start_told()
        self.told(t1, "msg A", reply="R0")
        self.gm("log", "note", "attempt one")
        t2b, out = self.told("latest", stdin="::her\nmsg A\n")
        self.assertIn("↺", out)
        self.assertNotIn("attempt one", self.log_text())
        self.gm("log", "note", "attempt two")
        _, out = self.told("latest", stdin="::her\nmsg B\n")
        self.assertNotIn("↺", out)
        self.assertNotIn("No turn", out)
        self.assertIn("attempt two", self.log_text())
        self.assertIn("latest", self.gm("resume"))

    def test_told_start_again_undoes_the_whole_chat(self):
        self.set_up_game()
        self.told("start", "OOC: load")
        self.gm("session", "start")
        self.gm("log", "note", "loaded once")
        # she regenerates the load reply itself
        _, out = self.told("start", "OOC: load")
        self.assertIn("↺", out)
        self.assertFalse(self.path("game/history/logs/S01.md").exists())
        self.assertIn("saved", self.path("game/now.md").read_text())

    def test_told_turn_undo(self):
        t1 = self.start_told()
        t2, _ = self.told(t1, "I sit down.")
        self.gm("log", "note", "kept line")
        t3, _ = self.told(t2, "I light a cigarette.")
        self.gm("log", "note", "unwanted line")
        t4, _ = self.told(t3, "OOC: scratch that last beat, she doesn't smoke")
        out = self.gm("turn", "undo")
        self.assertIn("I light a cigarette.", out)
        self.assertIn("kept line", self.log_text())
        self.assertNotIn("unwanted line", self.log_text())
        self.gm("log", "note", "no cigarette")
        self.assert_app_check_passes()
        # she regenerates that reply: undone back to where it began, which is after the scratched beat
        t4b, out = self.told(t3, "OOC: scratch that last beat, she doesn't smoke")
        self.assertIn("↺", out)
        self.assertNotIn("no cigarette", self.log_text())
        self.assertNotIn("unwanted line", self.log_text())
        self.assertIn("kept line", self.log_text())
        self.gm("turn", "undo")
        # going back further than the record reaches is refused
        self.assertIn("earlier turn(s)", self.gm("turn", "undo", "--turns", "9", code=1))
        # the next turn starts cleanly
        _, out = self.told(t4b, "I look around.")
        self.assertNotIn("⚠", out)
        self.assertIn("kept line", self.log_text())

    def test_told_play_keeps_github_three_turns_behind(self):
        prev = t1 = self.start_told()
        self.assert_app_check_passes()
        ids = {}
        for label in ["beat one", "beat two", "beat three", "beat four", "beat five"]:
            ids[label], _ = self.told(prev, f"{label}.")
            self.gm("log", "note", f"{label} line")
            self.gm("log", "note", f"{label} second line")
            self.assert_app_check_passes()
            prev = ids[label]
        subjects = sh(self.root, "git", "log", "--format=%s", "origin/main..HEAD").stdout.split("\n")
        self.assertEqual(len([x for x in subjects if x.startswith("turn S1")]), 4)
        self.assertIn("beat one line", self.remote_log())
        self.assertNotIn("beat two line", self.remote_log())
        # regenerating the latest reply is purely local
        remote = self.remote_sha()
        _, out = self.told(ids["beat four"], "beat five.")
        self.assertIn("↺", out)
        self.assertNotIn("beat five", self.log_text())
        self.assertEqual(self.remote_sha(), remote)
        self.assertNotIn("undo", sh(self.root, "git", "log", "--format=%s").stdout)
        self.assert_app_check_passes()
        # going back over a turn GitHub already has: the undo is committed on top, never rewritten
        _, out = self.told(t1, "beat one, differently.")
        self.assertIn("↺", out)
        # the undo is committed on top; the new turn's transcript lines then go in a turn commit after it
        self.assertEqual(sh(self.root, "git", "log", "-2", "--format=%s").stdout.split("\n")[1],
                         "checkpoint S1: undo replaced turns")
        self.assertNotIn("beat one line", self.log_text())
        self.assert_app_check_passes()

    # -- the transcript, recorded by ./gm turn new
    def transcript(self, n=1, root=None):
        p = (root or self.root) / f"game/history/transcripts/S{n:02d}.md"
        return p.read_text() if p.exists() else ""

    def turn_order(self, text):
        return re.findall(r"(?m)^### (Player|GM) · ", text)

    def test_told_transcript_records_each_turn(self):
        t1 = self.start_told()
        self.assertEqual(self.transcript(), "")  # the load message came before the session opened
        t2, out = self.told(t1, '"Gin," I say.', reply="OOC: Loaded.\n\n— Day 1 —\n\nThe bar is quiet.")
        self.assertIn("recorded your previous reply and her message", out)
        tricky = ("The bartender nods.\n### GM · not a header\n> GAP: not a gap\n<<<<<<< not a conflict\n"
                  "Costs $5, `cash` only.")
        t3, _ = self.told(t2, "I pay.\n\nThen I wait.", reply=tricky)
        text = self.transcript()
        self.assertEqual(self.turn_order(text), ["GM", "Player", "GM", "Player"])
        self.assertIn("The bar is quiet.\n\n### Player", text)
        self.assertIn('"Gin," I say.', text)
        self.assertIn(" ### GM · not a header", text)
        self.assertIn(" > GAP: not a gap", text)
        self.assertIn("Costs $5, `cash` only.", text)
        self.assertIn("I pay.\n\nThen I wait.", text)
        self.assertNotIn("OOC: load", text)
        self.assertIn("gaps: 0", text)
        self.assertNotIn("\n> GAP", text)
        out = self.gm("transcript", "tail", "--n", "2")
        self.assertIn("I pay.", out)
        self.assertIn("The bartender nods.", out)
        self.assertIn("as play goes", self.gm("transcript", "sync"))
        self.assert_app_check_passes()

    def test_told_transcript_follows_regenerates_and_edits(self):
        t1 = self.start_told()
        t2, _ = self.told(t1, "msg A", reply="opening")
        t3, _ = self.told(t2, "msg B", reply="reply to A")
        self.gm("log", "note", "first attempt at B")
        # she regenerates the reply to B: the new attempt hands over the same words, which go in once
        t3b, out = self.told(t2, "msg B", reply="reply to A")
        self.assertIn("↺", out)
        text = self.transcript()
        self.assertEqual(text.count("reply to A"), 1)
        self.assertEqual(text.count("msg B"), 1)
        # the reply she kept is the one the next turn records; the replaced one never went in
        t4, _ = self.told(t3b, "msg C", reply="reply to B, second attempt")
        text = self.transcript()
        self.assertEqual(self.turn_order(text), ["GM", "Player"] * 3)
        self.assertIn("reply to B, second attempt", text)
        # she edits msg B: that turn and every later one come out, and the edited one goes in
        _, out = self.told(t2, "msg B, edited", reply="reply to A")
        self.assertIn("↺", out)
        text = self.transcript()
        self.assertNotIn("msg B\n", text)
        self.assertNotIn("second attempt", text)
        self.assertNotIn("msg C", text)
        self.assertIn("msg B, edited", text)
        self.assertEqual(self.turn_order(text), ["GM", "Player"] * 2)
        self.assert_app_check_passes()

    def test_told_transcript_marks_what_wasnt_handed_over(self):
        t1 = self.start_told()
        t2, out = self.told(t1, "msg A", stdin="::her\nmsg A\n")
        self.assertIn("⚠ Transcript: your previous reply wasn't recorded", out)
        t3, out = self.told(t2, "msg B", stdin="")
        self.assertIn("your previous reply and her message weren't recorded", out)
        _, out = self.told(t3, "msg C", stdin="msg C, unmarked\n")
        self.assertIn("taken as her message", out)
        text = self.transcript()
        self.assertEqual(len(re.findall(r"(?m)^> GAP:", text)), 3)
        self.assertIn("gaps: 3", text)
        self.assertIn("the GM's reply before her message of", text)
        self.assertIn("weren't recorded. Fill them in", text)
        self.assertIn("msg C, unmarked", text)
        self.assertIn("3 GAP line(s) for the save to fill", self.gm("status"))

    def test_told_transcript_in_a_new_chat_marks_the_gap_once(self):
        t1 = self.start_told()
        self.told(t1, "msg A", reply="opening")
        self.gm("checkpoint", "--now")
        # the session carries on in a new chat: a fresh clone, with no turns on record
        other = self.clone("chat-two")
        load = "::her\nOOC: load\n"
        out = self.gm("turn", "new", "start", root=other, input=load)
        self.assertIn("recorded her message", out)
        self.gm("session", "start", root=other)
        tid = re.search(r"Turn (T\d+-[a-z]{2}) begins", out).group(1)
        self.gm("turn", "new", tid, root=other, input="::reply\nwelcome back\n::her\nmsg B\n")
        text = self.transcript(root=other)
        self.assertEqual(text.count("continued in a new chat"), 1)
        self.assertEqual(self.turn_order(text), ["GM", "Player", "Player", "GM", "Player"])
        self.assertLess(text.index("continued in a new chat"), text.index("OOC: load"))
        # regenerating that chat's first reply takes its records out, and puts them back once
        self.gm("turn", "new", "start", root=other, input=load)
        self.gm("session", "start", root=other)
        text = self.transcript(root=other)
        self.assertEqual(text.count("continued in a new chat"), 1)
        self.assertNotIn("welcome back", text)

    def test_told_transcript_off(self):
        self.set_up_game()
        self.edit("game/campaign.md", "store_transcripts: yes", "store_transcripts: no")
        t1, _ = self.told("start", "OOC: load")
        self.gm("session", "start")
        _, out = self.told(t1, "msg A", reply="opening")
        self.assertIn("Transcripts are off", out)
        self.assertEqual(self.transcript(), "")

    def test_turn_new_isnt_needed_with_a_session_file(self):
        c, g = self.start_chat()
        out = c.run_out(c.player(g, "I sit."), self, "turn", "new", "T1-ab")
        self.assertIn("tracked automatically", out)
        self.assertFalse((self.root / ".git" / "deem" / "told.json").exists())


class Chat:
    """A fake Claude Code session file. Records carry ids and parents, so it forks the way the real one
    does when the player regenerates a reply or edits a message."""

    def __init__(self, path: Path):
        self.path, self.recs, self.last = path, [], None
        jsonl(path, [])

    def add(self, kind, parent, content, **kw):
        u = f"rec-{len(self.recs) + 1:04d}"
        self.recs.append({"type": kind, "uuid": u, "parentUuid": parent, "timestamp": ts(len(self.recs) + 1),
                          "message": {"content": content}, **kw})
        jsonl(self.path, self.recs)
        self.last = u
        return u

    def player(self, parent, text):
        return self.add("user", parent, [{"type": "text", "text": text}], turnOrigin="human")

    def call(self, parent):
        # Like the API, every tool call has its own id, so no two replies start the same way.
        return self.add("assistant", parent, [{"type": "tool_use", "id": f"toolu_{len(self.recs) + 1:04d}",
                                               "name": "Bash", "input": {"command": "./gm"}}])

    def reuse(self, uid):
        """Give the record just added the id `uid`: the app's ids are deterministic, so a new attempt can
        reuse an old attempt's."""
        self.recs[-1]["uuid"] = uid
        self.last = uid
        jsonl(self.path, self.recs)
        return uid

    def result(self, parent):
        return self.add("user", parent, [{"type": "tool_result", "content": "ok"}])

    def text(self, parent, text):
        return self.add("assistant", parent, [{"type": "text", "text": text}])

    def run_out(self, parent, test, *args):
        """The GM runs ./gm as a tool call under `parent`. Returns the output."""
        a = self.call(parent)
        out = test.gm(*args, code=None)
        self.result(a)
        return out

    def run(self, parent, test, *args):
        self.run_out(parent, test, *args)
        return self.last


class Parsing(unittest.TestCase):
    def test_front_matter_sections_and_text(self):
        sys.path.insert(0, str(REPO / "engine" / "tools"))
        import gm  # noqa: E402
        fm, body = gm.parse_front("---\nid: a-b\naka: [Al, 'Big Al']\nwhere:\nbroken line\n---\n# A\n## Now\nhi\n"
                                  "## Voice\n- \"one\"\n- \"two\"\n  continued\n")
        self.assertEqual(fm["aka"], ["Al", "Big Al"])
        self.assertEqual(fm["where"], "")
        self.assertEqual(len(fm["__bad__"]), 1)
        secs = dict(gm.parse_sections(body))
        self.assertEqual(secs["Now"], "hi")
        self.assertEqual(gm.bullets(secs["Voice"]), ['"one"', '"two" continued'])
        self.assertEqual(gm.slugify("Dr. Anne Pryor"), "dr-anne-pryor")
        self.assertEqual(gm.slugify("Sofia 'Sof' Delgado"), "sofia-sof-delgado")
        self.assertEqual(gm.slugify("Siobhán O'Brien"), "siobhan-obrien")
        self.assertEqual(gm.first_sentence("One. Two."), "One.")
        self.assertEqual(gm.first_sentence("Dr. Kit Marrow is tall. She isn't."), "Dr. Kit Marrow is tall.")
        self.assertEqual(gm.first_sentence("J. R. Hale runs it. Badly."), "J. R. Hale runs it.")

    def test_turn_text(self):
        sys.path.insert(0, str(REPO / "engine" / "tools"))
        import gm  # noqa: E402
        self.assertEqual(gm.parse_turn_text("::reply\n\n  Indented first line.\n\nSecond.  \n::her\nHi.\n\n"),
                         ("  Indented first line.\n\nSecond.", "Hi.", None))
        self.assertEqual(gm.parse_turn_text("::her\nHi.\n::reply\nYo.\n"), ("Yo.", "Hi.", None))
        self.assertEqual(gm.parse_turn_text(""), ("", "", None))
        self.assertEqual(gm.parse_turn_text("::reply \r\nYo.\r\n::her\r\nHi.\r\n")[:2], ("Yo.", "Hi."))
        reply, her, problem = gm.parse_turn_text("just words\n")
        self.assertEqual((reply, her), ("", "just words"))
        self.assertIn("taken as her message", problem)
        self.assertIn("left out", gm.parse_turn_text("stray\n::her\nHi.\n")[2])
        self.assertEqual(gm.parse_turn_text("::her\nsays ::her mid-line\n")[1], "says ::her mid-line")
        self.assertEqual(gm._quoted_turn("### GM · x\n> GAP: y\n=======\nok"), " ### GM · x\n > GAP: y\n =======\nok")


if __name__ == "__main__":
    unittest.main()
