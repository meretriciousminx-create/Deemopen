#!/usr/bin/env python3
"""gm: the Deembase game-master tool.

Run from the repo root as ./gm <command>, or python3 engine/tools/gm.py <command>.
Standard library only (Python 3.8+). ./gm help lists every command.

The tool reads the game in game/ (cards, now, campaign, history) and does the
bookkeeping a GM shouldn't do from memory: scene prep, who-knows-what, searching
canon and transcripts, name collisions, dice, the session log, and saving to git.
"""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import glob
import hashlib
import json
import os
import random
import re
import shlex
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

# --------------------------------------------------------------------------- paths


def _find_root() -> Path:
    env = os.environ.get("DEEM_ROOT")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parents[2]


ROOT = _find_root()
GAME = ROOT / "game"
ENGINE = ROOT / "engine"
TEMPLATES = ENGINE / "templates"
PLAYER = ENGINE / "player.md"
NOW = GAME / "now.md"
CAMPAIGN = GAME / "campaign.md"
BOOT = GAME / "boot.md"
INDEX = GAME / "history" / "index.md"
NAMES = GAME / "canon" / "names.md"
DEEMBASE_URL = "https://github.com/meretriciousminx-create/Deembase"
ENGINE_PATHS = ["engine", "README.md", "CLAUDE.md", "gm", ".github", ".gitignore", ".gitattributes"]
AUTO_CHECKPOINT_DEFAULT_MINUTES = 20

# --------------------------------------------------------------------------- schema

# type: (folder under game/, title field, required front matter)
TYPES = {
    "pc": ("canon/pcs", "name", ("id", "type", "name", "action_set", "status")),
    "npc": ("canon/cast", "name", ("id", "type", "name", "tier", "status")),
    "fact": ("canon/facts", "title", ("id", "type", "title", "scope")),
    "place": ("canon/places", "name", ("id", "type", "name")),
    "faction": ("canon/factions", "name", ("id", "type", "name", "status")),
    "thread": ("canon/threads", "name", ("id", "type", "name", "status")),
    "item": ("canon/items", "name", ("id", "type", "name")),
    "doc": ("canon/documents", "title", ("id", "type", "title")),
    "lore": ("canon/world", "title", ("id", "type", "title")),
}
TEMPLATE_FILE = {"doc": "document.md"}
FREEFORM_TYPES = {"lore"}
TYPE_ALIASES = {
    "pc": "pc", "pcs": "pc", "player": "pc",
    "npc": "npc", "npcs": "npc", "cast": "npc", "character": "npc", "person": "npc",
    "fact": "fact", "facts": "fact", "secret": "fact",
    "place": "place", "places": "place", "location": "place",
    "faction": "faction", "factions": "faction", "group": "faction",
    "thread": "thread", "threads": "thread",
    "item": "item", "items": "item", "object": "item",
    "doc": "doc", "docs": "doc", "document": "doc", "documents": "doc",
    "lore": "lore", "world": "lore",
}
ENUMS = {
    ("pc", "status"): {"active", "retired", "dead"},
    ("pc", "action_set"): {"blades", "scum"},
    ("npc", "tier"): {"principal", "recurring", "minor"},
    ("npc", "status"): {"active", "dormant", "gone", "dead"},
    ("fact", "scope"): {"public", "secret", "gm"},
    ("faction", "status"): {"active", "dormant", "gone"},
    ("thread", "status"): {"active", "dormant", "resolved"},
}
KNOWER_TYPES = {"pc", "npc", "faction"}
PEOPLE_TYPES = {"pc", "npc"}
ACTION_SETS = {
    "blades": {
        "insight": ["hunt", "study", "survey", "tinker"],
        "prowess": ["finesse", "prowl", "skirmish", "wreck"],
        "resolve": ["attune", "command", "consort", "sway"],
    },
    "scum": {
        "insight": ["doctor", "hack", "rig", "study"],
        "prowess": ["helm", "scramble", "scrap", "skulk"],
        "resolve": ["attune", "command", "consort", "sway"],
    },
}
POSITIONS = ["controlled", "risky", "desperate"]
EFFECTS = ["limited", "standard", "great"]
NOW_STATUSES = {"blank", "saved", "in-play"}
COMMON_KEYS = {"id", "type", "aka", "updated"}
KNOWLEDGE_SECTIONS = {"known by", "suspected by", "pointedly unaware"}
ADD_ONLY_SECTIONS = {"voice", "known by", "suspected by", "special abilities", "history"}
CAMPAIGN_KEEP_SECTIONS = {"rulings", "vetoes", "content"}
HISTORY_DIRS = (
    "game/history/sessions/",
    "game/history/transcripts/",
    "game/history/logs/",
    "game/history/scrapped/",
)
HISTORY_FM_KEYS = ("exported_until", "seen_until", "gaps", "source", "save", "title", "days", "chat", "chats")
LOG_KINDS = {
    "scene": "a new scene (./gm scene does this and updates now.md)",
    "fact": "something became true or came out",
    "knows": "who learned what, and how: `kit-marrow: nova-is-the-mask — saw her unmask (S3.2)`",
    "suspects": "who now suspects what, and why",
    "quote": "a line worth keeping: `Kit: \"You owe me a window.\" (S3.2)`",
    "invent": "new canon you made up (name, place, fact)",
    "ruling": "a player ruling, correction or retcon",
    "veto": "something the player told you to stop doing",
    "sop": "a standing procedure the player stated for the PC",
    "gear": "gear gained, lost, given away, stored",
    "money": "money spent or received, with the new balance",
    "harm": "injuries and conditions (./gm harm does this)",
    "resist": "she resisted a consequence with special armor (./gm resist does this)",
    "breather": "a breather: armor refreshed, harm healed (./gm breather does this)",
    "clock": "a clock ticked",
    "move": "someone went somewhere",
    "npc": "a new person appeared",
    "name": "a name used in passing (burned at once in canon/names.md)",
    "ding": "advancement",
    "roll": "a roll (./gm roll logs these itself)",
    "note": "anything else worth keeping",
}
TITLE_WORDS = {
    "dr", "mr", "mrs", "ms", "miss", "mx", "sir", "dame", "lady", "lord", "the", "of", "and",
    "agent", "officer", "senator", "sen", "rep", "judge", "prof", "professor", "captain", "capt",
    "sgt", "sergeant", "detective", "det", "father", "mother", "sister", "brother", "aunt",
    "uncle", "nana", "grandma", "grandpa", "big", "little", "old", "young", "jr", "sr", "ii",
    "iii", "saint", "st", "pastor", "reverend", "rev", "president", "vice", "chief", "director",
    "coach", "nurse", "doc", "madam", "madame", "general", "gen", "colonel", "col", "major",
}
ABBREVIATIONS = {
    "dr", "mr", "mrs", "ms", "mx", "st", "jr", "sr", "prof", "sen", "rep", "gov", "lt", "sgt", "capt",
    "col", "gen", "vs", "etc", "no", "mt", "ft", "ave", "inc", "co", "corp", "dept", "approx", "e.g", "i.e",
}

ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FM_RE = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.S)
H2_RE = re.compile(r"^##(?!#)\s+(.+?)\s*#*\s*$")
H3_RE = re.compile(r"^###(?!#)\s+(.+?)\s*#*\s*$")
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
EDGE_RE = re.compile(r"^(?P<who>group:[^:]+|public|[A-Za-z0-9][A-Za-z0-9-]*)\s*:\s*(?P<note>.*)$")
SCENE_REF_RE = re.compile(r"\bS(\d+)\.(\d+)\b")
ANY_REF_RE = re.compile(r"\bS\d+(?:\.\d+)?\b|backstory", re.I)
SCENE_HEAD_RE = re.compile(r"^###\s+S(\d+)\.(\d+)\b")
TURN_HEAD_RE = re.compile(r"(?m)^### (Player|GM) · ")
PLACEHOLDER_RE = re.compile(
    r"\b(?:TODO|TBD|FIXME)\b|\[details\]|\bas before\b|\bsee above\b|\bsame as (?:above|before)\b|\bunchanged\b",
    re.I,
)


class GMError(Exception):
    """A problem the GM needs to fix; printed without a traceback."""


# --------------------------------------------------------------------------- text utils


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def rel(path) -> str:
    try:
        return Path(path).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"['’‘`]", "", s.lower())
    s = re.sub(r"[^\w\s-]", " ", s).replace("_", " ")
    return re.sub(r"\s+", " ", s).strip()


def fold(s: str) -> str:
    """Lowercase, accents and apostrophes removed: for searching."""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"['’‘`]", "", s.lower())


def slugify(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", norm(s)).strip("-")
    return s or "untitled"


def clean(text: str) -> str:
    return COMMENT_RE.sub("", text or "").strip()


def one_line(text: str) -> str:
    return " ".join(clean(text).split())


def first_sentence(text: str, limit: int = 220) -> str:
    t = one_line(text)
    cut = len(t)
    for m in re.finditer(r"[.!?]+[\"'”’)]*(?=\s|$)", t):
        if m.group(0).startswith("."):
            w = re.search(r"([A-Za-z.]+)$", t[:m.start()])
            word = (w.group(1) if w else "").lower().rstrip(".")
            if word in ABBREVIATIONS or re.fullmatch(r"[a-z]", word):
                continue
        cut = m.end()
        break
    s = t[:cut].strip()
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def shorten(text: str, limit: int) -> str:
    t = one_line(text)
    return t if len(t) <= limit else t[: limit - 1].rstrip() + "…"


def indent(text: str, pad: str = "  ") -> str:
    return "\n".join(pad + line if line.strip() else line for line in text.splitlines())


def to_int(v, default=0) -> int:
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return default


def listify(v) -> list:
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    if v is None or str(v).strip() == "":
        return []
    return [x.strip() for x in str(v).split(",") if x.strip()]


def utc_iso() -> str:
    t = dt.datetime.now(dt.timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)


def chat_link(v: str) -> str:
    v = (v or "").strip()
    if UUID_RE.fullmatch(v):
        return f"https://claude.ai/chat/{v}"
    return v


def chat_key(v) -> str:
    """A chat id or link reduced to its id, so the same chat written two ways compares equal."""
    v = str(v or "").strip()
    m = UUID_RE.search(v)
    return m.group(0).lower() if m else v.lower().rstrip("/")


def session_number(updated) -> int:
    m = re.match(r"S(\d+)", str(updated or ""))
    return int(m.group(1)) if m else -1


# --------------------------------------------------------------------------- markdown cards


def _strip_quotes(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        return s[1:-1]
    return s


def parse_value(v: str):
    v = v.strip()
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        return [_strip_quotes(x) for x in inner.split(",") if x.strip()] if inner else []
    return _strip_quotes(v)


def parse_front(text: str):
    """(front matter dict, body). Lines without a colon are kept in fm['__bad__'] for validate."""
    m = FM_RE.match(text)
    if not m:
        return {}, text
    fm, bad = {}, []
    for n, line in enumerate(m.group(1).splitlines(), 2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            bad.append(f"line {n}: {line.strip()!r}")
            continue
        k, v = line.split(":", 1)
        fm[k.strip()] = parse_value(v)
    if bad:
        fm["__bad__"] = bad
    return fm, text[m.end():]


def format_value(v) -> str:
    if isinstance(v, list):
        return "[" + ", ".join(str(x) for x in v) + "]"
    return "" if v is None else str(v)


def set_front(path: Path, changes: dict):
    """Change front-matter keys in place, keeping order and everything else."""
    text = read(path)
    m = FM_RE.match(text)
    if not m:
        raise GMError(f"{rel(path)} has no front matter block (--- lines at the top)")
    out, done = [], set()
    for line in m.group(1).splitlines():
        k = line.split(":", 1)[0].strip() if ":" in line else None
        if k in changes:
            out.append(f"{k}: {format_value(changes[k])}".rstrip())
            done.add(k)
        else:
            out.append(line)
    for k, v in changes.items():
        if k not in done:
            out.append(f"{k}: {format_value(v)}".rstrip())
    write(path, "---\n" + "\n".join(out) + "\n---\n" + text[m.end():])


def parse_sections(body: str):
    """Ordered [(name, text)] for ## sections. Text before the first is '_top'."""
    secs = [["_top", []]]
    fence = False
    for line in body.split("\n"):
        if line.strip().startswith("```"):
            fence = not fence
        m = None if fence else H2_RE.match(line)
        if m:
            secs.append([m.group(1).strip(), []])
        else:
            secs[-1][1].append(line)
    return [(n, "\n".join(lines).strip("\n")) for n, lines in secs]


def subsection(text: str, name: str) -> str:
    """The body of a ### subsection inside a section's text."""
    out, on = [], False
    for line in text.split("\n"):
        m = H3_RE.match(line)
        if m:
            on = m.group(1).strip().lower() == name.lower()
            continue
        if on:
            out.append(line)
    return clean("\n".join(out))


def bullets(text: str) -> list:
    """Top-level bullet items of a block (continuation lines joined)."""
    items, cur = [], None
    for line in clean(text).split("\n"):
        m = re.match(r"^( ?)[-*]\s+(.*)$", line)
        if m:
            if cur is not None:
                items.append(cur)
            cur = m.group(2).strip()
        elif cur is not None and line.strip() and not line.lstrip().startswith("#"):
            cur += " " + line.strip()
        elif cur is not None:
            items.append(cur)
            cur = None
    if cur is not None:
        items.append(cur)
    return [i for i in items if i]


def _find_heading(lines, name, pattern=H2_RE, start=0, end=None):
    end = len(lines) if end is None else end
    for i in range(start, end):
        m = pattern.match(lines[i])
        if m and m.group(1).strip().lower() == name.lower():
            return i
    return None


def _block_end(lines, i, patterns):
    for j in range(i + 1, len(lines)):
        if any(p.match(lines[j]) for p in patterns):
            return j
    return len(lines)


def insert_bullet(path: Path, section: str, line: str, before: str = "History"):
    """Append a bullet to a ## section (or ## Parent/### Sub); create the section if missing."""
    lines = read(path).split("\n")
    bullet = line if re.match(r"^\s*[-*]\s", line) else f"- {line}"
    parent, _, sub = section.partition("/")
    idx = _find_heading(lines, parent)
    if idx is None:
        ins = _find_heading(lines, before) if before else None
        ins = len(lines) if ins is None else ins
        block = [f"## {parent}"] + ([f"### {sub}"] if sub else []) + [bullet, ""]
        if ins > 0 and lines[ins - 1].strip():
            block = [""] + block
        lines[ins:ins] = block
    else:
        end = _block_end(lines, idx, [H2_RE])
        if sub:
            sidx = _find_heading(lines, sub, H3_RE, idx + 1, end)
            if sidx is None:
                k = end
                while k > idx + 1 and not lines[k - 1].strip():
                    k -= 1
                lines[k:k] = [f"### {sub}", bullet]
                write(path, "\n".join(lines))
                return
            idx, end = sidx, _block_end(lines, sidx, [H2_RE, H3_RE])
        k = end
        while k > idx + 1 and not lines[k - 1].strip():
            k -= 1
        lines[k:k] = [bullet]
    write(path, "\n".join(lines))


def set_section(path: Path, section: str, text: str):
    """Replace a ## section's body (keeping its guidance comment), or add the section."""
    lines = read(path).split("\n")
    idx = _find_heading(lines, section)
    body = text.strip().split("\n")
    if idx is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines += [f"## {section}"] + body + [""]
    else:
        end = _block_end(lines, idx, [H2_RE])
        j = idx + 1
        if j < end and lines[j].lstrip().startswith("<!--"):
            while j < end and "-->" not in lines[j]:
                j += 1
            j += 1
        lines[j:end] = body + [""]
    write(path, "\n".join(lines))


_SCHEMA = {}


def template_schema(t: str):
    """(front-matter keys, lowercase section names) from the type's template."""
    if t not in _SCHEMA:
        p = TEMPLATES / TEMPLATE_FILE.get(t, f"{t}.md")
        keys, secs = set(), set()
        if p.exists():
            fm, body = parse_front(read(p))
            keys = {k for k in fm if k != "__bad__"}
            secs = {n.lower() for n, _ in parse_sections(body) if n != "_top"}
        _SCHEMA[t] = (keys, secs)
    return _SCHEMA[t]


class Entity:
    def __init__(self, path: Path, fm: dict, sections: list, text: str, folder_type: str = ""):
        self.path, self.fm, self.sections, self.text = path, fm, sections, text
        self.type = str(fm.get("type") or folder_type)
        self.id = str(fm.get("id") or path.stem)
        title_field = TYPES.get(self.type, (None, "name"))[1]
        self.name = str(fm.get(title_field) or fm.get("name") or fm.get("title") or self.id)
        self.aka = listify(fm.get("aka"))
        self._secs = {n.lower(): t for n, t in sections}

    @classmethod
    def load(cls, path: Path, folder_type: str = ""):
        text = read(path)
        fm, body = parse_front(text)
        return cls(path, fm, parse_sections(body), text, folder_type)

    def sec(self, *names) -> str:
        for n in names:
            t = self._secs.get(n.lower())
            if t is not None:
                return clean(t)
        return ""

    def items(self, *names) -> list:
        return bullets(self.sec(*names))

    def labels(self) -> list:
        return [self.name, *self.aka, self.id]

    def status(self) -> str:
        return str(self.fm.get("status") or "")

    def updated(self) -> int:
        return session_number(self.fm.get("updated"))


class World:
    """Every card in game/canon, loaded and indexed."""

    def __init__(self):
        self.entities: dict = {}
        self.all: list = []
        self.errors: list = []
        for t, (folder, _, _) in TYPES.items():
            d = GAME / folder
            if not d.is_dir():
                continue
            for p in sorted(d.glob("*.md")):
                if p.name.startswith(("_", ".")) or p.name.lower() == "readme.md":
                    continue
                e = Entity.load(p, t)
                self.all.append(e)
                if e.id in self.entities:
                    self.errors.append(f"duplicate id {e.id!r}: {rel(p)} and {rel(self.entities[e.id].path)}")
                else:
                    self.entities[e.id] = e

    def of(self, *types) -> list:
        return [e for e in self.all if e.type in types]

    def get(self, id_):
        return self.entities.get(str(id_ or "").strip())

    def pcs(self) -> list:
        pcs = self.of("pc")
        active = [p for p in pcs if p.status() in ("", "active")]
        return active or pcs

    def find(self, query: str, types=None, fuzzy: bool = True) -> list:
        pool = [e for e in self.entities.values() if not types or e.type in types]
        q, qs = norm(query), slugify(query)
        hits = [e for e in pool if e.id in (query, qs)]
        if hits:
            return hits
        hits = [e for e in pool if any(norm(x) == q for x in (e.name, *e.aka))]
        if hits:
            return hits
        qt = set(q.split())
        hits = [e for e in pool if qt and qt <= set(" ".join(norm(x) for x in e.labels()).replace("-", " ").split())]
        if hits or not fuzzy:
            return hits
        hits = [e for e in pool if q and any(q in norm(x) for x in e.labels())]
        if hits:
            return hits
        scored = {}
        for e in pool:
            for label in e.labels():
                parts = [norm(label)] + (norm(label).replace("-", " ").split() if " " not in q else [])
                for part in parts:
                    r = difflib.SequenceMatcher(None, q, part).ratio()
                    if r >= 0.75:
                        scored[e.id] = max(scored.get(e.id, 0), r)
        return [self.entities[i] for i, _ in sorted(scored.items(), key=lambda kv: -kv[1])]

    def one(self, query: str, types=None, what: str = "card", strict: bool = False):
        """Resolve a name or id to one card. strict (for anything that writes) allows only an
        exact id, an exact name/aka, or a whole-word match: never a guess."""
        hits = self.find(query, types, fuzzy=not strict)
        if not hits:
            sugg = self.find(query, types, fuzzy=True)[:3] if strict else []
            hint = (" Did you mean: " + ", ".join(f"{e.name} ({e.id})" for e in sugg) + "?") if sugg else \
                f" Try ./gm list, or ./gm recall {query!r}."
            raise GMError(f"No {what} matches {query!r}.{hint}")
        if len(hits) > 1:
            people = [e for e in hits if e.type in PEOPLE_TYPES]
            if len(people) == 1:
                return people[0]
            q = norm(query)
            starts = [e for e in (people or hits) if any(norm(x).startswith(q) for x in (e.name, *e.aka))]
            if len(starts) == 1:
                return starts[0]
            opts = ", ".join(f"{e.name} ({e.id})" for e in hits[:8])
            raise GMError(f"{query!r} matches more than one {what}: {opts}. Use the id.")
        return hits[0]


def fact_edges(fact: Entity, section: str) -> list:
    """[(who, note)] from a fact's Known by / Suspected by / Pointedly unaware section."""
    out = []
    for it in fact.items(section):
        m = EDGE_RE.match(it)
        if m:
            who = m.group("who")
            out.append((who if who.startswith("group:") else who.lower(), m.group("note").strip()))
        else:
            out.append(("?", it))
    return out


def _edge_table(edges) -> tuple:
    table, bad = {}, []
    for who, note in edges:
        if who == "?":
            bad.append(note)
        elif who in table:
            table[who] += " / " + note
        else:
            table[who] = note
    return table, bad


class Knowledge:
    def __init__(self, world: World):
        self.world = world
        self.facts = world.of("fact")
        self.knowers, self.suspecters, self.unaware, self.malformed = {}, {}, {}, {}
        for f in self.facts:
            kt, kb = _edge_table(fact_edges(f, "Known by"))
            st, sb = _edge_table(fact_edges(f, "Suspected by"))
            ut, ub = _edge_table(fact_edges(f, "Pointedly unaware"))
            self.knowers[f.id], self.suspecters[f.id], self.unaware[f.id] = kt, st, ut
            self.malformed[f.id] = kb + sb + ub
        self.members = {}
        for fac in world.of("faction"):
            for it in fac.items("People"):
                m = EDGE_RE.match(it)
                if m and world.get(m.group("who").lower()):
                    self.members.setdefault(m.group("who").lower(), []).append(fac.id)

    def scope(self, f) -> str:
        return str(f.fm.get("scope") or "secret").strip().lower()

    def hidden(self, f) -> bool:
        """Not common knowledge. Only scope `public` (or a `public` knower line) makes a fact common
        knowledge; any other scope, including a typo, counts as secret. Fail closed."""
        return self.scope(f) != "public" and "public" not in self.knowers[f.id]

    def gm_only(self, f) -> bool:
        """A GM-only truth that nobody in the world knows (yet)."""
        return self.scope(f) == "gm" and not self.knowers[f.id]

    def knows(self, who: str, f) -> bool:
        return not self.hidden(f) or who in self.knowers[f.id]

    def suspects(self, who: str, f) -> bool:
        return who in self.suspecters[f.id]

    def about(self, f) -> set:
        return set(listify(f.fm.get("about")))

    def known_by(self, who: str):
        known = [(f, self.knowers[f.id][who]) for f in self.facts if self.hidden(f) and who in self.knowers[f.id]]
        susp = [(f, self.suspecters[f.id][who]) for f in self.facts
                if self.hidden(f) and who in self.suspecters[f.id] and who not in self.knowers[f.id]]
        return known, susp

    def rank(self, f, subject: str, others: set, pcs_here: set, place_id=None):
        """How much a hidden fact matters in this scene; lower is more urgent. None: it doesn't.
        0  someone here knows it (a PC counts), and it's about someone here or the subject
        1  someone else here (not a PC) knows it: they could say it
        2  it's about someone here or the subject, though nobody here knows it
        3  it's about this place
        4  only a PC here knows it, and it's about no one here (shown as a count)"""
        k, ab = set(self.knowers[f.id]), self.about(f)
        about_here = bool(ab & (others | pcs_here)) or bool(subject and subject in ab)
        if about_here and k & (others | pcs_here):
            return 0
        if k & others:
            return 1
        if about_here:
            return 2
        if place_id and place_id in ab:
            return 3
        if k & pcs_here:
            return 4
        return None

    def blind_spots(self, who: str, present_npcs: set, pcs_here: set, place_id=None) -> list:
        """(rank, fact, holders here, their factions that know) for hidden facts `who` doesn't know.
        A fact their own faction knows ranks high: they could plausibly have heard, so it needs a ruling.
        GM-only truths nobody knows are left out: nobody can act on them (prep lists them separately)."""
        out = []
        others = present_npcs - {who}
        for f in self.facts:
            if not self.hidden(f) or self.gm_only(f) or who in self.knowers[f.id] or self.suspects(who, f):
                continue
            facs = [fid for fid in self.members.get(who, []) if fid in self.knowers[f.id]]
            r = self.rank(f, who, others, pcs_here, place_id)
            if facs:
                r = 1 if r is None else min(r, 1)
            if r is None:
                continue
            holders = [i for i in self.knowers[f.id] if i in (others | pcs_here)]
            out.append((r, f, holders, facs))
        out.sort(key=lambda x: (x[0], -x[1].updated(), x[1].name.lower()))
        return out


def fmt_knower(w: World, who: str) -> str:
    if who == "public":
        return "everyone (public)"
    if who.startswith("group:"):
        return f"{who[6:].strip()} (group)"
    e = w.get(who)
    return e.name if e else who


def name_of(world: World, value) -> str:
    """The card's name if `value` is an id, else the value as written."""
    v = str(value or "").strip()
    e = world.get(v)
    return e.name if e else v


# --------------------------------------------------------------------------- now / campaign


def read_card_file(path: Path):
    if not path.exists():
        raise GMError(f"{rel(path)} is missing. Is this a Deembase repo? (root: {ROOT})")
    text = read(path)
    fm, body = parse_front(text)
    return fm, dict((n.lower(), t) for n, t in parse_sections(body)), text


def read_now():
    fm, secs, _ = read_card_file(NOW)
    return fm, secs


def read_campaign():
    fm, secs, _ = read_card_file(CAMPAIGN)
    return fm, secs


def session_file(n: int) -> Path:
    return GAME / "history" / "sessions" / f"S{n:02d}.md"


def log_file(n: int) -> Path:
    return GAME / "history" / "logs" / f"S{n:02d}.md"


def transcript_file(n: int) -> Path:
    return GAME / "history" / "transcripts" / f"S{n:02d}.md"


def numbered(folder: Path) -> list:
    """S*.md files in a folder, sorted by session number (S99 before S100)."""
    files = [p for p in folder.glob("S*.md") if re.fullmatch(r"S\d+\.md", p.name)]
    return sorted(files, key=lambda p: int(p.stem[1:]))


def open_session():
    """(session number, log path) if a session is in play, else (None, None)."""
    fm, _ = read_now()
    if fm.get("status") != "in-play":
        return None, None
    n = to_int(fm.get("session"))
    return n, log_file(n)


def engine_version() -> str:
    p = ENGINE / "VERSION"
    return read(p).strip() if p.exists() else "?"


# --------------------------------------------------------------------------- git


def git(*args, check=True):
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise GMError(f"git {' '.join(args)} failed:\n{(r.stderr or r.stdout).strip()}")
    return r


def in_git() -> bool:
    return (ROOT / ".git").exists() and git("rev-parse", "--is-inside-work-tree", check=False).returncode == 0


def has_remote() -> bool:
    return in_git() and bool(git("remote", check=False).stdout.strip())


def current_branch() -> str:
    """The branch this clone works on. In play the HEAD is detached, and the branch is remembered."""
    b = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if b == "HEAD":
        b = git("config", "deem.branch", check=False).stdout.strip() or "main"
    return b


def git_dir() -> Path:
    d = Path(git("rev-parse", "--git-dir").stdout.strip())
    return d if d.is_absolute() else ROOT / d


_TAGS_FETCHED = False


def ensure_tags():
    """Fetch save tags (and enough history to reach them) once per run, if a remote exists."""
    global _TAGS_FETCHED
    if _TAGS_FETCHED or not has_remote():
        return
    _TAGS_FETCHED = True
    branch = current_branch()
    shallow = git("rev-parse", "--is-shallow-repository", check=False).stdout.strip() == "true"
    args = ["fetch", "-q", "--tags", "origin"]
    if shallow:
        args += ["--depth=1000", branch]
    git(*args, check=False)


def save_tags() -> list:
    """[(tag, date, subject)], newest first."""
    def listing():
        r = git("for-each-ref", "refs/tags/save-*", "--sort=-refname",
                "--format=%(refname:short)|%(creatordate:short)|%(contents:subject)", check=False)
        return [line.split("|", 2) for line in r.stdout.splitlines() if line.strip()]
    tags = listing()
    if not tags:
        ensure_tags()
        tags = listing()
    return tags


def last_save_tag():
    def describe():
        r = git("describe", "--tags", "--match", "save-*", "--abbrev=0", check=False)
        return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None
    tag = describe()
    if not tag:
        ensure_tags()
        tag = describe()
    return tag


SAVE_LINE_RE = re.compile(r"(?m)^(save-\d{4}) · ")


def tag_exists(tag: str) -> bool:
    return git("rev-parse", "-q", "--verify", f"refs/tags/{tag}", check=False).returncode == 0


def recover_save_tags(only: str = None) -> list:
    """Re-create save tags this clone is missing, from the save commits themselves: every save and
    rewind commit's message has a 'save-NNNN · ...' line. This covers a tag push that failed in a
    chat that's gone. Returns the tags made (local; ./gm push sends them)."""
    r = git("log", "-E", "--grep=^save-[0-9]{4} · ", "--format=%H%x1f%s%x1f%B%x1e", "HEAD", check=False)
    made = []
    for rec in r.stdout.split("\x1e"):
        parts = rec.strip("\n").split("\x1f", 2)
        if len(parts) != 3:
            continue
        sha, subject, body = parts
        m = SAVE_LINE_RE.search(body)
        if not m or (only and m.group(1) != only) or tag_exists(m.group(1)) or m.group(1) in made:
            continue
        git_tag(m.group(1), subject, target=sha)
        made.append(m.group(1))
    if made:
        print(f"(Re-created missing save tag{'s' if len(made) > 1 else ''} {', '.join(sorted(made))} from the save "
              "commit messages. ./gm push sends them to GitHub.)")
    return made


def last_save_ref():
    """The last save's tag: the one now.md's save number names. Before any save, the first commit.
    Refuses to guess otherwise: a wrong answer here would let discard throw away real saves."""
    if not in_git():
        return None
    nfm, _ = read_now()
    want = to_int(nfm.get("save"))
    if want > 0:
        tag = f"save-{want:04d}"
        if not tag_exists(tag):
            ensure_tags()
        if not tag_exists(tag):
            recover_save_tags(only=tag)
        if not tag_exists(tag):
            raise GMError(f"now.md says this game is at save {want}, but this clone can't find {tag}: not as a tag, "
                          "not on GitHub, and not in the history it has. In a shallow clone, fetch more history: "
                          f"git fetch --deepen=5000 origin {current_branch()}. Nothing was changed.")
        if git("merge-base", "--is-ancestor", tag, "HEAD", check=False).returncode != 0:
            raise GMError(f"{tag} isn't part of this branch's history, though now.md says it's the last save. "
                          "Someone saved from a different line of history. Stop and tell the player. Nothing was "
                          "changed.")
        return tag
    tag = last_save_tag()
    if tag:
        return tag
    r = git("rev-list", "--max-parents=0", "HEAD", check=False)
    roots = r.stdout.split()
    return roots[-1] if roots else None


def git_identity_args() -> list:
    name = git("config", "user.name", check=False).stdout.strip()
    email = git("config", "user.email", check=False).stdout.strip()
    args = []
    if not name:
        args += ["-c", "user.name=Deem GM"]
    if not email:
        args += ["-c", "user.email=gm@deembase.invalid"]
    return args


def trailer_file() -> Path:
    return git_dir() / "deem-trailers"


def stored_trailers() -> list:
    if not in_git():
        return []
    p = trailer_file()
    return [line for line in read(p).split("\n") if line.strip()] if p.exists() else []


def remember_trailers(lines):
    if in_git() and lines:
        write(trailer_file(), "\n".join(lines) + "\n")


def trailers_for(args) -> list:
    return list(getattr(args, "trailer", None) or []) or stored_trailers()


CONFLICT_START_RE = re.compile(r"(?m)^<{7}(?: .*)?\r?$")
CONFLICT_MID_RE = re.compile(r"(?m)^={7}\r?$")
CONFLICT_END_RE = re.compile(r"(?m)^>{7}(?: .*)?\r?$")


MARKER_LINE_RE = re.compile(r"(?m)^(?=<{7}(?: |\r?$)|={7}\r?$|>{7}(?: |\r?$))")


def defuse_markers(text: str) -> str:
    """Indent git-conflict-marker lines by one space. For quoted text (a chat turn showing a conflict),
    so it reads the same but is never mistaken for a real conflict."""
    return MARKER_LINE_RE.sub(" ", text)


def conflict_line(text: str):
    """The line where a git conflict block (<<<<<<< ... ======= ... >>>>>>>) starts, or None."""
    m = CONFLICT_START_RE.search(text)
    if not m:
        return None
    mid = CONFLICT_MID_RE.search(text, m.end())
    if not mid or not CONFLICT_END_RE.search(text, mid.end()):
        return None
    return text.count("\n", 0, m.start()) + 1


def files_with_conflict_markers(paths=None) -> list:
    """[(path, line)] for files (default: everything in game/) with git conflict markers left in them."""
    if paths is None:
        paths = [p for p in GAME.rglob("*") if p.is_file()] if GAME.is_dir() else []
    out = []
    for p in paths:
        try:
            data = Path(p).read_bytes()
        except OSError:
            continue
        if b"<<<<<<<" not in data:
            continue
        ln = conflict_line(data.decode("utf-8", "replace"))
        if ln:
            out.append((rel(p), ln))
    return out


def merge_in_progress() -> bool:
    return in_git() and ((git_dir() / "MERGE_HEAD").exists()
                         or bool(git("ls-files", "-u", check=False).stdout.strip()))


def refuse_mid_merge():
    if merge_in_progress():
        raise GMError("A git merge is half-done in this clone, so nothing can be committed. Finish it (fix the "
                      "files, git add them, git commit --no-edit) or undo it (git merge --abort).")


def git_commit(message: str, trailers=None, paths=("game",), amend: bool = False) -> bool:
    refuse_mid_merge()
    git("add", "-A", "--", *paths)
    if git("diff", "--cached", "--quiet", check=False).returncode == 0:
        return False
    staged = [ROOT / p for p in git("diff", "--cached", "--name-only", "-z", "--diff-filter=AMR").stdout.split("\0")
              if p.strip()]
    bad = files_with_conflict_markers(staged)
    if bad:
        git("reset", "-q", "--", *paths, check=False)
        raise GMError("Git conflict markers (<<<<<<< ======= >>>>>>>) are left in "
                      + ", ".join(f"{p}:{ln}" for p, ln in bad)
                      + ". Keep the right version and delete the markers (if a transcript is only quoting a "
                        "conflict, indent those lines by one space instead), then try again. Nothing was committed.")
    msg = message.rstrip() + "\n"
    if trailers:
        msg += "\n" + "\n".join(trailers) + "\n"
    r = subprocess.run(["git", "-C", str(ROOT), *git_identity_args(), "commit", "-q", *(["--amend"] if amend else []),
                        "-F", "-"], input=msg, capture_output=True, text=True)
    if r.returncode != 0:
        raise GMError(f"git commit failed:\n{(r.stderr or r.stdout).strip()}")
    return True


def git_tag(tag: str, message: str, target: str = "HEAD"):
    r = subprocess.run(["git", "-C", str(ROOT), *git_identity_args(), "tag", "-a", tag, target, "-m", message],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise GMError(f"git tag failed:\n{(r.stderr or r.stdout).strip()}")


def remote_guard() -> bool:
    """Refuse to write over work this clone doesn't have. Returns False when GitHub is unreachable."""
    if not has_remote():
        return False
    branch = current_branch()
    r = git("fetch", "-q", "origin", branch, check=False)
    if r.returncode != 0:
        print("⚠ Couldn't reach GitHub; working locally. Push later with ./gm push.")
        return False
    r = git("merge-base", "--is-ancestor", f"origin/{branch}", "HEAD", check=False)
    if r.returncode != 0:
        raise GMError(
            "GitHub has commits this clone doesn't have: another chat saved, or someone edited the repo on "
            f"GitHub. Nothing was changed. See them with: git log --oneline HEAD..origin/{branch} — then tell "
            "the player, and if she agrees, bring them in with ./gm sync.")
    return True


def git_push(tags=()):
    """Push the branch, then the save tags. Some setups refuse tag pushes (a git proxy, a policy).
    That isn't fatal: the save commits carry their numbers, and ./gm re-creates any missing save tag
    from its commit wherever it's needed. So only a failed branch push is an error."""
    branch = current_branch()
    git("push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    r = git("push", "-q", "--follow-tags", "origin", f"HEAD:refs/heads/{branch}",
            *[f"refs/tags/{t}" for t in tags], check=False)
    if r.returncode != 0:
        print("⚠ GitHub took the commit but not the save tag (this setup can't push tags). Nothing is lost: "
              "./gm re-creates the tag from the save commit wherever it's needed.")


def push_or_warn(tags=()) -> bool:
    try:
        git_push(tags)
        return True
    except GMError as ex:
        print(f"⚠ Committed locally, but the push to GitHub failed:\n{indent(str(ex))}\n"
              "  Until it's pushed, it exists only in this chat's workspace. Run ./gm push when GitHub is "
              "reachable, before this chat ends, and tell the player if it keeps failing.")
        return False


def remote_web_url() -> str:
    url = git("remote", "get-url", "origin", check=False).stdout.strip()
    m = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$", url)
    return f"https://github.com/{m.group(1)}" if m else ""


def is_deembase() -> bool:
    origin = git("remote", "get-url", "origin", check=False).stdout.strip().lower().rstrip("/")
    if origin.endswith(".git"):
        origin = origin[:-4]
    return origin.endswith("/deembase")


# --------------------------------------------------------------------------- rendering


def entity_header(e: Entity, w: World = None) -> str:
    bits = [e.type]
    for k in ("tier", "status", "scope"):
        if e.fm.get(k):
            bits.append(format_value(e.fm[k]))
    if e.fm.get("clock"):
        bits.append(f"clock {e.fm['clock']}")
    for k, label in (("where", "where"), ("holder", "held by"), ("last_seen", "last seen"), ("parent", "in")):
        v = e.fm.get(k)
        if v:
            target = w.get(v) if w else None
            bits.append(f"{label}: {target.name} [{target.id}]" if target else f"{label}: {format_value(v)}")
    aka = f" aka {', '.join(e.aka)}" if e.aka else ""
    return f"▸ {e.name} ({e.id}){aka} · " + " · ".join(bits)


def spread(items: list, n: int) -> list:
    """n items spaced evenly from first to last, in their order: range across a history, not just its end."""
    if n <= 0 or len(items) <= n:
        return list(items)
    if n == 1:
        return [items[-1]]
    return [items[round(i * (len(items) - 1) / (n - 1))] for i in range(n)]


def _bullet_text(line: str) -> str:
    return re.sub(r"^\s*[-*]\s+", "", line).strip()


def render_sections(e: Entity, names=None, skip=("History",), voice_cap=None, in_order=False,
                    drop=frozenset()) -> str:
    """Sections of a card. `names` picks which; with `in_order`, they come in that order rather than the
    card's. Voice keeps `voice_cap` lines, spread across the character's history. Lines in `drop` (bullet
    text) are left out: prep shows them elsewhere."""
    out = []
    wanted = [n.lower() for n in names] if names else None
    secs = [(n, t) for n, t in e.sections if n != "_top"]
    if in_order and wanted is not None:
        secs = sorted((s for s in secs if s[0].lower() in wanted), key=lambda s: wanted.index(s[0].lower()))
    for name, text in secs:
        if wanted is not None and name.lower() not in wanted:
            continue
        if any(name.lower() == s.lower() for s in skip):
            continue
        body = clean(text)
        if drop:
            body = "\n".join(ln for ln in body.split("\n") if _bullet_text(ln) not in drop).strip()
        if not body:
            continue
        if voice_cap and name.lower() == "voice":
            lines = body.split("\n")
            notes = [ln for ln in lines if not re.match(r"^\s*[-*]\s", ln)]
            quotes = [ln for ln in lines if re.match(r"^\s*[-*]\s", ln)]
            more = len(quotes) - voice_cap
            body = "\n".join(notes + spread(quotes, voice_cap)).strip()
            if more > 0:
                body += f"\n(a spread across their history; +{more} more: ./gm card {e.id})"
        out.append(f"{name}:\n{indent(body)}")
    return "\n".join(out)


# ---- people first
#
# Prep used to print an NPC's card in card order: Now (by then a recap of the plot) first, then Look and
# Character, Wants and the relationship, the newest eight voice lines, and a page of open loops and notes.
# It never showed the player's rulings about that person, which live in campaign.md. Across four games she
# asked about eighty times for characters to be kept authentic: people were written from their goals and the
# latest events, their newest register became their whole voice, and they drifted toward what she or her
# character wanted. So prep leads with the person: her word on them, then Character, Look and voice lines
# spread across their history. What's happening to them comes after, as their situation.

PERSON_SECTIONS = ["Character", "Look", "Voice"]
SITUATION_SECTIONS = ["Now", "Toward the PC", "Wants", "Open loops", "Last with the PC", "GM notes"]
NAME_SKIP = {
    "de", "di", "da", "del", "della", "du", "des", "la", "le", "van", "von", "der", "den", "of", "the", "and",
    "lord", "lady", "sir", "dame", "master", "mistress", "maitre", "maitresse", "madame", "monsieur",
    "mademoiselle", "father", "mother", "sister", "brother", "prince", "princess", "king", "queen", "emperor",
    "empress", "duke", "duchess", "count", "countess", "comte", "comtesse", "baron", "baroness", "marquis",
    "marquise", "captain", "marshal", "doctor", "mr", "mrs", "ms", "miss", "old", "young", "little", "saint",
    "abbot", "abbess", "prior", "prioress", "bishop", "primate", "his", "her", "highness", "majesty",
    "signora", "signore", "signor", "don", "donna", "frau", "herr", "director", "professor", "subject",
}
PEOPLE_RULE_RE = re.compile(r"authentic|flanderi[sz]|flatten|trope|archetyp|caricatur|one[- ]note|"
                            r"real (?:person|people)|textur|idealiz|saint|generic|romance[- ]novel|drift|"
                            r"whole people|detective", re.I)
CAST_FRAME = ("Write each person from who they are (her word on them, Character, Look, Voice) before what's "
              "happening to them. Their own nature and wants drive what they do: not the plot's needs, not the "
              "latest events, and not what she or her character is hoping for. Voice lines show their range; a "
              "habit or line from the card gets used at most once a scene.")


def _fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c))


def person_patterns(e: Entity) -> list:
    """Regexes that find a person mentioned in prose: their name, each aka (several words: any case; one word:
    as written), and the distinctive words of their name (Ettore, Brennan), never a title or particle."""
    pats, seen = [], set()

    def add(word, anycase):
        key = (word.lower() if anycase else word)
        if word and key not in seen:
            seen.add(key)
            pats.append(re.compile(r"(?<![\w-])" + re.escape(word) + r"(?![\w-])", re.I if anycase else 0))

    for full in [e.name, *e.aka]:
        full = _fold(str(full)).strip()
        if len(full) >= 3:
            add(full, " " in full)
    for tok in re.findall(r"[^\W\d_][\w'-]*", _fold(e.name)):
        if (len(tok) >= 3 and tok[0].isupper() and tok.lower() not in NAME_SKIP
                and not re.fullmatch(r"[IVXLC]+", tok)):
            add(tok, False)
    return pats


def campaign_rules() -> list:
    """[(section, text)]: every bullet under campaign.md's Rulings and Vetoes, nested ones included, one line
    each."""
    if not CAMPAIGN.exists():
        return []
    out, sec, cur = [], "", None
    for raw in COMMENT_RE.sub("", read(CAMPAIGN)).split("\n"):
        h = re.match(r"^#{1,6}\s+(.*?)\s*$", raw)
        if h:
            sec, cur = h.group(1).strip().lower(), None
            continue
        if sec not in ("rulings", "vetoes"):
            continue
        m = re.match(r"^\s*[-*]\s+(.*)$", raw)
        if m:
            cur = [sec, m.group(1).strip()]
            out.append(cur)
        elif cur is not None and raw.strip():
            cur[1] += " " + raw.strip()  # a wrapped line belongs to the bullet above it
    return [(s, t) for s, t in out if t and not t.endswith(":")]


def _rule_text(sec: str, text: str) -> str:
    return ("Veto: " if sec == "vetoes" else "") + text


def is_about(text: str, pats: list, words: int = 8) -> bool:
    """Whether a ruling is about this person: they're named in its first few words (after a short label such
    as "People:"), as in "Keep Ettore authentic" or "Clémence barely knows Ciguë". A ruling that only names
    them in passing ("the power to protect Clémence") isn't."""
    head = re.sub(r"^\s*[^\s:]+(?:\s+[^\s:]+){0,2}:\s+", "", _fold(text))
    head = " ".join(head.split()[:words])
    return any(p.search(head) for p in pats)


def mentions(text: str, pats: list) -> bool:
    f = _fold(text)
    return any(p.search(f) for p in pats)


def word_on(e: Entity, rules=None):
    """(campaign lines, card lines): her rulings about an NPC. Campaign lines are the Rulings and Vetoes that
    name them; card lines are GM-notes lines that record her word, which prep would otherwise print last."""
    rules = campaign_rules() if rules is None else rules
    pats = person_patterns(e)
    camp = [_rule_text(s, t) for s, t in rules
            if is_about(t, pats) or (PEOPLE_RULE_RE.search(t) and mentions(t, pats))]
    card = []
    for name, text in e.sections:
        if name.lower() == "gm notes":
            for ln in clean(text).split("\n"):
                t = _bullet_text(ln)
                if t and re.search(r"\bplayer\b", t, re.I) and t not in card:
                    card.append(t)
    return camp, card


# ---- in bed
#
# In a game with `romance: yes`, a card can hold the person's In bed notes: their vibe, what they're into,
# what's off, what's underneath, and how that meets the PC. Shown in every scene, they tinted people toward
# sex they weren't having and toward what she wanted, so prep and card hold them back until --intimate.
# Older cards kept them as GM-notes bullets starting "In bed" or "Kink-coded"; those are held back too.

BED_SECTION = "in bed"
BED_LINE_RE = re.compile(r"^(?:in bed\b|kink[- ]coded\b)", re.I)


def campaign_romance() -> bool:
    """campaign.md's romance switch: yes turns on the In bed notes and the session-zero romance questions.
    Missing means no."""
    try:
        cfm, _ = read_campaign()
    except GMError:
        return False
    return str(cfm.get("romance", "no")).strip().lower() in ("yes", "true", "on")


def bed_notes(e: Entity):
    """(In bed section text, [GM-notes bullets that are bed notes]) for an NPC."""
    sec, lines = "", []
    for name, text in e.sections:
        if name.lower() == BED_SECTION:
            sec = clean(text)
        elif name.lower() == "gm notes":
            for ln in clean(text).split("\n"):
                t = _bullet_text(ln)
                if t and BED_LINE_RE.match(t) and t not in lines:
                    lines.append(t)
    return sec, lines


def render_npc(e: Entity, rules=None, voice_cap=8, history=False, intimate=False) -> str:
    camp, card = word_on(e, rules)
    bed_sec, bed_lines = bed_notes(e)
    held = frozenset(bed_lines)
    card = [x for x in card if x not in held]
    parts = []
    word = camp + [x for x in card if x not in camp]
    if word:
        parts.append(f"Her word on {e.name} (holds in every scene):\n" + indent("\n".join(f"- {x}" for x in word)))
    who = render_sections(e, names=PERSON_SECTIONS, voice_cap=voice_cap, in_order=True)
    if who:
        parts.append("WHO THEY ARE\n" + who)
    situation = render_sections(e, names=SITUATION_SECTIONS + (["History"] if history else []), skip=(),
                                in_order=True, drop=frozenset(card) | held)
    if situation:
        parts.append("WHAT'S HAPPENING TO THEM (their situation, not who they are)\n" + situation)
    known = {n.lower() for n in PERSON_SECTIONS + SITUATION_SECTIONS + ["History", BED_SECTION]}
    rest = [n for n, _ in e.sections if n != "_top" and n.lower() not in known]
    if rest:  # anything outside the template still shows
        extra = render_sections(e, names=rest, skip=(), in_order=True)
        if extra:
            parts.append(extra)
    if intimate and (bed_sec or bed_lines):
        body = "\n".join(x for x in (bed_sec, "\n".join(f"- {t}" for t in bed_lines)) if x)
        parts.append("IN BED (their tastes, not a script: play them as this person would)\n" + indent(body))
    return "\n".join(parts)


def has_bed_notes(e: Entity) -> bool:
    sec, lines = bed_notes(e)
    return bool(sec or lines)


def people_rules(rules: list, shown: set, everyone: list, cap: int = 8) -> list:
    """Her rulings about people in general (authentic, no flanderizing, no tropes): not already shown with
    someone here, and not about one particular person (`everyone`: each NPC's name patterns)."""
    out = []
    for s, t in rules:
        x = _rule_text(s, t)
        if PEOPLE_RULE_RE.search(t) and x not in shown and not any(is_about(t, pats) for pats in everyone):
            out.append(x)
    return out[:cap]


def render_knows(e: Entity, k: Knowledge, focus: set = frozenset(), cap: int = 12) -> str:
    known, susp = k.known_by(e.id)

    def order(item):
        return (0 if k.about(item[0]) & focus else 1, -item[0].updated(), item[0].name.lower())

    known.sort(key=order)
    susp.sort(key=order)
    out = []
    if known:
        out.append("Knows:")
        out += [f"  • {f.name} [{f.id}] — {shorten(note, 140)}" for f, note in known[:cap]]
        if len(known) > cap:
            out.append(f"  (+{len(known) - cap} more: ./gm knows {e.id})")
    if susp:
        out.append("Suspects:")
        out += [f"  • {f.name} [{f.id}] — {shorten(note, 140)}" for f, note in susp[:cap]]
    return "\n".join(out)


def render_blind(e: Entity, k: Knowledge, w: World, present_npcs: set, pcs_here: set, place_id=None,
                 cap: int = 12) -> str:
    spots = k.blind_spots(e.id, present_npcs, pcs_here, place_id)
    main = [s for s in spots if s[0] < 4]
    pc_only = [s for s in spots if s[0] == 4]
    out = []
    if main:
        out.append("Doesn't know:")
        for _, f, holders, facs in main[:cap]:
            bits = []
            if holders:
                bits.append("known here by " + ", ".join(fmt_knower(w, h) for h in holders))
            if facs:
                bits.append("their faction knows: " + ", ".join(name_of(w, x) for x in facs))
            out.append(f"  • {f.name} [{f.id}]" + (f" ({'; '.join(bits)})" if bits else ""))
        if len(main) > cap:
            out.append(f"  (+{len(main) - cap} more: ./gm knows {e.id})")
    if pc_only:
        out.append(f"  …plus {len(pc_only)} other thing{'s' if len(pc_only) != 1 else ''} the PC knows that "
                   f"aren't about anyone here (./gm knows {e.id})")
    return "\n".join(out)


def held_items(world: World, who: str) -> list:
    return [i for i in world.of("item") if i.fm.get("holder") == who]


def render_fact_knowledge(f: Entity, k: Knowledge, w: World) -> str:
    out = []
    for label, table in (("Known by", k.knowers[f.id]), ("Suspected by", k.suspecters[f.id])):
        if table:
            out.append(f"{label} (summary): " + ", ".join(fmt_knower(w, i) for i in table))
    if not k.hidden(f):
        out.append("Common knowledge: everyone knows this.")
    elif k.gm_only(f):
        out.append("GM-only: nobody in the world knows this yet.")
    else:
        cast = [n for n in w.of("npc") if n.fm.get("tier") in ("principal", "recurring")
                and n.status() == "active" and not k.knows(n.id, f) and not k.suspects(n.id, f)]
        if cast:
            out.append("Doesn't know (active principal/recurring cast): " + ", ".join(n.name for n in cast))
    if k.malformed.get(f.id):
        out.append("Unreadable lines (fix them: `- id: how (S1.2)`): "
                   + " | ".join(shorten(x, 60) for x in k.malformed[f.id]))
    return "\n".join(out)


# --------------------------------------------------------------------------- commands: lookups


def cmd_card(args):
    w = World()
    e = w.one(" ".join(args.name))
    k = Knowledge(w)
    print(entity_header(e, w))
    if e.type == "npc":
        body = render_npc(e, voice_cap=None, history=args.history, intimate=args.intimate)
        if not args.intimate and has_bed_notes(e):
            body += f"\n(In bed notes held back: ./gm card {e.id} --intimate when a scene turns sexual)"
    else:
        body = render_sections(e, skip=() if args.history else ("History",))
    if body:
        print(indent(body))
    if e.type in KNOWER_TYPES:
        kn = render_knows(e, k)
        if kn:
            print(indent(kn))
    if e.type == "fact":
        print(indent(render_fact_knowledge(e, k, w)))
    held = held_items(w, e.id)
    if held:
        print("  Holding: " + "; ".join(f"{i.name} [{i.id}]" for i in held))
    if e.type == "place":
        _print_place_extras(w, e, exclude=set())


def _print_place_extras(w: World, place: Entity, exclude: set):
    here = [n for n in w.of("npc", "pc") if n.fm.get("where") == place.id and n.id not in exclude]
    things = [i for i in w.of("item") if i.fm.get("where") == place.id and not i.fm.get("holder")]
    kids = [p for p in w.of("place") if p.fm.get("parent") == place.id]
    if kids:
        print("  Inside: " + ", ".join(f"{p.name} [{p.id}]" for p in kids))
    if things:
        print("  Items here: " + ", ".join(f"{i.name} [{i.id}]" for i in things))
    if here:
        print("  Cards that put people here" + (" (not in this scene)" if exclude else "") + ": "
              + ", ".join(f"{n.name} [{n.id}]" for n in here))


def cmd_knows(args):
    w = World()
    k = Knowledge(w)
    e = w.one(" ".join(args.target), types=KNOWER_TYPES | {"fact"}, what="person, faction or fact")
    print(entity_header(e, w))
    if e.type == "fact":
        truth = e.sec("Truth")
        if truth:
            print(indent("Truth:\n" + indent(truth)))
        for label, table in (("Known by", k.knowers[e.id]), ("Suspected by", k.suspecters[e.id]),
                             ("Pointedly unaware", k.unaware[e.id])):
            if table:
                print(f"  {label}:")
                for who, note in table.items():
                    print(f"    • {fmt_knower(w, who)}" + (f" [{who}]" if w.get(who) else "") + f" — {note}")
        print(indent(render_fact_knowledge(e, k, w)))
        return
    kn = render_knows(e, k, cap=60)
    print(indent(kn) if kn else "  Knows no hidden facts on record.")
    facs = k.members.get(e.id, [])
    if facs:
        print("  Member of: " + ", ".join(name_of(w, f) for f in facs)
              + " (a faction's knowledge is the institution's, not automatically every member's)")
    pcs = {p.id for p in w.pcs()}
    if e.type != "pc":
        pcs_know = [f for f in k.facts if k.hidden(f) and set(k.knowers[f.id]) & pcs
                    and not k.knows(e.id, f) and not k.suspects(e.id, f)]
        pcs_know.sort(key=lambda f: (0 if e.id in k.about(f) else 1, -f.updated(), f.name.lower()))
        if pcs_know:
            print("  Things the PC knows that they don't:")
            for f in pcs_know[:25]:
                print(f"    • {f.name} [{f.id}]")
            if len(pcs_know) > 25:
                print(f"    (+{len(pcs_know) - 25} more)")
    public = [f for f in k.facts if not k.hidden(f)]
    if public:
        print(f"  (+ {len(public)} public fact{'s' if len(public) != 1 else ''} everyone knows)")


def cmd_prep(args):
    w = World()
    now_fm, now_secs = read_now()
    if now_fm.get("status") == "blank" and not w.all:
        print("This game is blank. Set it up first: OOC: new game (engine/procedures/new_game.md).")
        return
    k = Knowledge(w)
    people_q, place_q = [], args.place
    for t in args.who:
        if t.startswith("@"):
            place_q = t[1:]
        else:
            people_q.append(t)
    now_present = set(listify(now_fm.get("present")))
    from_now = not people_q and not place_q
    if from_now:
        people_q = sorted(now_present)
        place_q = now_fm.get("place") or None
    cast, unresolved, matched = [], [], []

    def resolve(q, types, what):
        """now.md holds ids or plain words, so it never gets a guess. A name typed on the command
        line may be matched loosely, and the match is shown so a wrong guess is caught."""
        try:
            return w.one(q, types=types, what=what, strict=True)
        except GMError as ex:
            if from_now:
                raise
            try:
                e = w.one(q, types=types, what=what)
            except GMError:
                raise ex
            matched.append(f"(matched {q!r} → {e.name} [{e.id}])")
            return e

    for q in people_q:
        try:
            e = resolve(q, KNOWER_TYPES, "person")
        except GMError as ex:
            unresolved.append(str(ex))
            continue
        if e not in cast:
            cast.append(e)
    pcs_all = w.pcs()
    pcs_note = ""
    pcs_here = {e.id for e in cast if e.type == "pc"}
    if not pcs_here:
        pcs_here = {p.id for p in pcs_all if p.id in now_present}
    if not pcs_here and pcs_all:
        pcs_here = {p.id for p in pcs_all}
        if len(pcs_all) > 1:
            pcs_note = "(Assuming every PC is here. Name them to narrow it.)"
    npcs = [e for e in cast if e.type != "pc"]
    npc_ids = {e.id for e in npcs}
    present = npc_ids | pcs_here
    place = None
    if place_q:
        try:
            place = resolve(place_q, {"place"}, "place")
        except GMError as ex:
            unresolved.append(str(ex) + " (No card: canon may be silent. Invent it, then ./gm new place.)")
    stamp = " · ".join(x for x in (f"Day {now_fm.get('day')}" if now_fm.get("day") else "",
                                    now_fm.get("date", ""), now_fm.get("time", ""),
                                    name_of(w, now_fm.get("place", ""))) if x)
    print(f"═══ PREP{(' · now.md: ' + stamp) if stamp else ''} ═══")
    pc_now = clean(now_secs.get("pc right now", ""))
    if pc_now:
        print("PC right now:\n" + indent(pc_now))
    for p_ in (pcs_all if len(pcs_all) == 1 else []):
        hs, al = pc_harm(p_), armor_line(p_)
        if hs:
            print("Harm (only where it gets in the way): " + "; ".join(harm_label(h) for h in hs))
        if al:
            print(al)
    sc, cc = scene_clocks(), [c for c in card_clocks(w) if "raw" not in c]
    if sc or cc:
        print("Clocks:\n" + indent("\n".join([clock_label(c) for c in sc] + [clock_label(c) for c in cc])))
    if pcs_note:
        print(pcs_note)
    for m in matched:
        print(m)
    if place:
        print("\nPLACE")
        print(entity_header(place, w))
        body = render_sections(place, names=["Now", "Layout", "Regulars", "Details"])
        if body:
            print(indent(body))
        _print_place_extras(w, place, exclude=present)
        for f in k.facts:
            if k.hidden(f) and k.scope(f) != "gm" and place.id in k.about(f):
                who = ", ".join(fmt_knower(w, i) for i in k.knowers[f.id]) or "nobody on record"
                print(f"  Secret here: {f.name} [{f.id}] — known by {who}")
    rules = campaign_rules()
    held_bed = []
    if npcs:
        print("\nCAST")
        print(indent(CAST_FRAME))
        shown = set()
        for e in npcs:
            if e.type == "npc":
                camp, card = word_on(e, rules)
                shown |= set(camp)
        general = people_rules(rules, shown, [person_patterns(n) for n in w.of("npc")])
        if general:
            print("Her word on people in this game:\n" + indent("\n".join(f"- {x}" for x in general)))
    for e in npcs:
        print(entity_header(e, w))
        if e.type == "faction":
            body = render_sections(e, names=["Now", "Goal", "Current move", "Next move", "Toward the PC"])
        else:
            body = render_npc(e, rules, intimate=args.intimate)
            if not args.intimate and has_bed_notes(e):
                held_bed.append(e.name)
        if body:
            print(indent(body))
        kn = render_knows(e, k, focus=present | ({place.id} if place else set()))
        if kn:
            print(indent(kn))
        bl = render_blind(e, k, w, npc_ids, pcs_here, place.id if place else None)
        if bl:
            print(indent(bl))
        facs = k.members.get(e.id, [])
        if facs:
            print("  Member of: " + ", ".join(name_of(w, f) for f in facs))
        held = held_items(w, e.id)
        if held:
            print("  Holding: " + "; ".join(f"{i.name} [{i.id}]" for i in held))
        print()
    if held_bed:
        print(f"(In bed notes held back for {', '.join(held_bed)}: add --intimate when a scene turns sexual.)")
    hazards, pc_only = [], 0
    for f in k.facts:
        if not k.hidden(f):
            continue
        knowers_here = [i for i in k.knowers[f.id] if i in present]
        if not knowers_here:
            continue
        blind = [e.name for e in npcs if not k.knows(e.id, f) and not k.suspects(e.id, f)]
        if not blind:
            continue
        blind += [f"{name_of(w, p)} (PC)" for p in sorted(pcs_here) if not k.knows(p, f) and not k.suspects(p, f)]
        r = k.rank(f, "", npc_ids, pcs_here, place.id if place else None)
        if r is None or r == 4:
            pc_only += 1
            continue
        hazards.append((r, f, knowers_here, blind))
    hazards.sort(key=lambda x: (x[0], -x[1].updated(), x[1].name.lower()))
    if hazards or pc_only:
        print("HAZARDS (someone here knows it; someone here doesn't)")
        for _, f, kh, blind in hazards[:20]:
            print(f"  • {f.name} [{f.id}] — known here by {', '.join(fmt_knower(w, i) for i in kh)}; "
                  f"NOT by {', '.join(blind)}")
        if len(hazards) > 20:
            print(f"  (+{len(hazards) - 20} more)")
        if pc_only:
            print(f"  …plus {pc_only} thing{'s' if pc_only != 1 else ''} the PC knows that aren't about "
                  "anyone here.")
    here = present | ({place.id} if place else set())
    gm_truths = [f for f in k.facts if k.scope(f) == "gm" and k.about(f) & here]
    if gm_truths:
        print("GM-ONLY TRUTHS ABOUT WHO AND WHERE")
        for f in gm_truths:
            who = [fmt_knower(w, i) for i in k.knowers[f.id]]
            tail = f" — known only by {', '.join(who)}" if who else " — nobody in the world knows"
            truth = first_sentence(f.sec("Truth"), 160)
            print(f"  • {f.name} [{f.id}]{tail}" + (f": {truth}" if truth else ""))
    for u in unresolved:
        print(f"⚠ {u}")
    if any("person" in u for u in unresolved):
        print("  (No card means canon is silent about them: invent, check the name with ./gm name, "
              "make the card, and log it.)")


def cmd_list(args):
    w = World()
    t = TYPE_ALIASES.get(args.type.lower()) if args.type else None
    if args.type and not t:
        raise GMError(f"Unknown type {args.type!r}. Types: {', '.join(TYPES)}")
    rows = w.of(t) if t else list(w.all)
    if args.status:
        rows = [e for e in rows if e.status() == args.status]
    if args.tier:
        rows = [e for e in rows if e.fm.get("tier") == args.tier]
    if not rows:
        print("(none)")
        return
    for e in sorted(rows, key=lambda e: (e.type, str(e.fm.get("tier", "")), e.name.lower())):
        extra = []
        for x in ("tier", "status", "scope", "clock"):
            if e.fm.get(x):
                extra.append(format_value(e.fm[x]))
        for x, label in (("where", "at"), ("holder", "held by"), ("last_seen", "last seen")):
            if e.fm.get(x):
                extra.append(f"{label} {name_of(w, e.fm[x])}")
        print(f"{e.type:8} {e.id:32} {e.name}{('  — ' + ' · '.join(extra)) if extra else ''}")


# --------------------------------------------------------------------------- recall


def _search_files(scope: str, include_scrapped: bool) -> list:
    canon = [CAMPAIGN, NOW]
    canon += sorted((GAME / "canon").rglob("*.md"))
    canon += sorted((GAME / "gm").rglob("*.md"))
    hist = numbered(GAME / "history" / "sessions") + numbered(GAME / "history" / "logs")
    trans = numbered(GAME / "history" / "transcripts")
    scrapped = sorted((GAME / "history" / "scrapped").glob("*.md")) if include_scrapped else []
    groups = {"canon": canon, "history": hist, "transcripts": trans}
    if scope == "all":
        chosen = [(0, p) for p in canon] + [(1, p) for p in hist] + [(2, p) for p in trans]
    else:
        chosen = [(0, p) for p in groups[scope]]
    chosen += [(3, p) for p in scrapped]
    return [(rank, p) for rank, p in chosen if p.exists()]


def _blocks(text: str):
    """(line, heading, block text) for each paragraph; comments blanked out, line numbers kept."""
    text = COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    heading, buf, start = "", [], 1
    for i, line in enumerate(text.split("\n"), 1):
        if re.match(r"^#{1,6}\s", line):
            if buf:
                yield start, heading, "\n".join(buf)
                buf = []
            heading = line.lstrip("#").strip()
        elif not line.strip() or line.strip() == "---":
            if buf:
                yield start, heading, "\n".join(buf)
                buf = []
        else:
            if not buf:
                start = i
            buf.append(line)
    if buf:
        yield start, heading, "\n".join(buf)


def _snippet(block: str, words: list, width: int = 320) -> str:
    t = " ".join(block.split())
    low = fold(t)
    pos = min((low.find(w) for w in words if low.find(w) >= 0), default=0)
    start = max(0, pos - width // 3)
    s = t[start:start + width]
    if start > 0:
        s = "…" + s
    if start + width < len(t):
        s += "…"
    return s


def cmd_recall(args):
    words = [fold(w) for w in args.words if w.strip()]
    if not words:
        raise GMError("Give me something to look for: ./gm recall ledger")
    scopes = {}
    for p in (GAME / "canon" / "facts").glob("*.md"):
        fm, _ = parse_front(read(p))
        scopes[p.stem] = str(fm.get("scope") or "secret").strip().lower()
    gm_ids = [i for i, s in scopes.items() if s == "gm"]
    secret_ids = [i for i, s in scopes.items() if s not in ("gm", "public")]

    def mentions(block: str, ids: list) -> bool:
        low = block.lower()
        return any(i in low and re.search(r"(?<![a-z0-9-])" + re.escape(i) + r"(?![a-z0-9-])", low) for i in ids)

    def label(rp: str, heading: str, block: str) -> str:
        """Spoiler label for one hit: the file first, then what the paragraph mentions."""
        if rp.startswith("game/history/scrapped/"):
            return "[scrapped, not canon] "
        if rp.startswith("game/gm/") or heading.strip().lower() == "gm notes":
            return "[GM-ONLY] "
        if rp.startswith("game/canon/facts/"):
            s = scopes.get(Path(rp).stem, "secret")
            return "[GM-ONLY] " if s == "gm" else "" if s == "public" else "[secret] "
        if mentions(block, gm_ids):
            return "[GM-ONLY] "
        if mentions(block, secret_ids):
            return "[secret] "
        return ""

    hits = []
    for rank, path in _search_files(args.scope, args.scrapped):
        try:
            text = read(path)
        except OSError:
            continue
        rp = rel(path)
        for line, heading, block in _blocks(text):
            low = fold(block)
            present = [w for w in words if w in low]
            if (args.any and present) or (not args.any and len(present) == len(words)):
                score = sum(low.count(w) for w in words)
                hits.append((rank, -score, rp, line, heading, block))
    if not hits:
        print(f"Nothing found for {' '.join(args.words)!r} in {args.scope}.")
        if args.scope != "all":
            print("Try --scope all (includes transcripts).")
        print("If it happened before this game's transcripts start, search the old chats (conversation_search). "
              "If canon is silent, you may invent.")
        return
    hits.sort(key=lambda h: (h[0], h[1], h[2], h[3]))
    tags = set()
    for rank, _, path, line, heading, block in hits[: args.max]:
        tag = label(path, heading, block)
        tags.add(tag)
        where = f"{tag}{path}:{line}" + (f"  [{heading}]" if heading else "")
        print(f"• {where}\n  {_snippet(block, words)}")
    if len(hits) > args.max:
        print(f"(+{len(hits) - args.max} more; --max {len(hits)} to see all)")
    legend = {"[GM-ONLY] ": "[GM-ONLY] behind the screen: never tell the player unless she asks for spoilers",
              "[secret] ": "[secret] only its knowers know it: before telling the player, check her character is "
                           "one (./gm knows <fact>)",
              "[scrapped, not canon] ": "[scrapped] from a thrown-away session: not canon"}
    shown = [legend[t] for t in legend if t in tags]
    if shown:
        print("Labels: " + " · ".join(shown))


# --------------------------------------------------------------------------- names


def name_tokens(s: str) -> list:
    return [t for t in re.split(r"[\s\-]+", norm(s)) if len(t) >= 2 and t not in TITLE_WORDS]


def burned_names(world: World) -> dict:
    """token -> [label] for every person's name and aka, plus canon/names.md."""
    reg = {}

    def add(label, source):
        for t in name_tokens(label):
            reg.setdefault(t, set()).add(source)

    for e in world.of(*PEOPLE_TYPES):
        for label in (e.name, *e.aka):
            add(label, f"{e.name} [{e.id}]")
    if NAMES.exists():
        for it in bullets(read(NAMES)):
            label = re.split(r"\s*[(—–,:;]", it, maxsplit=1)[0]
            add(label, f"{label.strip()} (names.md)")
    return {k: sorted(v) for k, v in reg.items()}


def check_name(world: World, candidate: str):
    reg = burned_names(world)
    toks = name_tokens(candidate)
    collisions, similar = [], []
    for t in toks:
        if t in reg:
            collisions.append((t, reg[t]))
        for c in difflib.get_close_matches(t, list(reg), n=6, cutoff=0.78):
            if c != t:
                similar.append((t, c, reg[c]))
    return toks, collisions, similar


def cmd_name(args):
    w = World()
    cand = " ".join(args.candidate)
    toks, collisions, similar = check_name(w, cand)
    print(f"NAME CHECK: {cand!r}  (checked: {', '.join(toks) or 'nothing usable'})")
    for t, who in collisions:
        print(f"  ✗ '{t}' is already used: {', '.join(who)}")
    for t, c, who in similar:
        print(f"  ⚠ '{t}' looks/sounds like '{c}': {', '.join(who)}")
    if collisions:
        print("  verdict: COLLISION — pick another name.")
        raise SystemExit(2)
    if similar:
        print("  verdict: TOO CLOSE — names this similar get mixed up. Pick another unless it's deliberate.")
        raise SystemExit(3)
    print("  verdict: OK")


# --------------------------------------------------------------------------- creating and editing cards


def fill_template(name: str, mapping: dict) -> str:
    text = read(TEMPLATES / name)
    for k, v in mapping.items():
        text = text.replace("{{" + k + "}}", str(v))
    return text


def campaign_action_set(fallback="blades"):
    """campaign.md's action_set, or `fallback` when it's missing or invalid."""
    try:
        cfm, _ = read_campaign()
    except GMError:
        return fallback
    v = cfm.get("action_set")
    return v if isinstance(v, str) and v in ACTION_SETS else fallback


def action_lines(aset: str) -> str:
    return "\n".join(f"{attr.capitalize()} — " + " · ".join(f"{a.capitalize()} 0" for a in acts)
                     for attr, acts in ACTION_SETS[aset].items())


def cmd_new(args):
    kind = args.type.lower()
    if kind == "session":
        return new_session(args)
    t = TYPE_ALIASES.get(kind)
    if not t:
        raise GMError(f"Unknown type {args.type!r}. Types: {', '.join(TYPES)}, session")
    name = " ".join(args.name).strip()
    if not name:
        raise GMError("Give the card a name: ./gm new npc \"Kit Marrow\"")
    w = World()
    if t in PEOPLE_TYPES and not args.force:
        _, collisions, similar = check_name(w, name)
        if collisions:
            raise GMError("Name collision: " + "; ".join(f"'{a}' used by {', '.join(b)}" for a, b in collisions)
                          + ". Pick another name, or --force if it's deliberate (family, same person).")
        for a, c, who in similar:
            print(f"⚠ '{a}' is close to '{c}' ({', '.join(who)}). Created anyway; rename if that's a problem.")
    id_ = args.id or slugify(name)
    if not ID_RE.match(id_):
        raise GMError(f"Bad id {id_!r}: lowercase words joined by hyphens.")
    if w.get(id_):
        raise GMError(f"Id {id_!r} is taken by {rel(w.get(id_).path)}. Pass --id to choose another.")
    folder = TYPES[t][0]
    path = GAME / folder / f"{id_}.md"
    fm, _ = read_now()
    sess = f"S{to_int(fm.get('session'))}"
    text = fill_template(TEMPLATE_FILE.get(t, f"{t}.md"),
                         {"id": id_, "name": name, "title": name, "session": sess,
                          "date": dt.date.today().isoformat()})
    if t == "npc" and not campaign_romance():
        text = re.sub(r"(?ms)^## In bed\n.*?(?=^## |\Z)", "", text)
    if t == "pc":
        aset = campaign_action_set()
        text = re.sub(r"(?m)^Insight — .*\nProwess — .*\nResolve — .*$", action_lines(aset), text)
        text = re.sub(r"(?m)^action_set:.*$", f"action_set: {aset}", text)
    write(path, text)
    changes = {}
    for kv in args.set or []:
        if "=" not in kv:
            raise GMError(f"--set wants key=value, got {kv!r}")
        key, val = kv.split("=", 1)
        changes[key.strip()] = parse_value(val)
    if changes:
        set_front(path, changes)
    print(f"created {rel(path)}  (id: {id_})")
    n, lp = open_session()
    if lp and lp.exists():
        _append_log("note", f"created {t} card {id_} ({name})")


def new_session(args):
    fm, _ = read_now()
    n = to_int(fm.get("session"))
    if fm.get("status") != "in-play" or n < 1:
        raise GMError("No played session is open (session zero doesn't get a chronicle).")
    path = session_file(n)
    if path.exists():
        print(f"{rel(path)} already exists.")
        return
    lp = log_file(n)
    chats = []
    if lp.exists():
        lfm, _ = parse_front(read(lp))
        chats = listify(lfm.get("chats")) or listify(lfm.get("chat"))
    write(path, fill_template("session.md", {"n": n, "date": dt.date.today().isoformat(),
                                             "chat": chats[0] if chats else ""}))
    print(f"created {rel(path)}")


def _touch_updated(path: Path):
    fm, _ = read_now()
    set_front(path, {"updated": f"S{to_int(fm.get('session'))}"})


def cmd_set(args):
    w = World()
    e = w.one(args.id, strict=True)
    keys, _ = template_schema(e.type)
    allowed = keys | COMMON_KEYS
    changes = {}
    for kv in args.pairs:
        if "=" not in kv:
            raise GMError(f"Use key=value, got {kv!r}")
        key, val = kv.split("=", 1)
        key = key.strip()
        if key in ("id", "type"):
            raise GMError("Ids and types never change. Make a new card and mark the old one gone.")
        if key not in allowed and not args.force:
            sugg = difflib.get_close_matches(key, sorted(allowed), n=1)
            raise GMError(f"A {e.type} card has no {key!r} field" + (f" (did you mean {sugg[0]!r}?)" if sugg else "")
                          + ". --force to add it anyway.")
        v = parse_value(val)
        allowed_values = ENUMS.get((e.type, key))
        if allowed_values and not _enum_ok(v, allowed_values):
            raise GMError(f"{key} must be one of: {', '.join(sorted(allowed_values))}")
        changes[key] = v
    set_front(e.path, changes)
    _touch_updated(e.path)
    print(f"{rel(e.path)}: " + ", ".join(f"{k}={format_value(v)}" for k, v in changes.items()))


def cmd_add(args):
    w = World()
    e = w.one(args.id, strict=True)
    text = " ".join(args.text).strip()
    if not text:
        raise GMError("Nothing to add.")
    parent = args.section.partition("/")[0].strip()
    if parent.lower() in KNOWLEDGE_SECTIONS and e.type != "fact":
        raise GMError("What people know lives in facts. Use ./gm learn <fact> <who> \"how (S1.2)\" "
                      "or ./gm suspect.")
    existing = {n.lower() for n, _ in e.sections if n != "_top"}
    _, secs = template_schema(e.type)
    if parent.lower() not in existing | secs and not args.new and e.type not in FREEFORM_TYPES:
        sugg = difflib.get_close_matches(parent.lower(), sorted(existing | secs), n=1)
        raise GMError(f"{e.id} has no section {parent!r}" + (f"; did you mean {sugg[0]!r}?" if sugg else ".")
                      + " Use --new to create it.")
    insert_bullet(e.path, args.section, text)
    _touch_updated(e.path)
    print(f"{rel(e.path)} · {args.section}: {text}")


def _resolve_knower(w: World, who: str) -> str:
    if who == "public" or who.startswith("group:"):
        return who
    return w.one(who, types=KNOWER_TYPES, what="person or faction", strict=True).id


def _edge_cmd(args, section: str, log_kind: str):
    w = World()
    f = w.one(args.fact, types={"fact"}, what="fact", strict=True)
    who = _resolve_knower(w, args.who)
    note = " ".join(args.how).strip()
    if not note:
        raise GMError("Say how, with a scene ref: ./gm learn <fact> <who> \"told her in the car (S6.9)\"")
    if not ANY_REF_RE.search(note):
        print("⚠ No scene ref (S7.3, or S0 for backstory) in that note. Add one if you can.")
    table, _ = _edge_table(fact_edges(f, section))
    if who in table:
        print(f"⚠ {who} is already under {section} for {f.id}: {table[who]}. Adding the new line anyway.")
    insert_bullet(f.path, section, f"{who}: {note}")
    _touch_updated(f.path)
    print(f"{rel(f.path)} · {section}: {who}: {note}")
    n, lp = open_session()
    if lp and lp.exists():
        _append_log(log_kind, f"{who}: {f.id} — {note}")


def cmd_learn(args):
    _edge_cmd(args, "Known by", "knows")


def cmd_suspect(args):
    _edge_cmd(args, "Suspected by", "suspects")


# --------------------------------------------------------------------------- dice


def parse_actions(pc: Entity):
    aset = pc.fm.get("action_set")
    aset = aset if isinstance(aset, str) and aset else "blades"
    found = {}
    for name, val in re.findall(r"\b([A-Za-z]+)\s+(\d+)\b", pc.sec("Actions")):
        found[name.lower()] = int(val)
    return aset, found


class _FixedDice:
    """For tests: DEEM_TEST_DICE="6,6,2" makes the next dice come up in that order."""
    def __init__(self, faces):
        self.faces = list(faces)

    def randint(self, a, b):
        return self.faces.pop(0) if self.faces else a


def roll_pool(n: int, rng=None):
    fixed = os.environ.get("DEEM_TEST_DICE", "").strip()
    rng = rng or (_FixedDice(int(x) for x in fixed.split(",")) if fixed else random.SystemRandom())
    if n <= 0:
        rolls = [rng.randint(1, 6) for _ in range(2)]
        return rolls, min(rolls), False, "2d6 (take lowest)"
    rolls = [rng.randint(1, 6) for _ in range(n)]
    return rolls, max(rolls), rolls.count(6) >= 2, f"{n}d6"


def result_label(best: int, crit: bool, fortune: bool = False) -> str:
    if fortune:
        return "EXCEPTIONAL" if crit else "GOOD" if best == 6 else "MIXED" if best >= 4 else "BAD"
    return "CRITICAL" if crit else "CLEAN SUCCESS" if best == 6 else "SUCCESS WITH CONSEQUENCE" if best >= 4 else "FAILURE"


OUTCOMES = {
    ("4-5", "controlled"): "It works, with a minor consequence from the stake: reduced effect, 1 tick on a danger "
                           "clock, a worse position, or level-1 harm.",
    ("4-5", "risky"): "It works, with a standard consequence from the stake: reduced effect, a complication (or 2 ticks "
                      "on a danger clock), a lost opportunity, a worse position, or level-2 harm.",
    ("4-5", "desperate"): "It works, with a serious consequence from the stake: 3 danger ticks or the trouble arrives "
                          "now, a lost opportunity, pinned at desperate, or level-3 harm.",
    ("1-3", "controlled"): "It doesn't work, and she's unhurt. She can press on at risky, or pull back and find "
                           "another way.",
    ("1-3", "risky"): "It fails, with a standard consequence from the stake.",
    ("1-3", "desperate"): "It fails, and the stake lands hard: a serious consequence, sometimes two.",
}


def outcome_guide(best: int, crit: bool, pos: str) -> str:
    if crit:
        return "It works, with increased effect and no cost."
    if best == 6:
        return "It works."
    text = OUTCOMES[("4-5" if best >= 4 else "1-3", pos)]
    return text + ("" if (best <= 3 and pos == "controlled") else " Show the cost on the page.")


def cmd_roll(args):
    target = args.action.strip()
    label, rating, pc = None, None, None
    if re.fullmatch(r"\d+", target):
        rating = int(target)
    else:
        w = World()
        pcs = w.pcs()
        if args.pc:
            pc = w.one(args.pc, types={"pc"}, what="PC")
        elif len(pcs) == 1:
            pc = pcs[0]
        elif not pcs:
            raise GMError("No PC card yet. Roll a number instead: ./gm roll 2")
        else:
            raise GMError("More than one PC: add --pc <id>.")
        aset, found = parse_actions(pc)
        a = target.lower()
        valid = [x for group in ACTION_SETS.get(aset, {}).values() for x in group]
        if a not in valid:
            raise GMError(f"{target!r} isn't a {aset} action. Actions: {', '.join(valid)}")
        if a not in found:
            raise GMError(f"{pc.name}'s card has no rating for {a}. Fix the Actions section.")
        label, rating = a.capitalize(), found[a]
    if not args.fortune:
        missing = [f"--{k}" for k in ("pos", "eff", "stakes") if not getattr(args, k)]
        if missing:
            raise GMError(f"Missing {', '.join(missing)}. Judge them fresh from the fiction for every roll: position "
                          "(controlled, risky, desperate: how bad failure gets), effect (limited, standard, great: how "
                          "much one action gets done), and the one threat at stake.")
    pos, eff = (args.pos or "risky").lower(), (args.eff or "standard").lower()
    if pos not in POSITIONS:
        raise GMError(f"Position is one of: {', '.join(POSITIONS)}")
    if eff == "zero":
        raise GMError("Zero effect: don't roll. Tell her OOC that this approach can't do it, and let her choose another.")
    if eff not in EFFECTS:
        raise GMError(f"Effect is one of: {', '.join(EFFECTS)} (or zero: then there's no roll)")
    n = rating + args.bonus
    rolls, best, crit, dice = roll_pool(n)
    res = result_label(best, crit, args.fortune)
    bonus = f" +{args.bonus}d" if args.bonus > 0 else (f" {args.bonus}d" if args.bonus < 0 else "")
    if args.fortune:
        head = f"[FORTUNE ({rating}){bonus}]"
    else:
        head = f"[{(label or 'ROLL').upper()} ({rating}){bonus} | {pos.capitalize()} | {eff.capitalize()}]"
    print(head)
    if args.stakes:
        print(f"At stake: {args.stakes}")
    print(f"🎲 {dice}: {rolls} → {best} → **{res}**")
    if not args.fortune:
        print(f"GM (not for the page): {outcome_guide(best, crit, pos)}")
        if label:
            harms = pc_harm(pc)
            if harms:
                print("  Her injuries: " + "; ".join(harm_label(h) for h in harms)
                      + ". Apply one only if it gets in the way of this, in the fiction.")
            ready = [x for x in armor_status(pc)[0] if x != label.lower()]
            if best < 6 and ready:
                print(f"  She can resist with special armor: {', '.join(x.capitalize() for x in ready)}. It's her call.")
    n_open, lp = open_session()
    if lp and lp.exists():
        _append_log("roll", f"{head} {rolls} → {best} {res}" + (f" — stakes: {args.stakes}" if args.stakes else ""))
    if args.clock:
        if args.fortune:
            ticks = TICKS_BY_FORTUNE[res]
        elif best >= 4:
            ticks = TICKS_BY_EFFECT[eff] + (1 if crit else 0)
        else:
            print("No tick: failures don't move a progress clock.")
            return
        tick_clock(World(), args.clock, ticks, f"{label or 'fortune'} roll, {res.lower()}")


# --------------------------------------------------------------------------- clocks
#
# A clock tracks what one roll can't settle: an obstacle, building trouble, a race, a deadline, a plan.
# Scene clocks are bullets in now.md's Clocks section: `- 1/4 The alarm · danger · hidden`. A longer clock
# lives on a thread or faction card's `clock` field as `2/8 the vote`.

CLOCK_RE = re.compile(r"^(\d+)\s*/\s*(\d+)\s+(.+?)$")
CLOCK_TAGS = ("danger", "hidden")
CLOCK_CARD_TYPES = {"thread", "faction"}
TICKS_BY_EFFECT = {"limited": 1, "standard": 2, "great": 3}
TICKS_BY_FORTUNE = {"BAD": 1, "MIXED": 2, "GOOD": 3, "EXCEPTIONAL": 5}


def parse_clock(text: str):
    """{'filled', 'size', 'name', 'danger', 'hidden'} from `2/4 The alarm · danger`, or None."""
    parts = [x.strip() for x in str(text or "").strip().strip('"').split(" · ")]
    m = CLOCK_RE.match(parts[0]) if parts and parts[0] else None
    if not m:
        return None
    tags = {t.lower() for t in parts[1:]}
    return {"filled": int(m.group(1)), "size": int(m.group(2)), "name": m.group(3).strip(),
            "danger": "danger" in tags, "hidden": "hidden" in tags}


def format_clock(c: dict, tags: bool = True) -> str:
    out = f"{c['filled']}/{c['size']} {c['name']}"
    if tags:
        out += "".join(f" · {t}" for t in CLOCK_TAGS if c.get(t))
    return out


def clock_label(c: dict) -> str:
    """How it reads on the page: **The alarm: 2/4**, plus what kind it is."""
    kind = "danger" if c.get("danger") else "progress"
    where = f", on {c['card']}" if c.get("card") else ""
    return f"**{c['name']}: {c['filled']}/{c['size']}** ({kind}{where}{', hidden' if c.get('hidden') else ''})"


def scene_clocks() -> list:
    _, secs = read_now()
    out = []
    for b in bullets(secs.get("clocks", "")):
        c = parse_clock(b)
        if c:
            out.append(c)
    return out


def write_scene_clocks(clocks: list):
    set_section(NOW, "Clocks", "\n".join(f"- {format_clock(c)}" for c in clocks) or "")


def card_clocks(w: World, active_only: bool = True) -> list:
    """Clocks on thread and faction cards, as clocks; the card's raw value when it isn't one."""
    out = []
    for e in w.of(*CLOCK_CARD_TYPES):
        raw = e.fm.get("clock")
        if not raw or (active_only and e.status() not in ("", "active")):
            continue
        c = parse_clock(format_value(raw) if not isinstance(raw, str) else raw)
        out.append(dict(c, card=e.id, entity=e) if c else {"card": e.id, "entity": e, "raw": str(raw)})
    return out


def find_clock(w: World, query: str):
    """The one clock `query` names (its name, or the card it's on). Raises with the choices."""
    q = fold(query).strip()
    pool = [dict(c, scene=True) for c in scene_clocks()] + [c for c in card_clocks(w, active_only=False) if "raw" not in c]
    exact = [c for c in pool if fold(c["name"]) == q or c.get("card") == query.strip()]
    if len(exact) == 1:
        return exact[0]
    loose = [c for c in pool if q and q in fold(c["name"])]
    if len(loose) == 1 and not exact:
        return loose[0]
    raw = [c for c in card_clocks(w, active_only=False) if "raw" in c and c["card"] == query.strip()]
    if raw:
        raise GMError(f"{raw[0]['card']}'s clock isn't in N/M form ({raw[0]['raw']!r}), so it can't be ticked. "
                      f"Fix it: ./gm set {raw[0]['card']} \"clock=2/8 what it counts toward\"")
    names = ", ".join(c["name"] for c in (exact or loose or pool)) or "none yet"
    if exact or loose:
        raise GMError(f"{query!r} matches more than one clock: {names}. Use the full name.")
    raise GMError(f"No clock called {query!r}. Clocks: {names}. Make one with ./gm clock new \"<name>\" <size>.")


def save_clock(c: dict):
    if c.get("scene"):
        clocks = scene_clocks()
        for i, x in enumerate(clocks):
            if x["name"] == c["name"]:
                clocks[i] = {k: c[k] for k in ("filled", "size", "name", "danger", "hidden")}
        write_scene_clocks(clocks)
    else:
        e = c["entity"]
        set_front(e.path, {"clock": format_clock(c)})
        _touch_updated(e.path)


def _log_if_open(kind: str, text: str):
    n, lp = open_session()
    if lp and lp.exists():
        _append_log(kind, text)


def tick_clock(w: World, query: str, n: int, why: str = "") -> dict:
    c = find_clock(w, query)
    before = c["filled"]
    c["filled"] = max(0, min(c["size"], before + n))
    save_clock(c)
    _log_if_open("clock", f"{c['name']} {before}/{c['size']} → {c['filled']}/{c['size']}"
                 + (f" ({c['card']})" if c.get("card") else "") + (f" — {why}" if why else ""))
    print(clock_label(c) + (f"  ({'+' if n >= 0 else ''}{c['filled'] - before})" if c["filled"] != before + n
                            else f"  ({'+' if n >= 0 else ''}{n})"))
    if c["filled"] >= c["size"] > before:
        print("  FULL: it happens now. " + ("The danger arrives, with no take-backs." if c.get("danger") else
                                            "The obstacle is beaten, with no extra roll.")
              + (" Clear it with ./gm clock done once it's played." if c.get("scene") else ""))
    elif c.get("hidden"):
        print("  Hidden: keep it behind the screen; let the fiction hint at it.")
    else:
        print("  Put it on the page, and show the tick in the fiction.")
    return c


def cmd_clock(args):
    w = World()
    action = args.action
    if action == "list":
        sc, cc = scene_clocks(), card_clocks(w)
        if not sc and not cc:
            print("No clocks. Make one when something can't be settled in one roll: ./gm clock new \"<name>\" <size>")
            return
        if sc:
            print("SCENE CLOCKS (now.md)")
            for c in sc:
                print("  " + clock_label(c))
        if cc:
            print("ON CARDS")
            for c in cc:
                print("  " + (clock_label(c) if "raw" not in c else f"{c['card']}: {c['raw']}  ⚠ not in N/M form"))
        return
    words = list(args.name)
    if len(words) > 1 and re.fullmatch(r"[+-]?\d+", words[-1]):  # ./gm clock new "The alarm" 4, tick "The alarm" 2
        number = int(words.pop())
        if action == "new" and args.size is None:
            args.size = number
        elif action == "tick" and args.n is None:
            args.n = number
        else:
            words.append(str(number))
    if not words:
        raise GMError(f"Name the clock: ./gm clock {action} \"<name>\"")
    name = " ".join(words).strip()
    if action == "new":
        if args.size is None:
            raise GMError("Give it a size: 4 for a couple of good actions, 6 for more, 8 for daunting or long, "
                          "12 for a campaign-scale threat.")
        if not 2 <= args.size <= 24:
            raise GMError("A clock has between 2 and 24 segments (4, 6, 8 or 12 almost always).")
        if any(fold(c["name"]) == fold(name) for c in scene_clocks() + [c for c in card_clocks(w, False) if "raw" not in c]):
            raise GMError(f"There's already a clock called {name!r}.")
        c = {"filled": max(0, min(args.size, args.filled)), "size": args.size, "name": name,
             "danger": args.danger, "hidden": args.hidden}
        if args.on:
            e = w.one(args.on, types=CLOCK_CARD_TYPES, what="thread or faction", strict=True)
            if e.fm.get("clock") and not args.force:
                raise GMError(f"{e.name} already has a clock ({e.fm['clock']}). A card holds one: finish it with "
                              "./gm clock done, or make this a scene clock.")
            set_front(e.path, {"clock": format_clock(c)})
            _touch_updated(e.path)
            c["card"] = e.id
        else:
            write_scene_clocks(scene_clocks() + [c])
        _log_if_open("clock", f"new: {format_clock(c)}" + (f" (on {c['card']})" if c.get("card") else ""))
        print("✓ " + clock_label(c))
        print("  Hidden: keep it behind the screen." if c["hidden"] else "  Put it on the page now, so she can see it.")
        if args.size not in (4, 6, 8, 12):
            print("  (Most clocks are 4, 6, 8 or 12.)")
        return
    if action == "tick":
        tick_clock(w, name, args.n if args.n is not None else 1, args.why or "")
        return
    if action == "done":
        c = find_clock(w, name)
        if c.get("scene"):
            write_scene_clocks([x for x in scene_clocks() if x["name"] != c["name"]])
        else:
            set_front(c["entity"].path, {"clock": ""})
            _touch_updated(c["entity"].path)
        _log_if_open("clock", f"done: {format_clock(c)}" + (f" ({c['card']})" if c.get("card") else "")
                     + (f" — {args.why}" if args.why else ""))
        print(f"✓ Cleared {c['name']} at {c['filled']}/{c['size']}.")


# --------------------------------------------------------------------------- harm, special armor, breathers
#
# Harm lives on the PC card's Harm section: `- 2 · gash across the left forearm; can't grip hard`.
# Special armor: every action rated 4+ resists one consequence per breather; spent ones are listed in the
# card's `armor_used`. A breather (she calls it) refreshes the armor and heals what got its care.

HARM_RE = re.compile(r"^([123])\s*·\s*(.+)$")
HARM_NAMES = {1: "lesser", 2: "moderate", 3: "severe"}
HARM_BITE = {1: "reduced effect", 2: "−1d", 3: "can't without help"}
ARMOR_MIN = 4


def the_pc(w: World, query=None) -> Entity:
    pcs = w.pcs()
    if query:
        return w.one(query, types={"pc"}, what="PC")
    if len(pcs) == 1:
        return pcs[0]
    if not pcs:
        raise GMError("No PC card yet.")
    raise GMError("More than one PC: add --pc <id>.")


def pc_harm(pc: Entity) -> list:
    out = []
    for b in bullets(pc.sec("Harm")):
        m = HARM_RE.match(b)
        if m:
            out.append({"level": int(m.group(1)), "what": m.group(2).strip()})
    return out


def write_harm(pc: Entity, harms: list):
    lines = [f"- {h['level']} · {h['what']}" for h in harms]
    if "harm" not in pc._secs and lines:
        insert_bullet(pc.path, "Harm", lines[0], before="Mind")
    set_section(pc.path, "Harm", "\n".join(lines))
    _touch_updated(pc.path)


def harm_label(h: dict) -> str:
    return f"{h['what']} ({HARM_NAMES[h['level']]}, {HARM_BITE[h['level']]})"


def armor_status(pc: Entity):
    """(ready, spent): her actions rated 4+, split by whether this breather's use is gone."""
    _, found = parse_actions(pc)
    armored = [a for a in sorted(found) if found[a] >= ARMOR_MIN]
    used = {str(x).lower() for x in listify(pc.fm.get("armor_used"))}
    return [a for a in armored if a not in used], [a for a in armored if a in used]


def armor_line(pc: Entity) -> str:
    ready, spent = armor_status(pc)
    if not ready and not spent:
        return ""
    bits = [f"{a.capitalize()} (ready)" for a in ready] + [f"{a.capitalize()} (spent)" for a in spent]
    return "Special armor: " + ", ".join(bits)


def last_rolled_action():
    """The action of the most recent action roll in this session's log, or None."""
    n, lp = open_session()
    if not lp or not lp.exists():
        return None
    found = re.findall(r"\*\*ROLL\*\* \[([A-Z]+) \(", read(lp))
    found = [f for f in found if f != "FORTUNE"]
    return found[-1].lower() if found else None


def _find_harm(harms: list, query: str) -> int:
    q = fold(query).strip()
    hits = [i for i, h in enumerate(harms) if q and q in fold(h["what"])]
    if len(hits) == 1:
        return hits[0]
    listing = "; ".join(h["what"] for h in harms) or "none"
    raise GMError(f"{'More than one injury matches' if hits else 'No injury matches'} {query!r}. Injuries: {listing}")


def cmd_harm(args):
    w = World()
    pc = the_pc(w, args.pc)
    harms = pc_harm(pc)
    words = list(args.what)
    if args.action == "list":
        if not harms:
            print(f"{pc.name} is unhurt.")
        for h in harms:
            print(f"- {harm_label(h)}")
        if harms:
            print("Each counts only where it gets in the way, in the fiction.")
        return
    n = None
    if len(words) > 1 and re.fullmatch(r"\d+", words[-1]):
        n = int(words.pop())
    what = " ".join(words).strip()
    if not what:
        raise GMError(f"Say which injury: ./gm harm {args.action} \"<the injury>\"" + (" <level>" if args.action == "add" else ""))
    if args.action == "add":
        level = n if n is not None else args.level
        if level not in HARM_NAMES:
            raise GMError("Give the level: 1 lesser (controlled), 2 moderate (risky), 3 severe (desperate). "
                          "./gm harm add \"<the injury, specifically>\" 2")
        harms.append({"level": level, "what": what})
        write_harm(pc, harms)
        _log_if_open("harm", f"{pc.name}: {what} (level {level}, {HARM_NAMES[level]})")
        print(f"✓ {harm_label(harms[-1])}. It counts only where it gets in the way.")
        return
    if args.action == "heal":
        i = _find_harm(harms, what)
        h = harms[i]
        steps = n if n is not None else 1
        new = h["level"] - steps
        if new <= 0:
            harms.pop(i)
            msg = f"✓ Healed: {h['what']}. (Scars and stiffness can stay as color.)"
        else:
            harms[i] = {"level": new, "what": h["what"]}
            msg = f"✓ {harm_label(harms[i])}"
        write_harm(pc, harms)
        _log_if_open("harm", f"{pc.name}: {h['what']} level {h['level']} → {max(new, 0)}" + (f" — {args.why}" if args.why else ""))
        print(msg)


def cmd_resist(args):
    w = World()
    pc = the_pc(w, args.pc)
    ready, spent = armor_status(pc)
    if not args.action:
        line = armor_line(pc)
        print(line or f"{pc.name} has no special armor yet: it comes with any action rated {ARMOR_MIN} or more.")
        return
    a = args.action.lower()
    _, found = parse_actions(pc)
    if found.get(a, 0) < ARMOR_MIN:
        raise GMError(f"{pc.name}'s {a.capitalize()} is {found.get(a, 0)}; special armor needs {ARMOR_MIN} or more. "
                      + (f"Ready: {', '.join(x.capitalize() for x in ready)}." if ready else "None is ready."))
    if a in spent:
        raise GMError(f"Her {a.capitalize()} armor is spent until her next breather. "
                      + (f"Ready: {', '.join(x.capitalize() for x in ready)}." if ready else "None is ready."))
    rolled = last_rolled_action()
    if rolled == a and not args.no_roll:
        raise GMError(f"The consequence came from a {a.capitalize()} roll, and armor can't resist its own action. "
                      "She picks another. (If this consequence didn't come from that roll, add --no-roll.)")
    how = " ".join(args.how).strip()
    if not how:
        raise GMError("Say what she resists, and how she uses the action: ./gm resist hunt \"spotted: she drops the two "
                      "watchers before they shout and slips to a new spot\"")
    steps = args.steps
    set_front(pc.path, {"armor_used": sorted(set(spent) | {a})})
    _touch_updated(pc.path)
    _log_if_open("resist", f"{pc.name} resists with {a.capitalize()} ({steps} steps): {how}")
    print(f"✓ {a.capitalize()} armor spent: {steps} steps down. "
          + ("Anything is gone." if steps >= 3 else "Serious becomes minor; standard or minor is gone."))
    print("  Rewind it in the fiction from where it landed, then step down what it left: "
          "./gm clock tick \"<name>\" -<n>, ./gm harm heal \"<injury>\" <n>. What her resistance leaves behind stays.")


def cmd_breather(args):
    w = World()
    pc = the_pc(w, args.pc)
    ready, spent = armor_status(pc)
    if spent:
        set_front(pc.path, {"armor_used": []})
        _touch_updated(pc.path)
    pc = Entity.load(pc.path)
    harms = pc_harm(pc)
    gone = [h for h in harms if h["level"] == 1]
    left = [h for h in harms if h["level"] > 1]
    if gone:
        write_harm(pc, left)
    _log_if_open("breather", f"{pc.name}: armor refreshed" + (f" ({', '.join(x.capitalize() for x in spent)})" if spent else "")
                 + (f"; healed: {'; '.join(h['what'] for h in gone)}" if gone else ""))
    print(f"✓ Breather. Special armor ready: {', '.join(x.capitalize() for x in sorted(ready + spent)) or 'none (no action at 4+)'}.")
    for h in gone:
        print(f"  Healed: {h['what']}")
    for h in left:
        need = "real care (stitches, a splint, a medic, a safe night's sleep)" if h["level"] == 2 else \
               "a doctor, surgery or something stronger"
        print(f"  {harm_label(h)}: drops a level only if it got {need}: ./gm harm heal \"{h['what'][:30]}\"")


# --------------------------------------------------------------------------- session log


def _append_log(kind: str, text: str, auto: bool = True):
    n, lp = open_session()
    if not lp:
        raise GMError("No session is open. Start one with ./gm session start.")
    if not lp.exists():
        raise GMError(f"The log {rel(lp)} is missing. Run ./gm session start to recreate it.")
    stamp = dt.datetime.now().strftime("%H:%M")
    with lp.open("a", encoding="utf-8") as fh:
        fh.write(f"- `{stamp}` **{kind.upper()}** {' '.join(text.split())}\n")
    if auto and not TURN["active"]:
        # Without turn tracking, checkpoint as things are logged. With it, turn_guard does this when her
        # next message arrives, so only turns she has moved on from are ever committed.
        maybe_auto_checkpoint()


def maybe_auto_checkpoint(sync: bool = True):
    """Commit and push the session every so often, so a dead chat loses little."""
    raw = os.environ.get("DEEM_AUTO_CHECKPOINT_MINUTES", str(AUTO_CHECKPOINT_DEFAULT_MINUTES)).strip().lower()
    if raw in ("off", "no", "false", "never", ""):
        return
    try:
        minutes = float(raw)
    except ValueError:
        minutes = AUTO_CHECKPOINT_DEFAULT_MINUTES
    if not has_remote():
        return
    last = git("log", "-1", "--format=%ct", check=False).stdout.strip()
    if last.isdigit() and time.time() - int(last) < minutes * 60:
        return
    if not git("status", "--porcelain", "--", "game").stdout.strip():
        return
    try:
        do_checkpoint("auto", stored_trailers(), push=True, quiet=True, sync=sync)
    except GMError as ex:
        print(f"⚠ Auto-checkpoint skipped: {ex}")


def _append_name(text: str, n):
    if not NAMES.exists():
        write(NAMES, read(TEMPLATES / "names.md"))
    existing = read(NAMES)
    with NAMES.open("a", encoding="utf-8") as fh:
        if existing and not existing.endswith("\n"):
            fh.write("\n")
        fh.write(f"- {text} (S{n})\n")


def cmd_log(args):
    kind = args.kind.lower()
    if kind not in LOG_KINDS:
        raise GMError("Unknown kind. Use one of:\n" + "\n".join(f"  {k:9} {v}" for k, v in LOG_KINDS.items()))
    text = " ".join(args.text).strip()
    if not text:
        raise GMError("Nothing to log.")
    n, lp = open_session()
    if not lp:
        raise GMError("No session is open. Start one with ./gm session start.")
    if kind == "name":
        _append_name(text, n)
    _append_log(kind, text)
    sync_transcript(quiet=True)
    print(f"logged {kind}")


def _id_or_words(w: World, value: str, types: set) -> str:
    try:
        return w.one(value, types=types, what="card", strict=True).id
    except GMError as ex:
        print(f"⚠ {ex} Kept {value!r} as plain words.")
        return value


def cmd_scene(args):
    """Move the story: update now.md (day, date, time, place, present) and log the scene."""
    w = World()
    changes = {}
    for key in ("day", "date", "time"):
        v = getattr(args, key)
        if v is not None:
            changes[key] = v
    if args.place is not None:
        changes["place"] = _id_or_words(w, args.place, {"place"})
    if args.present is not None:
        changes["present"] = [_id_or_words(w, x.strip(), KNOWER_TYPES) for x in args.present.split(",") if x.strip()]
    moved = args.place is not None and changes.get("place") != read_now()[0].get("place")
    if changes:
        set_front(NOW, changes)
    open_clocks = scene_clocks() if moved else []
    if open_clocks:
        print("Scene clocks still open: " + "; ".join(format_clock(c) for c in open_clocks)
              + ". Clear the ones this move ends: ./gm clock done \"<name>\"")
    if args.pc_now:
        set_section(NOW, "PC right now", args.pc_now)
    if args.situation:
        set_section(NOW, "Situation", args.situation)
    nfm, _ = read_now()
    stamp = " · ".join(x for x in (f"Day {nfm.get('day')}" if nfm.get("day") else "", nfm.get("date", ""),
                                    nfm.get("time", ""), name_of(w, nfm.get("place", ""))) if x)
    who = ", ".join(name_of(w, p) for p in listify(nfm.get("present")))
    text = " ".join(args.text).strip()
    line = stamp + (f" — {who}" if who else "") + (f" — {text}" if text else "")
    n, lp = open_session()
    if lp and lp.exists():
        _append_log("scene", line)
        sync_transcript(quiet=True)
    print(f"now: {line}")


def cmd_session(args):
    fm, _ = read_now()
    status = fm.get("status")
    n = to_int(fm.get("session"))
    if args.action == "start":
        if args.trailer:
            remember_trailers(args.trailer)
        enter_play_mode()
        if status == "blank":
            lp = log_file(0)
            if not lp.exists():
                write(lp, _log_header(0, args.chat))
            set_front(NOW, {"session": 0, "status": "in-play"})
            print(f"Session zero started (setting up a new game). Log: {rel(lp)}")
            return
        if status == "in-play":
            lp = log_file(n)
            if not lp.exists():
                write(lp, _log_header(n, args.chat))
            else:
                same_chat = False
                if args.chat:
                    lfm, _ = parse_front(read(lp))
                    chats = [c for c in (listify(lfm.get("chats")) or listify(lfm.get("chat"))) if str(c).strip()]
                    if chat_key(args.chat) in {chat_key(c) for c in chats}:
                        same_chat = True
                    else:
                        set_front(lp, {"chats": chats + [args.chat]})
                if not same_chat:
                    same_chat = transcript_source_is_this_chat(n)
                if not same_chat:
                    mark_continuation(n)
                    tp, src = transcript_file(n), this_chat_source()
                    if src and tp.exists():
                        set_front(tp, {"source": src})  # so a repeat here isn't another new chat
            print(f"Session {n} is already open; continuing it in this chat. Log: {rel(lp)}")
            print("If a previous chat ended without saving, ask the player: carry on from here, or "
                  "./gm session discard --yes to go back to the last save.")
            return
        n += 1
        lp = log_file(n)
        write(lp, _log_header(n, args.chat))
        set_front(NOW, {"session": n, "status": "in-play"})
        print(f"Session {n} started. Log: {rel(lp)}")
    elif args.action == "show":
        if status != "in-play":
            print("No session is open.")
            return
        print(read(log_file(n)))
    elif args.action == "discard":
        if status != "in-play":
            raise GMError("No session is open, so there's nothing to discard.")
        if not args.yes:
            raise GMError(f"This throws away everything since the last save (all of session {n}'s changes). "
                          "The log, transcript and chronicle are kept in history/scrapped/. Confirm with --yes.")
        discard_session(n, push=not args.no_push, trailers=trailers_for(args))


def _log_header(n: int, chat) -> str:
    return (f"---\nsession: {n}\nchats: [{chat or ''}]\nstarted: {dt.datetime.now().isoformat(timespec='minutes')}\n"
            f"transcript_after: {utc_iso()}\n---\n# Session {n} — log\n\n"
            "<!-- One line per lasting event: ./gm log <kind> <text>, ./gm scene, ./gm roll. Kinds: ./gm log help -->\n\n")


def this_chat_source():
    """What names this chat in a transcript's `source`: the local session file where there is one,
    otherwise a token kept in this clone (each chat works in its own clone). None without git."""
    jsonl = find_jsonl()
    if jsonl:
        return jsonl.stem
    if not in_git():
        return None
    st = _told_state()
    if not st.get("chat"):
        st["chat"] = "chat-" + os.urandom(4).hex()
        write(_turn_dir() / "told.json", json.dumps(st, indent=1) + "\n")
    return st["chat"]


def transcript_source_is_this_chat(n: int) -> bool:
    """True if session n's transcript was last written from this very chat, so a repeated session
    start here is not a new chat."""
    tp = transcript_file(n)
    if not tp.exists():
        return False
    src = this_chat_source()
    tfm, _ = parse_front(read(tp))
    return bool(src) and str(tfm.get("source") or "") == src


def mark_continuation(n: int):
    tp = transcript_file(n)
    if not tp.exists():
        return
    tfm, _ = parse_front(read(tp))
    seen = str(tfm.get("seen_until") or tfm.get("exported_until") or "")
    since = _fmt_ts(seen) if seen else "the last export"
    with tp.open("a", encoding="utf-8") as fh:
        fh.write(f"\n> GAP: session {n} continued in a new chat at {dt.datetime.now():%Y-%m-%d %H:%M}. Anything the "
                 f"previous chat said after {since} is missing from this file. Fill it from that chat at save (its "
                 "id may be in the log's chats list), then keep this line.\n")
    set_front(tp, {"gaps": to_int(tfm.get("gaps")) + 1})


def _preserve_to_scrapped(paths, tag: str) -> list:
    kept = []
    dest_dir = GAME / "history" / "scrapped"
    dest_dir.mkdir(parents=True, exist_ok=True)
    for p in paths:
        if not p.exists():
            continue
        base = f"{p.stem}-{tag}-{p.parent.name}"
        dest = dest_dir / f"{base}.md"
        i = 2
        while dest.exists():
            dest = dest_dir / f"{base}-{i}.md"
            i += 1
        write(dest, read(p))
        kept.append(dest)
    return kept


def restore_game_to(ref: str):
    """Make game/ match `ref`, except history/scrapped/ which only ever grows."""
    at_ref = set(git("ls-tree", "-r", "--name-only", ref, "--", "game").stdout.split("\n")) - {""}
    for p in sorted(GAME.rglob("*")):
        if not p.is_file():
            continue
        r = p.relative_to(ROOT).as_posix()
        if r.startswith("game/history/scrapped/"):
            continue
        if r not in at_ref:
            p.unlink()
    if at_ref:
        git("checkout", ref, "--", "game")


def discard_session(n: int, push: bool = True, trailers=None):
    if not in_git():
        raise GMError("Discarding needs git (this isn't a git checkout).")
    refuse_mid_merge()
    base = last_save_ref()
    if not base:
        raise GMError("There's no save to go back to.")
    online = remote_guard() if push else False
    stamp = dt.date.today().isoformat()
    sync_transcript(quiet=True)
    kept = _preserve_to_scrapped([log_file(n), transcript_file(n), session_file(n)], f"discarded-{stamp}")
    restore_game_to(base)
    for p in kept:
        if not p.exists():
            raise GMError(f"Lost {rel(p)} during restore; stop and check git status.")
    try:
        committed = git_commit(f"discard unsaved session S{n}\n\nRestored game/ to {base}.", trailers)
    except GMError as ex:
        raise GMError(f"game/ is back to {base} (the session is discarded in the files), but the commit failed:\n"
                      f"{indent(str(ex))}\nOnce git works, commit it with ./gm checkpoint \"discard S{n}\". The "
                      "scrapped log and transcript are kept in game/history/scrapped/.")
    if committed and push and online:
        push_or_warn()
    print(f"Session {n} discarded; game/ is back to {base}.")
    for p in kept:
        print(f"  kept {rel(p)}")


# --------------------------------------------------------------------------- transcripts

REMINDER_RE = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)


def find_jsonl():
    env = os.environ.get("DEEM_TRANSCRIPT_JSONL")
    if env:
        return Path(env) if Path(env).exists() else None
    cands = glob.glob(os.path.expanduser("~/.claude/projects/*/*.jsonl"))
    return Path(max(cands, key=os.path.getmtime)) if cands else None


def player_text(r: dict):
    """The player's words if this session-file record is a message she sent, else None (tool results,
    compaction summaries, skill loads and machine-made turns aren't hers)."""
    if r.get("type") != "user" or r.get("isCompactSummary"):
        return None
    if "turnOrigin" in r and r.get("turnOrigin") != "human":
        return None
    msg = r.get("message") if isinstance(r.get("message"), dict) else {}
    content = msg.get("content")
    if isinstance(content, list):
        if content and all(isinstance(x, dict) and x.get("type") == "tool_result" for x in content):
            return None
        text = "\n".join(x.get("text", "") for x in content if isinstance(x, dict) and x.get("type") == "text")
    else:
        text = content if isinstance(content, str) else ""
    text = REMINDER_RE.sub("", text).strip()
    if not text or text.startswith("Base directory for this skill:"):
        return None
    return text


def _fp(value) -> str:
    """A short fingerprint of any JSON-able value."""
    return hashlib.sha1(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


class ChatLog:
    """The live chat's local session file, read as the tree it is.

    Every record names its parent. When the player regenerates a reply, or edits and resends a
    message, the chat forks: the new attempt hangs off the same parent, and the old one stays in the
    file on a dead branch. The live chat is the branch that ends at the newest record. The app's
    record ids are deterministic, so a new attempt can reuse an old attempt's ids: where an id occurs
    twice, the live chat uses its last occurrence. Records with no ids, and pieces that don't connect
    to anything, are never treated as dead: only a branch seen to fork off the live one is."""

    def __init__(self, path: Path):
        self.path = path
        self.rows, self.parent, self.at = [], {}, {}
        leaf = None
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(r, dict):
                    continue
                self.rows.append(r)
                u = r.get("uuid")
                if u and not r.get("isSidechain"):
                    self.parent[u] = r.get("parentUuid") or r.get("logicalParentUuid")
                    self.at[u] = len(self.rows) - 1
                    leaf = u
        self.leaf = leaf
        self.path_ids, seen, u = [], set(), leaf
        while u and u in self.parent and u not in seen:
            seen.add(u)
            self.path_ids.append(u)
            u = self.parent[u]
        self.path_ids.reverse()  # root to leaf
        self.live = seen
        self._dead = {}
        self.start_ts = next((self.row(x).get("timestamp") for x in self.path_ids if self.row(x).get("timestamp")), "")

    def row(self, u: str) -> dict:
        return self.rows[self.at[u]] if u in self.at else {}

    def is_dead(self, u) -> bool:
        """True when record `u` sits on a branch that forked off the live chat (a regenerated or
        edited-away attempt). Unknown ids are never dead."""
        if not u or u in self.live or u not in self.parent:
            return False
        chain, x, result = [], u, False
        while True:
            if x in self._dead:
                result = self._dead[x]
                break
            if x in self.live:
                result = True
                break
            if x not in self.parent or x in chain:
                break
            chain.append(x)
            x = self.parent[x]
        for c in chain:
            self._dead[c] = result
        return result

    def keeps(self, r: dict, i: int = None) -> bool:
        """Whether a record (row `i` of the file) belongs to the live chat."""
        if r.get("isSidechain"):
            return False
        u = r.get("uuid")
        if u and u in self.live:
            return i is None or self.at.get(u) == i  # a reused id: only the occurrence the live chat uses
        return not self.is_dead(u)

    def messages(self) -> list:
        """Her messages on the live branch, in order, as (id, words, timestamp, reply): `reply` is a
        fingerprint of the GM's reply up to and including its first tool call (None if nothing answers it
        on the live branch). Every tool call carries an id the API makes new for each attempt, and the call
        is in the file before its command runs, so two attempts never share a fingerprint, even when their
        words are identical, whatever ids the app gives the records."""
        found = [(i, u, player_text(self.row(u))) for i, u in enumerate(self.path_ids)]
        found = [(i, u, t) for i, u, t in found if t is not None]
        out = []
        for k, (i, u, text) in enumerate(found):
            end = found[k + 1][0] if k + 1 < len(found) else len(self.path_ids)
            parts = []
            for x in self.path_ids[i + 1:end]:
                r = self.row(x)
                if r.get("type") != "assistant":
                    continue
                content = (r.get("message") or {}).get("content")
                parts.append(content)
                if isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_use" for b in content):
                    break
            out.append((u, text, self.row(u).get("timestamp") or "", _fp(parts) if parts else None))
        return out


_CHAT_CACHE = {}


def chat_log(path: Path) -> ChatLog:
    """The session file, parsed once per run (it only grows between tool calls)."""
    st = path.stat()
    key = (str(path), st.st_size, st.st_mtime_ns)
    if key not in _CHAT_CACHE:
        _CHAT_CACHE.clear()
        _CHAT_CACHE[key] = ChatLog(path)
    return _CHAT_CACHE[key]


def read_turns(jsonl: Path):
    """Player and GM turns from a Claude Code session file, following only the live branch: attempts
    the player regenerated or edited away are left out.

    Returns (turns, compactions, first_ts, last_ts). A GM turn is everything the GM wrote between
    two player messages, including text before tool calls and SendUserMessage messages, in order."""
    turns, compactions = [], []
    pending, pending_ts = [], None
    first_ts, last_ts = "", ""

    def flush():
        nonlocal pending, pending_ts
        txt = "\n\n".join(t.strip() for t in pending if t.strip()).strip()
        if txt:
            turns.append(("GM", pending_ts, txt))
        pending, pending_ts = [], None

    chat = chat_log(jsonl)
    for i, r in enumerate(chat.rows):
        kind, ts = r.get("type"), r.get("timestamp") or ""
        if ts:
            first_ts = min(first_ts, ts) if first_ts else ts
            last_ts = max(last_ts, ts)
        if not chat.keeps(r, i):
            continue
        msg = r.get("message") if isinstance(r.get("message"), dict) else {}
        if kind == "user":
            if r.get("isCompactSummary"):
                flush()
                compactions.append(ts)
                continue
            text = player_text(r)
            if text is None:
                continue
            flush()
            turns.append(("Player", ts, text))
        elif kind == "assistant":
            for b in msg.get("content") or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text" and b.get("text", "").strip():
                    pending_ts = pending_ts or ts
                    pending.append(b["text"])
                elif b.get("type") == "tool_use" and b.get("name") == "SendUserMessage":
                    m = (b.get("input") or {}).get("message", "")
                    if m.strip():
                        pending_ts = pending_ts or ts
                        pending.append(m)
    flush()
    return turns, compactions, first_ts, last_ts


def _fmt_ts(ts: str) -> str:
    try:
        t = dt.datetime.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc).astimezone()
        return t.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return ts


def transcripts_on() -> bool:
    try:
        cfm, _ = read_campaign()
    except GMError:
        return True
    return str(cfm.get("store_transcripts", "yes")).lower() not in ("no", "false", "off")


def start_transcript(n: int, source: str = ""):
    write(transcript_file(n),
          f"---\nsession: {n}\nexported_until:\nseen_until:\ngaps: 0\nsource: {source or ''}\n---\n"
          f"# Session {n} — transcript\n\n"
          "<!-- Player and GM turns, word for word: exported from the chat's local session file, or recorded by "
          "./gm turn new as play goes. Append-only. A GAP line marks turns that may be missing (context "
          "compression, a new chat, or a reply that wasn't recorded); the save fills them from the chat. -->\n")


def sync_transcript(quiet: bool = False, session: int = None):
    """Append new turns of the live chat to history/transcripts/S<n>.md.
    Returns the number of turns added, or None if transcripts are off / nothing to sync from."""
    fm, _ = read_now()
    if fm.get("status") != "in-play":
        return 0
    open_n = to_int(fm.get("session"))
    if session is not None and session != open_n:
        raise GMError(f"Only the open session's transcript (session {open_n}) takes new turns. A saved "
                      "session's transcript is history: closed and append-only.")
    session = open_n
    sp = session_file(session)
    if sp.exists() and parse_front(read(sp))[0].get("save"):
        raise GMError(f"Session {session} is already saved ({rel(sp)} has a save), so its transcript is closed.")
    if not transcripts_on():
        if not quiet:
            print("Transcripts are off for this game (store_transcripts: no in campaign.md).")
        return None
    jsonl = find_jsonl()
    if not jsonl:
        if not quiet:
            print("This chat has no local session file, so there's nothing to sync: each ./gm turn new records "
                  "your previous reply and her message as play goes. GAP lines mark what wasn't recorded.")
        return None
    tp = transcript_file(session)
    after, seen = "", ""
    lp = log_file(session)
    if lp.exists():
        lfm, _ = parse_front(read(lp))
        after = str(lfm.get("transcript_after", ""))
    if tp.exists():
        tfm, _ = parse_front(read(tp))
        after = max(after, str(tfm.get("exported_until", "")))
        seen = str(tfm.get("seen_until", ""))
    else:
        start_transcript(session)
    turns, compactions, first_ts, last_ts = read_turns(jsonl)
    new = [t for t in turns if t[1] and t[1] > after]
    gap_note = ""
    since = max(seen, after)
    if since and first_ts and first_ts > since:
        lost_at = [c for c in compactions if c > since]
        if lost_at:
            gap_note = (f"\n> GAP: context was compressed at {_fmt_ts(min(lost_at))}. Anything said between "
                        f"{_fmt_ts(since)} and then is missing from this file. Fill it from the chat at save "
                        f"(read_conversation), then keep this line.\n")
    if new or gap_note:
        chunks = [gap_note] if gap_note else []
        for who, ts, text in new:
            chunks.append(f"\n### {who} · {_fmt_ts(ts)}\n\n{defuse_markers(text)}\n")
        with tp.open("a", encoding="utf-8") as fh:
            fh.write("".join(chunks))
    changes = {"exported_until": max([t[1] for t in new] + [after]), "seen_until": max(last_ts, seen),
               "source": jsonl.stem}
    if gap_note:
        tfm, _ = parse_front(read(tp))
        changes["gaps"] = to_int(tfm.get("gaps")) + 1
    set_front(tp, changes)
    if (new or gap_note) and not quiet:
        print(f"transcript: +{len(new)} turns → {rel(tp)}" + (" (with a GAP line)" if gap_note else ""))
    return len(new)


def _split_turns(text: str) -> list:
    """[(who, header, body)] from a transcript file."""
    out = []
    heads = list(TURN_HEAD_RE.finditer(text))
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        chunk = text[m.start():end].strip()
        header, _, body = chunk.partition("\n")
        out.append((m.group(1), header, body.strip()))
    return out


def _story_turns(turns: list):
    """Drop OOC exchanges (an OOC player turn and the GM turn answering it). Returns (kept, skipped)."""
    kept, skip_next, skipped = [], False, 0
    for who, header, body in turns:
        if who == "Player" and body.lower().startswith("ooc"):
            skip_next, skipped = True, skipped + 1
            continue
        if who == "GM" and skip_next:
            skip_next, skipped = False, skipped + 1
            continue
        skip_next = False
        kept.append((who, header, body))
    return kept, skipped


def cmd_transcript(args):
    nfm, _ = read_now()
    status, n = nfm.get("status"), to_int(nfm.get("session"))
    if args.action == "sync":
        if status != "in-play":
            print("No session is open, so there's nothing to sync.")
            return
        added = sync_transcript(quiet=False, session=args.session)
        if added == 0:
            print("transcript: nothing new.")
        return
    if args.session is not None:
        target = args.session
    elif status == "in-play":
        # Continuing an open session in a new chat: its own story so far is what matters. A session
        # that has only just started has none yet, so show the end of the previous one.
        cur = transcript_file(n)
        target = n if cur.exists() and _story_turns(_split_turns(read(cur)))[0] else n - 1
    else:
        target = n
    tp = transcript_file(target)
    if target < 0 or not tp.exists():
        print(f"No transcript for session {target}." + ("" if transcripts_on() else " (Transcripts are off.)")
              + " Read the end of that session's chronicle in game/history/sessions/ instead.")
        return
    turns = _split_turns(read(tp))
    skipped = 0
    if not args.all:
        turns, skipped = _story_turns(turns)
    shown = turns[-args.n:]
    print(f"— last {len(shown)} turns of {rel(tp)}" + (f" (skipped {skipped} OOC turns; --all to include them)"
                                                      if skipped else "") + " —\n")
    print("\n\n".join(f"{h}\n\n{b}" for _, h, b in shown))


# --------------------------------------------------------------------------- turns (regenerated replies)
#
# The player often regenerates a reply, or edits and resends a message, instead of correcting the GM in
# a new turn. The chat then forgets the old attempt, but the files it changed (log lines, rolls, scene
# moves, card edits, names burned) would stay. So before every command, ./gm compares the chat's live
# branch with the turns it has seen, and puts game/ back to how it was when a discarded attempt began.
# The snapshots are git trees under refs/deem/turns/, local to this clone and never pushed.

TURN_KEEP = 60
TURN = {"active": False, "record": None, "source": "", "turns": []}  # set by turn_guard


def turns_enabled() -> bool:
    return os.environ.get("DEEM_TURNS", "on").strip().lower() not in ("off", "no", "false", "0", "never")


def _turn_dir() -> Path:
    d = git_dir() / "deem"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _git_bytes(*args, env=None, check=True):
    r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, env=env)
    if check and r.returncode != 0:
        raise GMError(f"git {' '.join(args)} failed:\n{r.stderr.decode('utf-8', 'replace').strip()}")
    return r


def game_tree() -> str:
    """A git tree of game/ exactly as it is on disk (ignored files aside), made with a private index so
    the real index and HEAD are untouched."""
    env = dict(os.environ, GIT_INDEX_FILE=str(_turn_dir() / "index"))
    _git_bytes("add", "-A", "--", "game", env=env)
    return _git_bytes("write-tree", env=env).stdout.decode().strip()


def _tree_changes(old: str, new: str) -> list:
    """[(A|M|D, path)] from tree `old` to tree `new`, within game/."""
    out = _git_bytes("diff-tree", "-r", "--no-renames", "--name-status", "-z", old, new, "--", "game").stdout
    parts = out.decode("utf-8", "replace").split("\0")
    return [(parts[i][:1], parts[i + 1]) for i in range(0, len(parts) - 1, 2) if parts[i]]


def restore_game_tree(tree: str, keep=frozenset()) -> list:
    """Make game/ match a tree from game_tree(), except history/scrapped/, which only ever grows, and
    the paths in `keep`. Returns the paths it changed."""
    changed = []
    for st, path in _tree_changes(tree, game_tree()):
        if path.startswith("game/history/scrapped/") or path in keep:
            continue
        p = ROOT / path
        if st == "A":
            if p.exists():
                p.unlink()
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(_git_bytes("cat-file", "blob", f"{tree}:{path}").stdout)
        changed.append(path)
    return changed


def _short_path(path: str) -> str:
    if re.fullmatch(r"game/history/logs/S\d+\.md", path):
        return "the session log"
    if re.fullmatch(r"game/history/transcripts/S\d+\.md", path):
        return "the transcript"
    return re.sub(r"\.md$", "", re.sub(r"^game/(canon/)?", "", path))


def _changed_list(paths: list, cap: int = 6) -> str:
    names = list(dict.fromkeys(_short_path(p) for p in paths))
    return ", ".join(names[:cap]) + (f" and {len(names) - cap} more" if len(names) > cap else "")


def load_turns(source: str) -> list:
    """The turns on record for this chat's session file (none if the record is from another chat)."""
    p = _turn_dir() / "turns.json"
    try:
        st = json.loads(read(p)) if p.exists() else {}
    except ValueError:
        st = {}
    return list(st.get("turns") or []) if isinstance(st, dict) and st.get("source") == source else []


def store_turns(source: str, turns: list):
    turns = turns[-TURN_KEEP:]
    keep = {f"refs/deem/turns/{t['ref']}" for t in turns}
    for ref in git("for-each-ref", "--format=%(refname)", "refs/deem/turns", check=False).stdout.split():
        if ref not in keep:
            git("update-ref", "-d", ref, check=False)
    write(_turn_dir() / "turns.json", json.dumps({"source": source, "turns": turns}, indent=1) + "\n")


# ---- play mode: a local commit per turn, GitHub a few turns behind
#
# The Claude app checks the repo at the end of every reply and stops the GM to "commit and push" if
# anything is uncommitted or unpushed. So during play the clone sits on a detached HEAD (its branch is
# remembered in git config deem.branch), ./gm commits game/ locally after every command, and GitHub gets
# only settled history: everything up to TURN_BUFFER turns back, pushed in the background as each new
# turn begins. Regenerating or editing within the buffer is then purely local: the replaced turns' commits
# are simply dropped. Going back further commits the undo on top. A save pushes everything.

TURN_BUFFER = 3


def turn_buffer() -> int:
    try:
        return max(0, int(os.environ.get("DEEM_TURN_BUFFER", TURN_BUFFER)))
    except ValueError:
        return TURN_BUFFER


def play_mode() -> bool:
    """Turn tracking works here and the clone is in play (detached, its branch remembered)."""
    return (TURN["active"] and in_git() and bool(git("config", "deem.branch", check=False).stdout.strip())
            and git("symbolic-ref", "-q", "HEAD", check=False).returncode != 0)


def enter_play_mode():
    """Detach HEAD for play, remembering the branch. Only where turns are tracked (the Claude app)."""
    if not TURN["active"] or not in_git() or merge_in_progress():
        return
    branch = git("symbolic-ref", "-q", "--short", "HEAD", check=False).stdout.strip()
    if branch:
        git("config", "deem.branch", branch)
        git("checkout", "-q", "--detach")


def _is_ancestor(a: str, b: str) -> bool:
    return bool(a) and bool(b) and git("merge-base", "--is-ancestor", a, b, check=False).returncode == 0


def _pushed_points() -> list:
    """What GitHub has, or is being sent: origin's branch, and the target of a push in flight."""
    pts = []
    origin = git("rev-parse", "-q", "--verify", f"refs/remotes/origin/{current_branch()}", check=False).stdout.strip()
    if origin:
        pts.append(origin)
    tp = _turn_dir() / "push-target"
    if tp.exists() and read(tp).strip():
        pts.append(read(tp).strip())
    return pts


def local_only_since(sha: str) -> bool:
    """True when nothing after `sha` is on GitHub (or on its way), so commits after it can be dropped."""
    return all(_is_ancestor(p, sha) for p in _pushed_points())


def commit_turn():
    """In play, keep game/ committed after every command, so a reply never ends with loose changes.
    One commit per turn, amended as the turn goes on (never once it's on GitHub)."""
    t = TURN["record"]
    if not t or not play_mode() or merge_in_progress():
        return
    if not git("status", "--porcelain", "--", "game").stdout.strip():
        return
    head = git("rev-parse", "HEAD", check=False).stdout.strip()
    amend = (t.get("commit") == head and git("log", "-1", "--format=%s").stdout.startswith("turn ")
             and local_only_since(head) and head not in _pushed_points())
    n = to_int(read_now()[0].get("session"))
    if git_commit(f"turn S{n} · {str(t.get('at', ''))[11:16]}", stored_trailers(), amend=amend):
        t["commit"] = git("rev-parse", "HEAD").stdout.strip()
        store_turns(TURN["source"], TURN["turns"])


def _push_log_warning():
    """Report a background push that failed, once."""
    d = _turn_dir()
    lp, tp = d / "push.log", d / "push-target"
    if not lp.exists() or _push_running():
        return
    text = read(lp)
    target = read(tp).strip() if tp.exists() else ""
    lp.unlink()
    m = re.search(r"exit (\d+)\s*$", text)
    if not m or m.group(1) == "0":
        return
    if tp.exists():
        tp.unlink()  # it never got there: don't count it as on GitHub
    origin = git("rev-parse", "-q", "--verify", f"refs/remotes/origin/{current_branch()}", check=False).stdout.strip()
    if target and origin and _is_ancestor(target, origin):
        return  # a later push already covered it
    print("⚠ Couldn't send settled turns to GitHub:\n" + indent(text.rsplit("exit", 1)[0].strip() or "(no reason given)")
          + "\n  If GitHub has commits this clone doesn't, stop and tell the player (./gm sync, with her OK). "
            "Otherwise it retries next turn; ./gm push sends everything.")


def _push_running() -> bool:
    pid_file = _turn_dir() / "push.pid"
    if not pid_file.exists():
        return False
    try:
        os.kill(int(read(pid_file).strip()), 0)
        return True
    except (ValueError, OSError):
        return False


def push_settled(turns: list, background: bool = True) -> str:
    """Send GitHub everything up to TURN_BUFFER turns back. Returns the commit sent, or ''."""
    if not has_remote() or len(turns) <= turn_buffer():
        return ""
    target = turns[-1 - turn_buffer()].get("head") or ""
    head = git("rev-parse", "HEAD", check=False).stdout.strip()
    if not target or not _is_ancestor(target, head):
        return ""
    if any(_is_ancestor(target, p) for p in _pushed_points()):
        return ""
    d = _turn_dir()
    pid_file = d / "push.pid"
    if background and os.environ.get("DEEM_BACKGROUND_PUSH", "on").lower() not in ("off", "no", "false", "0"):
        if _push_running():
            return ""  # one is still running; the next turn sends the newer point
        write(d / "push-target", target + "\n")
        cmd = (f'git -C "{ROOT}" push -q origin {target}:refs/heads/{current_branch()} > "{d}/push.log" 2>&1; '
               f'echo "exit $?" >> "{d}/push.log"; rm -f "{pid_file}"')
        proc = subprocess.Popen(["sh", "-c", cmd], start_new_session=True, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        write(pid_file, f"{proc.pid}\n")
        return target
    write(d / "push-target", target + "\n")
    git("push", "-q", "origin", f"{target}:refs/heads/{current_branch()}")
    return target


UNDO_SAFE = ("turn ", "checkpoint ")  # local bookkeeping: always fine to go back over
UNDO_AROUND = ("sync: ", "engine: ")  # kept as they are; the undo goes on top of them


def _commits_since(head0: str) -> list:
    """[(sha, subject)] made on this clone's own line after `head0`, oldest first. What a sync merged in
    from GitHub sits behind its merge commit and isn't listed."""
    out = git("log", "--first-parent", "--reverse", "--format=%H %s", f"{head0}..HEAD", check=False).stdout
    return [tuple(line.split(" ", 1)) if " " in line else (line, "") for line in out.split("\n") if line.strip()]


def _why_not_undo(t: dict):
    """Why game/ can't quietly go back to the start of turn `t`, or None. Turn commits and checkpoints
    are fine to go back over; a sync or an engine update in between is kept and the undo goes on top.
    A save, discard or rewind isn't something to reverse behind the player's back."""
    head0 = t.get("head") or ""
    head = git("rev-parse", "HEAD", check=False).stdout.strip()
    if not head0 or head0 == head:
        return None
    if not _is_ancestor(head0, head):
        return "the git history has moved since (a rewind or a reset)"
    for _, subj in _commits_since(head0):
        if subj.strip() and not subj.startswith(UNDO_SAFE + UNDO_AROUND):
            return f"it also committed “{subj.strip()}”"
    return None


def undo_to_turn(t: dict):
    """Put game/ back to how it was when turn `t` began. Returns (changed paths, None), or
    (None, reason) when that isn't safe to do automatically."""
    reason = _why_not_undo(t)
    if reason:
        return None, reason
    head0 = t.get("head") or ""
    since = _commits_since(head0) if head0 else []
    keep = set()
    for sha, subj in since:
        if subj.startswith("sync: "):  # what a merge brought in from GitHub stays
            keep |= {p for p in git("diff", "--name-only", f"{sha}^1", sha, "--", "game", check=False).stdout.split("\n")
                     if p.strip()}
    changed = restore_game_tree(t["tree"], keep=keep)
    if not since:
        return changed, None
    if play_mode() and all(subj.startswith(UNDO_SAFE) for _, subj in since) and local_only_since(head0):
        # Within the buffer: those turns never left this clone, so their commits are simply dropped.
        git("reset", "-q", head0)
    elif changed:
        # The undo goes on top: turns already on GitHub, or a sync or engine update in between, stay in
        # the history, which is never rewritten. In play it travels with the next settled push.
        try:
            if play_mode():
                n = to_int(read_now()[0].get("session"))
                git_commit(f"checkpoint S{n}: undo replaced turns", stored_trailers())
            else:
                do_checkpoint("undo replaced turns", stored_trailers(), push=has_remote(), quiet=True, sync=False)
        except GMError as ex:
            print(f"⚠ Undone in the files, but the commit failed: {ex}")
    return changed, None


def _msg_fp(text: str) -> str:
    return _fp(text or "")


# What the GM is told about an undo names nothing from the replaced attempt: not her old message, not the
# cards it made (their file names are their content: cast/ines-vey, facts/ines-poisoned-the-mayor). The new
# attempt reads this before it writes a word, and whatever it reads, it uses.
#
# Hiding the old attempt isn't enough, though. The new attempt gets the same chat, so it has the same
# instincts, and its first idea is very likely the reply she just threw away (S6 of the Guy game: a
# regenerate re-invented the same burned great-great-grandmother in the same cathedral square, before it
# had read a single file). So the note says what kind of replacement it was and asks for another take: the
# beat can stay if it's right (sometimes she only wants a rephrase), but not the same reply.

def undone_note(n: int, kind: str = None, take: int = 2) -> str:
    """`take` counts the versions of this reply, the first included: 2 on her first regenerate of it."""
    if kind == "regenerated":
        head = ("↺ She regenerated your reply" if n <= 1 else
                f"↺ She went back {n} turns and regenerated your reply from there")
        if take <= 2:
            head += ": she wants another take, and the old one is gone from the files."
            body = (" You have the same chat it had, so your first draft would come out close to the one she "
                    "passed on. Don't hand her that draft again. Keep what the beat needs, but write it fresh: new "
                    "wording, fresh inventions where you'd invent anyway (names, histories, images, what people "
                    "say), and a different angle where one serves the scene. Canon and her message stand.")
        else:
            head += f": this is take {take}, and the earlier ones are gone from the files."
            body = (f" She has passed on {take - 1} versions of this reply, and they came from the same chat you "
                    "have, so what isn't landing is likely the beat itself, not its wording. Take it somewhere "
                    "genuinely different this time: a different choice for the NPC, a different turn in the scene, "
                    "a different place to stop. Canon and her message stand.")
    elif kind == "edited":
        head = ("↺ She edited her message" + ("" if n <= 1 else f" from {n} turns back")
                + ", and what the old version led to is gone from the files.")
        body = (" Answer her message as it stands now, and write it fresh: where it leaves room, reach for fresh "
                "inventions over the obvious ones.")
    else:
        what = "a replaced attempt" if n <= 1 else f"{n} replaced turns"
        head = (f"↺ Undid {what} (a regenerated reply or an edited message). The files now match the chat as it "
                "stands.")
        body = " Your first draft may come out close to what the replaced attempt wrote, so write it fresh."
    return (head + body + " Work only from what you can see in the chat, re-roll anything the beat needs, and "
            "don't mention any of this. Decide the beat now, after reading this: changes chained after this command "
            "in the same call are refused.")


def count_take(anchor: str, msg_fp: str) -> int:
    """Count one more version of the reply that follows `anchor` (the last turn the chat kept) and answers
    the message with fingerprint `msg_fp`. Returns which take the coming reply is: 2 on the first regenerate."""
    st = _told_state()
    takes = st.get("takes") if isinstance(st.get("takes"), dict) else {}
    key = f"{anchor}|{msg_fp}"
    n = max(1, to_int(takes.pop(key, 1))) + 1
    takes[key] = n
    st["takes"] = dict(list(takes.items())[-TURN_KEEP:])
    write(_turn_dir() / "told.json", json.dumps(st, indent=1) + "\n")
    return n


# ---- the chain guard
#
# A reply's beat is often decided before its first tool call: the GM chains `./gm turn new` with the rolls
# and logs of the beat it has already planned. On a regenerate that plan is the first instinct the note above
# warns about, made before the note could be read. So after an undo, anything that changes the game and runs
# in the same shell (the same Bash call) as the undo is refused. Each Bash call is a new shell, so the GM's
# next call goes through. Linux only (it reads /proc); elsewhere, or outside a shell, it stays out of the way.

GUARD_SHELLS = {"bash", "sh", "dash", "zsh", "ksh", "mksh", "ash", "busybox", "fish"}
GUARD_SECONDS = 900  # a Bash call never runs longer than this
READ_ONLY_CMDS = {"prep", "card", "knows", "recall", "name", "list", "status", "resume", "validate", "audit",
                  "help", "turn"}


def chain_guard_on() -> bool:
    return os.environ.get("DEEM_CHAIN_GUARD", "on").strip().lower() not in ("off", "no", "false", "0", "never")


def _calling_shell():
    """[pid, start time] of the shell that ran this command, or None when that can't be told."""
    try:
        ppid = os.getppid()
        if Path(f"/proc/{ppid}/comm").read_text().strip() not in GUARD_SHELLS:
            return None
        start = Path(f"/proc/{ppid}/stat").read_text().rsplit(")", 1)[1].split()[19]  # field 22: starttime
        return [ppid, start]
    except (OSError, IndexError, ValueError):
        return None


def _chain_file() -> Path:
    return _turn_dir() / "undo-chain.json"


def mark_undo_chain():
    """Remember the shell an undo ran in, so changes chained after it in that shell are refused."""
    shell = _calling_shell() if chain_guard_on() else None
    p = _chain_file()
    if shell:
        write(p, json.dumps({"shell": shell, "at": dt.datetime.now().timestamp()}) + "\n")
    elif p.exists():
        p.unlink()


def clear_undo_chain():
    p = _chain_file()
    if p.exists():
        p.unlink()


def chained_after_undo() -> bool:
    if not chain_guard_on() or not in_git():
        return False
    p = _chain_file()
    if not p.exists():
        return False
    try:
        st = json.loads(read(p))
    except ValueError:
        return False
    shell = _calling_shell()
    return (bool(shell) and st.get("shell") == shell
            and dt.datetime.now().timestamp() - float(st.get("at") or 0) < GUARD_SECONDS)


def is_read_only(args) -> bool:
    if args.cmd in READ_ONLY_CMDS:
        return True
    if args.cmd == "clock":
        return getattr(args, "action", "list") in (None, "list")
    return False


def chain_refused(argv: list) -> str:
    cmd = shorten(one_line("./gm " + " ".join(shlex.quote(a) for a in argv)), 110)
    return (f"Not done: {cmd}\n  It ran in the same call as the ./gm command that undid a replaced attempt, so it was "
            "decided before you read the ↺ line. Decide the beat again, then run in your next call whatever of it "
            "is still right (a veto or ruling from her message still is).")


def undo_blocked_note(reason: str) -> str:
    return (f"⚠ A reply was regenerated or a message edited, but what the replaced attempt did can't be undone "
            f"automatically: {reason}. Tell her that, and ask how she wants it set right.")


def replaced_turn(chat: ChatLog, turns: list):
    """The index of the first turn on record that the live chat no longer has, or None.

    Needs positive evidence, never just a missing record: her message on record was edited (its id now
    holds other words), or sits on a branch that forked off, or the reply to it isn't the one on record
    (regenerated), or the live chat covers that moment and holds neither the message nor its words."""
    live = chat.messages()
    if not live:
        return None
    by_id = {m[0]: m for m in live}
    by_words = {(_msg_fp(m[1]), m[2]): m for m in live}
    latest = live[-1]
    for i, t in enumerate(turns):
        m = by_id.get(t["human"])
        if m is None and t.get("msg") and t.get("ts"):
            m = by_words.get((t["msg"], t["ts"]))  # the same message under a new id (a rebuilt file)
            if m is not None:
                t["human"] = m[0]
        if m is None:
            if chat.is_dead(t["human"]):
                return i
            if (t.get("msg") and t.get("ts") and chat.start_ts and chat.start_ts <= t["ts"]
                    and t["human"] not in chat.parent):
                return i  # the live chat reaches back past it, and it isn't there in any form
            continue
        if t.get("msg") and _msg_fp(m[1]) != t["msg"]:
            return i  # edited: the same place in the chat now holds other words
        if t.get("answer") and m[3] != t["answer"] and (m[3] is not None or m is not latest):
            return i  # the reply on record isn't the one the chat shows: regenerated
    return None


def turn_guard():
    """Runs before every command. Notices a reply the player regenerated, or a message she edited and
    resent, since ./gm last ran, and undoes whatever the discarded attempt changed, so the files match
    the chat she can see. Remembers how game/ looked when each turn began."""
    if not turns_enabled() or not in_git() or merge_in_progress():
        return
    jl = find_jsonl()
    if not jl:
        told_guard()
        return
    chat = chat_log(jl)
    msgs = chat.messages()
    if not msgs:
        return
    human, said, said_ts, reply = msgs[-1]
    TURN["active"] = True
    if read_now()[0].get("status") == "in-play":
        enter_play_mode()
    turns = load_turns(jl.stem)
    TURN["source"], TURN["turns"] = jl.stem, turns
    gone = replaced_turn(chat, turns)
    if gone is not None:
        t = turns[gone]
        changed, reason = undo_to_turn(t)
        if reason:
            print(undo_blocked_note(reason))
        else:  # even when it changed no files: the new attempt still needs to know she wants another take
            kind = _replaced_kind(chat, t)
            take = count_take(turns[gone - 1]["human"] if gone else "start", t.get("msg") or "") \
                if kind == "regenerated" else 2
            print(undone_note(len(turns) - gone, kind, take))
            mark_undo_chain()
        del turns[gone:]
    mine = next((t for t in reversed(turns) if t["human"] == human), None)
    if mine is None:
        commit_turn_leftovers(turns)
        if not play_mode() and read_now()[0].get("status") == "in-play":
            maybe_auto_checkpoint(sync=False)
        tree = game_tree()
        ref = re.sub(r"[^A-Za-z0-9-]", "", human)[:40] or "turn"
        git("update-ref", f"refs/deem/turns/{ref}", tree)
        mine = {"human": human, "msg": _msg_fp(said), "ts": said_ts, "answer": reply,
                "said": shorten(one_line(said), 70), "tree": tree, "ref": ref,
                "head": git("rev-parse", "HEAD", check=False).stdout.strip(),
                "at": dt.datetime.now().isoformat(timespec="minutes")}
        turns.append(mine)
        store_turns(jl.stem, turns)
        if play_mode():  # her new message settles the turn TURN_BUFFER back: send GitHub up to there
            _push_log_warning()
            push_settled(turns)
    elif reply and not mine.get("answer"):
        mine["answer"] = reply
        store_turns(jl.stem, turns)
    elif gone is not None:
        store_turns(jl.stem, turns)
    TURN["record"] = mine


def _replaced_kind(chat: ChatLog, t: dict):
    """'regenerated' when her message that opened turn `t` is still in the chat with the same words, 'edited'
    when its place now holds other words, None when that can't be told (a branch that forked off)."""
    m = {x[0]: x for x in chat.messages()}.get(t.get("human"))
    if m is None or not t.get("msg"):
        return None
    return "regenerated" if _msg_fp(m[1]) == t["msg"] else "edited"


def commit_turn_leftovers(turns: list):
    """Before a new turn's snapshot: anything left uncommitted (a file edited by hand after the last
    ./gm command) belongs to the turn before, so it's committed as part of that turn."""
    if turns and play_mode():
        TURN["record"] = turns[-1]
        commit_turn()
        TURN["record"] = None


# ---- turns the GM reports
#
# Some chats have no local session file: the app keeps the conversation on Anthropic's side and only runs
# tools in this workspace, so ./gm can't see the chat. Then the GM tells it where the chat stands. Every
# reply starts with `./gm turn new <id>`, passing the id of the latest turn the chat still shows. A turn
# on record after that one belongs to a reply she regenerated or a message she edited (either takes it out
# of the chat the GM sees), so it's undone. Then a new turn begins, and its id goes in the output, where
# the next reply finds it.

TOLD = "told"  # the record's source name for turns the GM reports
TURN_ID_RE = re.compile(r"T(\d+)-[a-z]{2}")


def _told_state() -> dict:
    p = _turn_dir() / "told.json"
    try:
        st = json.loads(read(p)) if p.exists() else {}
    except ValueError:
        st = {}
    return st if isinstance(st, dict) else {}


def _remember_undone(gone: list):
    """Keep the ids of undone turns for a while, so passing one later gets a clear answer."""
    st = _told_state()
    undone = [u for u in (st.get("undone") or []) if isinstance(u, dict)]
    undone += [{"id": t.get("id")} for t in gone if t.get("id")]  # ids only: nothing of what was said
    st["undone"] = undone[-TURN_KEEP:]
    write(_turn_dir() / "told.json", json.dumps(st, indent=1) + "\n")


def _new_turn_id(turns: list) -> str:
    last = TURN_ID_RE.fullmatch(turns[-1].get("id", "")) if turns else None
    n = int(last.group(1)) + 1 if last else len(turns) + 1
    used = {t.get("id") for t in turns} | {u.get("id") for u in _told_state().get("undone") or []}
    while True:
        tid = f"T{n}-" + "".join("abcdefghjkmnpqrstuvwxyz"[b % 23] for b in os.urandom(2))
        if tid not in used:
            return tid


def told_guard():
    """turn_guard where the chat can't be seen: carry on the turn the GM last opened, if any."""
    turns = load_turns(TOLD)
    if not turns:
        return
    TURN["active"] = True
    if read_now()[0].get("status") == "in-play":
        enter_play_mode()
    TURN["source"], TURN["turns"], TURN["record"] = TOLD, turns, turns[-1]


def _said(t: dict) -> str:
    return f"her message “{t['said']}”" if t.get("said") else f"turn {t.get('id', '?')}"


def _turn_text_fp(text: str) -> str:
    """A fingerprint of chat text the GM handed over, blind to the spacing a copy can change."""
    words = " ".join((text or "").split())
    return _fp(words) if words else ""


def _anchor_is_replaced(t: dict, reply_fp: str, her_fp: str) -> bool:
    """Whether the words handed over show that turn `t` itself is the one being replaced, though the GM
    named it as the latest the chat shows. A regenerate hands over the same previous reply and the same
    message that opened `t`; after compression, with no reply to hand over, the same message alone."""
    if reply_fp:
        return bool(t.get("rfp")) and t.get("rfp") == reply_fp and bool(her_fp) and t.get("hfp") == her_fp
    return bool(her_fp) and t.get("hfp") == her_fp


# ---- the transcript, recorded turn by turn
#
# With no local session file, nothing in the workspace holds the chat's words, so the GM hands them over.
# Every `./gm turn new` reads, on stdin, the GM's previous reply exactly as she saw it (`::reply`) and her
# new message (`::her`). They go into the transcript after the new turn's snapshot, so they belong to that
# turn: when she regenerates the reply or edits the message, the undo takes them out along with everything
# else, and the new attempt records them again. What wasn't handed over leaves a GAP line for the save.

TURN_TEXT_RE = re.compile(r"(?m)^::(reply|her)[ \t]*\r?$")


def stdin_text(timeout: float = 0.5) -> str:
    """Whatever was piped or here-doc'd into this command, or '' (a terminal, /dev/null, or an open pipe
    with nothing in it)."""
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return ""
        import select
        if not select.select([sys.stdin], [], [], timeout)[0]:
            return ""
        return sys.stdin.read()
    except (OSError, ValueError):
        return ""


def parse_turn_text(text: str):
    """(reply, her, problem) from `./gm turn new`'s stdin: a `::reply` line followed by the GM's previous
    reply, and a `::her` line followed by her message, in either order. Text with neither line is taken
    as her message, and `problem` says so."""
    if not text.strip():
        return "", "", None

    def body(s):
        return re.sub(r"\A(?:[ \t]*\r?\n)+", "", s).rstrip()

    heads = list(TURN_TEXT_RE.finditer(text))
    if not heads:
        return "", body(text), "it had no ::reply or ::her line, so all of it was taken as her message"
    parts, problem = {}, None
    if text[:heads[0].start()].strip():
        problem = "text before the first ::reply or ::her line was left out"
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        b = body(text[m.end():end])
        if m.group(1) in parts:
            problem = f"::{m.group(1)} came twice; the second one was used"
        parts[m.group(1)] = b
    return parts.get("reply", ""), parts.get("her", ""), problem


def _quoted_turn(text: str) -> str:
    """Chat text as it goes into a transcript: lines that would read as a turn header, a GAP line or a git
    conflict marker are indented one space, so they stay part of the text."""
    return re.sub(r"(?m)^(?=### (?:Player|GM) · |> GAP:)", " ", defuse_markers(text))


def record_turn_text(prev, reply: str, her: str, first: bool, given: bool) -> list:
    """Write the GM's previous reply and her new message into the open session's transcript, or a GAP line
    for whichever is missing. On a chat's first reply (`first`), a session carried over from another chat
    gets its continuation GAP instead of a reply. Returns lines to show the GM."""
    fm, _ = read_now()
    if fm.get("status") != "in-play":
        return []
    if not transcripts_on():
        return (["Transcripts are off for this game (store_transcripts: no), so nothing was recorded; leave out "
                 "::reply and ::her."] if given else [])
    n = to_int(fm.get("session"))
    sp = session_file(n)
    if sp.exists() and parse_front(read(sp))[0].get("save"):
        return []
    tp = transcript_file(n)
    had = tp.exists()
    if first and had and not transcript_source_is_this_chat(n):
        mark_continuation(n)
    if not had:
        start_transcript(n)
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    no_reply, no_her = not first and not reply, not her
    missing = [w for w, gone in (("your previous reply", no_reply), ("her message", no_her)) if gone]

    def gap(what, them=False):
        return (f"\n> GAP: {what}. Fill {'them' if them else 'it'} in from the chat at save (read_conversation), "
                "then keep this line.\n")

    chunks = []
    if no_reply and no_her:
        chunks.append(gap(f"her message of {now}, and the GM's reply before it, weren't recorded", them=True))
    else:
        if no_reply:
            chunks.append(gap(f"the GM's reply before her message of {now} wasn't recorded"))
        elif not first:
            at = str((prev or {}).get("at") or "").replace("T", " ")[:16] or now
            chunks.append(f"\n### GM · {at}\n\n{_quoted_turn(reply)}\n")
        chunks.append(gap(f"her message of {now} wasn't recorded") if no_her
                      else f"\n### Player · {now}\n\n{_quoted_turn(her)}\n")
    with tp.open("a", encoding="utf-8") as fh:
        fh.write("".join(chunks))
    notes = []
    if missing:
        asks = []
        if not first and not reply:
            asks.append("your previous reply, word for word, under ::reply (leave it out only when the chat was "
                        "compressed and you can't see it)")
        if not her:
            asks.append("her message under ::her")
        notes.append(f"⚠ Transcript: {' and '.join(missing)} {'were' if len(missing) > 1 else 'was'}n't recorded; "
                     "a GAP line marks it. Every turn new "
                     f"takes {' and '.join(asks)}.")
    changes = {"source": this_chat_source() or ""}
    if missing:
        changes["gaps"] = to_int(parse_front(read(tp))[0].get("gaps")) + 1
    set_front(tp, changes)
    if not missing:
        notes.append("Transcript: recorded " + ("her message." if first else "your previous reply and her message."))
    return notes


def turn_new(args):
    if find_jsonl():
        print("This chat's turns are tracked automatically from its session file, so ./gm turn new isn't needed. "
              "Skip it for the rest of the chat.")
        return
    if not args.rest:
        raise GMError("Say which turn the chat last shows: ./gm turn new <id> (the id from the latest "
                      "“Turn … begins” line you can see), or ./gm turn new start on the chat's first reply.")
    text = stdin_text()
    reply, her, problem = parse_turn_text(text)
    after = args.rest[0].strip()
    first = after.lower() in ("start", "none", "-")
    said = shorten(one_line(her or " ".join(args.rest[1:])), 70)
    turns = load_turns(TOLD)
    TURN["active"] = True
    if read_now()[0].get("status") == "in-play":
        enter_play_mode()
    TURN["source"], TURN["turns"] = TOLD, turns
    reply_fp, her_fp = ("" if first else _turn_text_fp(reply)), _turn_text_fp(her)
    if first:
        cut = 0
    elif after.lower() == "latest":
        cut = len(turns)  # after compression, when the summary dropped every id
    else:
        cut = next((i + 1 for i, t in enumerate(turns) if t.get("id", "").lower() == after.lower()), None)
        if cut is None:
            cut = len(turns)
            was = next((u for u in _told_state().get("undone") or [] if u.get("id", "").lower() == after.lower()), None)
            if was:
                print(f"⚠ Turn {after} was undone earlier, when a reply was regenerated or a message edited. If she has "
                      "switched back to that version of the chat, its changes aren't in the files: tell her, and ask. "
                      "Nothing was undone now.")
            else:
                latest = f" The latest on record is {turns[-1]['id']}." if turns else ""
                print(f"⚠ No turn {after} is on record in this clone, so nothing was undone.{latest} Pass the id from "
                      "the latest “Turn … begins” line this chat still shows.")
    if not first and cut and cut == len(turns) and _anchor_is_replaced(turns[cut - 1], reply_fp, her_fp):
        # The id named the newest turn on record, but the words handed over are the ones that opened it: she
        # regenerated it (an id the summary or ./gm resume supplied can't know that). It goes too.
        cut -= 1
    gone = turns[cut:]
    clear_undo_chain()
    if gone:
        changed, reason = undo_to_turn(gone[0])
        if reason:
            print(undo_blocked_note(reason))
        else:  # even when it changed no files: the new attempt still needs to know she wants another take
            # Her message now, against the one that opened the first replaced turn: the same words mean she
            # regenerated your reply (or resent it unchanged), other words mean she edited it.
            was = gone[0].get("hfp") or ""
            kind = None if not (was and her_fp) else ("regenerated" if was == her_fp else "edited")
            take = count_take(turns[cut - 1].get("id", "") if cut else "start", her_fp) if kind == "regenerated" else 2
            print(undone_note(len(gone), kind, take))
            mark_undo_chain()
        _remember_undone(gone)
        del turns[cut:]
    commit_turn_leftovers(turns)
    if not play_mode() and read_now()[0].get("status") == "in-play":
        maybe_auto_checkpoint(sync=False)
    tree, tid = game_tree(), _new_turn_id(turns)
    git("update-ref", f"refs/deem/turns/{tid}", tree)
    mine = {"id": tid, "human": tid, "said": said, "tree": tree, "ref": tid,
            "head": git("rev-parse", "HEAD", check=False).stdout.strip(),
            "at": dt.datetime.now().isoformat(timespec="minutes"), "rfp": reply_fp, "hfp": her_fp}
    turns.append(mine)
    store_turns(TOLD, turns)
    TURN["record"] = mine
    # After the snapshot, so the words belong to this turn: regenerating it takes them out again.
    notes = record_turn_text(turns[-2] if len(turns) > 1 else None, reply, her, first, bool(text.strip()))
    if problem:
        notes.insert(0, f"⚠ Transcript: {problem}.")
    if play_mode():  # a new turn settles the one TURN_BUFFER back: send GitHub up to there
        _push_log_warning()
        push_settled(turns)
    print(f"Turn {tid} begins. Start your next reply with: ./gm turn new {tid}  (once per reply)")
    for line in notes:
        print(line)


def told_turn(args):
    """./gm turn and ./gm turn undo, for turns the GM reports."""
    turns = load_turns(TOLD)
    if not turns:
        print("No turns on record in this chat yet. This chat has no local session file, so start every reply "
              "with ./gm turn new <the latest turn id the chat shows>, or ./gm turn new start on its first reply.")
        return
    if args.action == "undo":
        back = max(0, args.turns)
        if back >= len(turns):
            raise GMError(f"Only {len(turns) - 1} earlier turn(s) are on record in this chat.")
        t, cur = turns[-1 - back], turns[-1]
        changed, reason = undo_to_turn(t)
        if reason:
            raise GMError(f"Not undone: {reason}. Ask the player how she wants it set right.")
        # This turn, and any in between, now start where turn `t` did. They stay on record, so a later
        # regenerate or edit of any of them still finds its place.
        head = git("rev-parse", "HEAD", check=False).stdout.strip()
        for x in turns[len(turns) - back:]:
            x.update(tree=t["tree"], head=head)
            x.pop("commit", None)
            git("update-ref", f"refs/deem/turns/{x['ref']}", t["tree"])
        store_turns(TOLD, turns)
        TURN["source"], TURN["turns"], TURN["record"] = TOLD, turns, cur
        print(f"↺ Back to how things stood when {_said(t)} arrived"
              + (f": undid {_changed_list(changed)}." if changed else ". Nothing had changed since."))
        return
    cur = turns[-1]
    changed = [p for _, p in _tree_changes(cur["tree"], game_tree())]
    print(f"Latest turn on record: {cur['id']} (began {str(cur.get('at', ''))[11:16]}).")
    # A count, not names: run before this reply's ./gm turn new, the latest turn may be one she replaced.
    print("Changed since: " + (f"{len(changed)} file(s)" if changed else "nothing"))
    print(f"Turns on record in this chat: {len(turns)}. Each reply starts with ./gm turn new <the latest turn id "
          "the chat shows>, before any other command; ./gm turn undo goes back to the start of the turn before "
          "this one.")


def cmd_turn(args):
    if not turns_enabled():
        print("Turn tracking is off (DEEM_TURNS=off).")
        return
    if not in_git():
        raise GMError("Turn tracking needs git.")
    if args.action == "new":
        turn_new(args)
        return
    jl = find_jsonl()
    if not jl:
        told_turn(args)
        return
    turns = load_turns(jl.stem)
    if not turns:
        print("No turns on record in this chat yet.")
        return
    if args.action == "undo":
        back = max(0, args.turns)
        chat = chat_log(jl)
        hers = [m[0] for m in chat.messages()]  # her messages, in order
        if back >= len(hers):
            raise GMError(f"Only {len(hers) - 1} earlier message(s) of hers are in this chat.")
        since = set(hers[len(hers) - 1 - back:])
        # The first turn on record from that message on: a turn that changed nothing left no record, and
        # the state when the next one began is the same.
        t = next((t for t in turns if t["human"] in since), None)
        if t is None:
            raise GMError("No turn from that message on is on record, so there's nothing to go back to.")
        changed, reason = undo_to_turn(t)
        if reason:
            raise GMError(f"Not undone: {reason}. Ask the player how she wants it set right.")
        said = shorten(one_line(player_text(chat.row(hers[len(hers) - 1 - back])) or ""), 70)
        print(f"↺ Back to how things stood when her message “{said}” arrived"
              + (f": undid {_changed_list(changed)}." if changed else ". Nothing had changed since."))
        return
    cur = turns[-1]
    changed = [p for _, p in _tree_changes(cur["tree"], game_tree())]
    print(f"This turn: her message “{cur.get('said', '')}” (began {str(cur.get('at', ''))[11:16]}).")
    print("Changed since: " + (_changed_list(changed) if changed else "nothing"))
    print(f"Turns on record in this chat: {len(turns)}. Regenerated replies and edited messages are undone "
          "automatically; ./gm turn undo goes back to the start of the turn before this one.")


# --------------------------------------------------------------------------- boot


def build_boot_text() -> str:
    w = World()
    cfm, csecs = read_campaign()
    nfm, nsecs = read_now()
    title = cfm.get("title") or "Untitled game"
    out = [f"# BOOT — {title}", "",
           "<!-- Generated by ./gm boot --build. Don't edit by hand: edit the cards and rebuild. -->", "",
           f"Save {to_int(nfm.get('save'))} · session {to_int(nfm.get('session'))} · status {nfm.get('status')} · "
           f"{cfm.get('system', 'Deem Pure')} ({campaign_action_set()}) · engine {engine_version()}", ""]

    def section(name, body):
        body = (body or "").strip()
        if body:
            out.extend([f"## {name}", body, ""])

    stamp = " · ".join(x for x in (f"Day {nfm.get('day')}" if nfm.get("day") else "", nfm.get("date", ""),
                                    nfm.get("time", ""), name_of(w, nfm.get("place", ""))) if x)
    present = listify(nfm.get("present"))
    now_bits = []
    if stamp:
        now_bits.append(f"**{stamp}**")
    if present:
        now_bits.append("Present: " + ", ".join(name_of(w, p) for p in present))
    for key, heading in (("situation", "Situation"), ("pc right now", "PC right now"), ("danger", "Danger")):
        t = clean(nsecs.get(key, ""))
        if t:
            now_bits.append(f"**{heading}.** {t}")
    sc = [parse_clock(b) for b in bullets(nsecs.get("clocks", ""))]
    sc = [c for c in sc if c]
    if sc:
        now_bits.append("**Clocks.** " + "; ".join(
            f"{c['name']} {c['filled']}/{c['size']} ({'danger' if c['danger'] else 'progress'}"
            f"{', hidden' if c['hidden'] else ''})" for c in sc))
    section("Now", "\n\n".join(now_bits))

    sessions = numbered(GAME / "history" / "sessions")
    if sessions:
        last = Entity.load(sessions[-1])
        head = f"**{last.fm.get('title') or sessions[-1].stem}**" + (f" ({last.fm.get('days')})" if last.fm.get("days") else "")
        body = [head, last.sec("Summary")]
        le = last.sec("Loose ends")
        if le:
            body.append("Loose ends:\n" + le)
        section(f"Last session ({sessions[-1].stem})", "\n\n".join(b for b in body if b))

    rules = []
    for key, heading in (("content", "Content (absolute)"), ("rulings", "Rulings"), ("vetoes", "Vetoes")):
        t = clean(csecs.get(key, ""))
        if t:
            rules.append(f"**{heading}**\n{t}")
    section("This game's rules", "\n\n".join(rules))

    game_bits = []
    for key, heading in (("premise", "Premise"), ("genre and tone", "Genre and tone")):
        t = clean(csecs.get(key, ""))
        if t:
            game_bits.append(f"**{heading}.** {t}")
    section("The game", "\n\n".join(game_bits))

    for pc in w.pcs():
        aset, found = parse_actions(pc)
        acts = " · ".join(f"{a.capitalize()} {found.get(a, 0)}" for grp in ACTION_SETS.get(aset, {}).values() for a in grp)
        lines = [f"**{pc.name}** ({pc.id})" + (f" — {pc.sec('Now')}" if pc.sec("Now") else "")]
        for s in ("Look", "Personality"):
            if pc.sec(s):
                lines.append(f"{s}: {shorten(pc.sec(s), 600)}")
        lines.append(f"Actions ({aset}): {acts}")
        for s in ("Special abilities", "Dossier", "Standing procedures"):
            if pc.sec(s):
                lines.append(f"{s}:\n{pc.sec(s)}")
        for s in ("Body", "Mind", "Resources"):
            if pc.sec(s):
                lines.append(f"{s}: {pc.sec(s)}")
        hs = pc_harm(pc)
        if hs:
            lines.append("Harm (only where it gets in the way): " + "; ".join(harm_label(h) for h in hs))
        if armor_line(pc):
            lines.append(armor_line(pc))
        carrying = subsection(pc.sec("Gear"), "Carrying")
        if carrying:
            lines.append("Carrying:\n" + carrying)
        if pc.sec("Bonds"):
            lines.append("Bonds:\n" + pc.sec("Bonds"))
        section(f"PC — {pc.name}", "\n".join(lines))

    cast_lines = []
    for tier in ("principal", "recurring"):
        for e in sorted((n for n in w.of("npc") if n.fm.get("tier") == tier and n.status() == "active"),
                        key=lambda e: e.name.lower()):
            where = f" — at {name_of(w, e.fm['where'])}" if e.fm.get("where") else ""
            now = first_sentence(e.sec("Now"))
            cast_lines.append(f"- **{e.name}** ({e.id}, {tier}){where}" + (f": {now}" if now else ""))
    minor = [e.name for e in w.of("npc") if e.fm.get("tier") == "minor" and e.status() == "active"]
    if minor:
        cast_lines.append("- Minor, active: " + ", ".join(sorted(minor)))
    section("Cast (active)", "\n".join(cast_lines))

    threads = [f"- **{t.name}** ({t.id}){(' — clock ' + format_value(t.fm['clock'])) if t.fm.get('clock') else ''}"
               + (f": {first_sentence(t.sec('Now'))}" if t.sec("Now") else "")
               for t in sorted(w.of("thread"), key=lambda t: t.name.lower()) if t.status() == "active"]
    section("Threads (active)", "\n".join(threads))

    fronts = []
    for f in sorted(w.of("faction"), key=lambda f: f.name.lower()):
        if f.status() not in ("", "active"):
            continue
        bits = [x for x in (f"now: {first_sentence(f.sec('Current move'))}" if f.sec("Current move") else "",
                            f"next: {first_sentence(f.sec('Next move'))}" if f.sec("Next move") else "",
                            f"clock {format_value(f.fm['clock'])}" if f.fm.get("clock") else "") if x]
        fronts.append(f"- **{f.name}** ({f.id})" + (": " + " · ".join(bits) if bits else ""))
    section("Offscreen (factions)", "\n".join(fronts))

    items = []
    for i in sorted(w.of("item"), key=lambda i: i.name.lower()):
        if i.status() in ("gone", "destroyed"):
            continue
        loc = ("held by " + name_of(w, i.fm["holder"])) if i.fm.get("holder") else \
            ("at " + name_of(w, i.fm["where"])) if i.fm.get("where") else "whereabouts not recorded"
        items.append(f"- {i.name} ({i.id}) — {loc}")
    section("Items in play", "\n".join(items))

    section("Setting at a glance", clean(csecs.get("setting at a glance", "")))
    conv = []
    for key, heading in (("naming", "Naming"), ("calendar", "Calendar")):
        t = clean(csecs.get(key, ""))
        if t:
            conv.append(f"**{heading}.** {t}")
    section("Conventions", "\n\n".join(conv))

    dormant = sorted(e.name for e in w.of("npc") if e.status() == "dormant")
    quiet_threads = sorted(t.name for t in w.of("thread") if t.status() == "dormant")
    tail = []
    if dormant:
        tail.append("Dormant cast: " + ", ".join(dormant))
    if quiet_threads:
        tail.append("Dormant threads: " + ", ".join(quiet_threads))
    counts = {t: len(w.of(t)) for t in TYPES}
    if any(counts.values()):
        tail.append("Cards: " + ", ".join(f"{v} {t}" for t, v in counts.items() if v))
    section("Also on file", "\n".join(tail))
    out.append("Read next: game/gm/arc.md (behind the screen). Look anything else up with ./gm — never from memory.")
    return "\n".join(out).rstrip() + "\n"


def cmd_boot(args):
    if args.build:
        write(BOOT, build_boot_text())
        print(f"rebuilt {rel(BOOT)}")
        if not args.quiet:
            print()
            print(read(BOOT))
    else:
        print(read(BOOT) if BOOT.exists() else build_boot_text())


def cmd_resume(args):
    print(read(BOOT) if BOOT.exists() else build_boot_text())
    if PLAYER.exists():
        print("\n## The player's standing rules (engine/player.md)\n")
        print(clean(read(PLAYER)))
    print("\n## The live now.md (newer than the boot card if the story has moved)\n")
    print(clean(read(NOW)))
    n, lp = open_session()
    if lp and lp.exists():
        print(f"\n## This session so far ({rel(lp)})\n")
        print(clean(read(lp)))
        sync_transcript(quiet=True)
        tp = transcript_file(n)
        if tp.exists():
            print(f"\nEvery turn so far is in {rel(tp)} (./gm transcript tail --session {n} --n 8 --all).")
    told = load_turns(TOLD) if turns_enabled() and in_git() and not find_jsonl() else []
    if told:
        print(f"\nLatest turn on record: {told[-1]['id']}. Each reply starts with ./gm turn new <the latest turn id "
              "the chat still shows>, before any other command; if a summary dropped them all, ./gm turn new latest. "
              "Pass your previous reply under ::reply only if you can still see it word for word; if the summary "
              "swallowed it, leave ::reply out and a GAP line marks it for the save.")
    print("\nNext: run ./gm prep for the current scene, re-read game/gm/arc.md if you need the GM side, then "
          "continue from the last beat. The compression summary is not canon; the repo is.")


# --------------------------------------------------------------------------- validate


def scene_index() -> dict:
    idx = {}
    for p in numbered(GAME / "history" / "sessions"):
        for line in read(p).split("\n"):
            m = SCENE_HEAD_RE.match(line)
            if m:
                idx.setdefault(int(m.group(1)), set()).add(int(m.group(2)))
    return idx


def _enum_ok(v, allowed) -> bool:
    return isinstance(v, str) and v in allowed


def validate(w: World = None, campaign_status: str = None):
    w = w or World()
    E, W = list(w.errors), []
    ids = w.entities
    nfm, nsecs = read_now()
    open_n = to_int(nfm.get("session")) if nfm.get("status") == "in-play" else None
    scenes = scene_index()
    for b in bullets(nsecs.get("clocks", "")):
        c = parse_clock(b)
        if not c:
            W.append(f"game/now.md: Clocks: can't read {shorten(b, 60)!r} — write `- 1/4 The alarm · danger`")
        elif c["filled"] > c["size"]:
            E.append(f"game/now.md: Clocks: {c['name']} {c['filled']}/{c['size']} is over-full")
    for e in w.all:
        r = rel(e.path)
        t = e.type
        for b in e.fm.get("__bad__", []):
            E.append(f"{r}: front matter {b} has no colon (write `key: value`)")
        if t not in TYPES:
            E.append(f"{r}: unknown type {t!r}")
            continue
        folder = TYPES[t][0]
        if e.path.parent.resolve() != (GAME / folder).resolve():
            E.append(f"{r}: a {t} card belongs in game/{folder}/")
        for key in TYPES[t][2]:
            if not e.fm.get(key):
                E.append(f"{r}: missing front matter '{key}'")
        if e.fm.get("id") and e.id != e.path.stem:
            E.append(f"{r}: id {e.id!r} doesn't match the filename")
        if not ID_RE.match(e.id):
            E.append(f"{r}: id {e.id!r} must be lowercase words joined by hyphens")
        for (tt, key), allowed in ENUMS.items():
            if tt == t and e.fm.get(key) not in (None, "") and not _enum_ok(e.fm[key], allowed):
                E.append(f"{r}: {key} {format_value(e.fm[key])!r} isn't one of {', '.join(sorted(allowed))}")
        keys, secs = template_schema(t)
        for key in e.fm:
            if key != "__bad__" and key not in keys | COMMON_KEYS:
                sugg = difflib.get_close_matches(key, sorted(keys), n=1)
                W.append(f"{r}: unknown front matter {key!r}" + (f" (did you mean {sugg[0]!r}?)" if sugg else ""))
        if t not in FREEFORM_TYPES and secs:
            for name, _ in e.sections:
                if name != "_top" and name.lower() not in secs:
                    sugg = difflib.get_close_matches(name.lower(), sorted(secs), n=1)
                    W.append(f"{r}: unknown section '## {name}'" + (f" (did you mean '{sugg[0]}'?)" if sugg else "")
                             + " — ./gm won't read it")
        if t == "fact":
            for sec in ("Known by", "Suspected by", "Pointedly unaware"):
                for who, note in fact_edges(e, sec):
                    if who == "?":
                        E.append(f"{r}: {sec}: can't read {shorten(note, 70)!r} — write `- id: how (S1.2)`")
                        continue
                    if who == "public" or who.startswith("group:"):
                        pass
                    elif who not in ids:
                        sugg = w.find(who, types=KNOWER_TYPES)
                        hint = f" (did you mean {sugg[0].id}?)" if sugg else ""
                        E.append(f"{r}: {sec}: no card with id {who!r}{hint}")
                        continue
                    elif ids[who].type not in KNOWER_TYPES:
                        E.append(f"{r}: {sec}: {who} is a {ids[who].type}; knowers are people or factions")
                    if sec != "Pointedly unaware" and not ANY_REF_RE.search(note):
                        W.append(f"{r}: {sec}: {who} has no scene ref")
            for a in listify(e.fm.get("about")):
                if a not in ids:
                    W.append(f"{r}: about: no card with id {a!r}")
            if not e.sec("Truth"):
                W.append(f"{r}: Truth is empty")
        if t == "pc":
            aset, found = parse_actions(e)
            expected = [a for grp in ACTION_SETS.get(aset, {}).values() for a in grp]
            missing = [a for a in expected if a not in found]
            extra = [a for a in found if a not in expected]
            if missing:
                E.append(f"{r}: Actions is missing {', '.join(missing)}")
            if extra:
                E.append(f"{r}: Actions has {', '.join(extra)}, which aren't {aset} actions")
            if aset == "scum" and "finesse" in extra and "skulk" in missing:
                E.append(f"{r}: Scum and Villainy's sneaking action is Skulk, not Finesse (fixed in engine 0.12.1). "
                         "Rename Finesse to Skulk in the card's Actions, keeping its rating")
            camp_aset = campaign_action_set(fallback=None)
            if aset in ACTION_SETS and camp_aset and aset != camp_aset:
                W.append(f"{r}: action_set {aset} differs from campaign.md's {camp_aset}")
        if t in CLOCK_CARD_TYPES and e.fm.get("clock"):
            c = parse_clock(format_value(e.fm["clock"]) if not isinstance(e.fm["clock"], str) else e.fm["clock"])
            if not c:
                W.append(f"{r}: clock {format_value(e.fm['clock'])!r} isn't `filled/size what it counts toward` "
                         "(like `2/8 the vote`), so ./gm clock can't tick it")
            elif c["filled"] > c["size"]:
                E.append(f"{r}: clock {c['filled']}/{c['size']} is over-full")
        if t == "place" and e.fm.get("parent") and e.fm["parent"] not in ids:
            W.append(f"{r}: parent {format_value(e.fm['parent'])!r} has no card")
        if t == "item":
            holder = e.fm.get("holder")
            if holder and ID_RE.match(str(holder)) and holder not in ids:
                W.append(f"{r}: holder {holder!r} has no card")
            if holder and e.fm.get("where"):
                W.append(f"{r}: has both holder and where — holder wins; clear where")
        if t == "npc" and e.fm.get("where") and ID_RE.match(str(e.fm["where"])) and "-" in str(e.fm["where"]) \
                and e.fm["where"] not in ids:
            W.append(f"{r}: where {e.fm['where']!r} looks like an id but has no card (plain words are fine too)")
        body = clean(e.text)
        for m in PLACEHOLDER_RE.finditer(body):
            W.append(f"{r}: placeholder text {m.group(0)!r} — write the actual detail")
        for s, sc in SCENE_REF_RE.findall(body):
            s, sc = int(s), int(sc)
            if s == 0 or (s == open_n and not session_file(s).exists()):
                continue
            if s not in scenes:
                if session_file(s).exists():
                    W.append(f"{r}: S{s}.{sc} — session {s}'s file has no ### S{s}.x scene headings")
                continue
            if sc not in scenes[s]:
                W.append(f"{r}: S{s}.{sc} doesn't match a scene in {rel(session_file(s))}")
    seen = {}
    for e in w.of(*PEOPLE_TYPES):
        if norm(e.name):
            seen.setdefault(norm(e.name), []).append(e.id)
    for nm, who in seen.items():
        if len(who) > 1:
            W.append(f"two people are both called {nm!r}: {', '.join(who)}")
    try:
        cfm, _ = read_campaign()
    except GMError as ex:
        E.append(str(ex))
        cfm = {}
    for b in cfm.get("__bad__", []):
        E.append(f"game/campaign.md: front matter {b} has no colon")
    cstatus = campaign_status or cfm.get("status", "")
    if cstatus not in ("blank", "active", "finished", ""):
        W.append(f"game/campaign.md: status {format_value(cstatus)!r} isn't blank, active or finished")
    if cfm.get("action_set") not in (None, "") and not _enum_ok(cfm["action_set"], ACTION_SETS):
        E.append("game/campaign.md: action_set must be blades or scum")
    if cfm.get("romance") not in (None, "") and str(cfm["romance"]).strip().lower() not in (
            "yes", "no", "true", "false", "on", "off"):
        W.append("game/campaign.md: romance should be yes or no")
    if cstatus != "blank":
        if not cfm.get("title"):
            E.append("game/campaign.md: missing title")
        for p in listify(cfm.get("pcs")):
            if p not in ids:
                E.append(f"game/campaign.md: pcs lists {p!r}, which has no card")
    for b in nfm.get("__bad__", []):
        E.append(f"game/now.md: front matter {b} has no colon")
    if not _enum_ok(nfm.get("status"), NOW_STATUSES):
        E.append(f"game/now.md: status must be one of {', '.join(sorted(NOW_STATUSES))}")
    for key in ("session", "save"):
        if not re.fullmatch(r"\d+", str(nfm.get(key, ""))):
            E.append(f"game/now.md: {key} must be a number")
    for p in listify(nfm.get("present")):
        if ID_RE.match(p) and p not in ids:
            W.append(f"game/now.md: present lists {p!r}, which has no card")
    if nfm.get("status") != "blank" and BOOT.exists():
        m = re.search(r"^Save (\d+) ·", read(BOOT), re.M)
        if m and to_int(m.group(1)) != to_int(nfm.get("save")):
            W.append("game/boot.md is out of date: ./gm boot --build")
    for p in sorted((GAME / "history" / "sessions").glob("*.md")):
        m = re.fullmatch(r"S(\d{2,})\.md", p.name)
        if not m:
            W.append(f"{rel(p)}: session files are named S07.md")
            continue
        sfm, _ = parse_front(read(p))
        if to_int(sfm.get("session"), -1) != int(m.group(1)):
            W.append(f"{rel(p)}: front matter session doesn't match the filename")
    for path, ln in files_with_conflict_markers():
        if path.startswith(HISTORY_DIRS):
            E.append(f"{path}:{ln}: git conflict markers (<<<<<<< ======= >>>>>>>) — from a merge: keep the right "
                     "version and delete them; quoted text (a turn showing a conflict): indent each marker line "
                     "by one space")
        else:
            E.append(f"{path}:{ln}: git conflict markers (<<<<<<< ======= >>>>>>>) — keep the right version and "
                     "delete the markers")
    if in_git():
        unmerged = sorted({ln.split("\t", 1)[-1] for ln in git("ls-files", "-u", check=False).stdout.split("\n")
                           if ln.strip()})
        if unmerged:
            E.append("unfinished git merge in " + ", ".join(unmerged) + " — fix the files, git add them and "
                     "git commit --no-edit, or undo it with git merge --abort")
        elif (git_dir() / "MERGE_HEAD").exists():
            E.append("a git merge is half-done — finish it with git commit --no-edit, or undo it with git merge --abort")
    return E, W


def print_issues(E, W, quiet_ok=False):
    for e in E:
        print(f"✗ {e}")
    for x in W:
        print(f"⚠ {x}")
    if not E and not W and not quiet_ok:
        print("✓ all clear")


def cmd_validate(args):
    E, W = validate()
    print_issues(E, W)
    print(f"{len(E)} error(s), {len(W)} warning(s)")
    if E:
        raise SystemExit(1)


# --------------------------------------------------------------------------- audit


def _removed_lines(base: str, path: str) -> list:
    """[(old line number, text)] for lines removed or changed since base (lines merely moved or
    re-added verbatim, like end-of-file newline churn, don't count)."""
    removed, added = [], []
    diff = git("diff", "-U0", base, "--", path, check=False).stdout
    old_ln = 0
    for line in diff.split("\n"):
        m = re.match(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@", line)
        if m:
            old_ln = int(m.group(1))
            continue
        if line.startswith(("---", "+++", "\\")):
            continue
        if line.startswith("-"):
            removed.append((old_ln, line[1:]))
            old_ln += 1
        elif line.startswith("+"):
            added.append(line[1:])
    pool = {}
    for t in added:
        pool[t.rstrip()] = pool.get(t.rstrip(), 0) + 1
    out = []
    for ln, t in removed:
        key = t.rstrip()
        if pool.get(key):
            pool[key] -= 1
            continue
        out.append((ln, t))
    return out


def _section_map(text: str) -> dict:
    sec, out = "_front", {}
    in_front = text.startswith("---")
    for i, line in enumerate(text.split("\n"), 1):
        if in_front and i > 1 and line.strip() == "---":
            in_front = False
            sec = "_top"
            out[i] = "_front"
            continue
        m = H2_RE.match(line)
        if m and not in_front:
            sec = m.group(1).strip()
        out[i] = sec
    return out


def _edges_in_text(text: str) -> set:
    fm, body = parse_front(text)
    e = Entity(Path("x.md"), fm, parse_sections(body), text, "fact")
    return {(who, "k") for who, _ in fact_edges(e, "Known by")} | {(who, "s") for who, _ in fact_edges(e, "Suspected by")}


def audit(base: str = None):
    """Check game/ against the last save. Returns (errors, warnings, summary lines)."""
    E, W, S = [], [], []
    if not in_git():
        return E, ["not a git checkout; audit skipped"], S
    base = base or last_save_ref()
    if not base:
        return E, W, ["no saves yet: nothing to compare against"]
    status = git("diff", "--name-status", "-M", base, "--", "game").stdout
    untracked = [p for p in git("ls-files", "--others", "--exclude-standard", "--", "game").stdout.split("\n") if p]
    changes = []
    for line in status.split("\n"):
        if not line.strip():
            continue
        parts = line.split("\t")
        changes.append((parts[0][0], parts[1], parts[2] if len(parts) > 2 else None))
    changes += [("A", p, None) for p in untracked]
    added, modified, new_edges = {}, [], []
    fm_key = re.compile(r"^(" + "|".join(HISTORY_FM_KEYS) + r"):")
    for st, path, new in changes:
        if path.startswith(HISTORY_DIRS):
            if st == "D":
                E.append(f"history file deleted: {path}")
            elif st == "R":
                E.append(f"history file renamed: {path} → {new}")
            elif st == "M":
                rm = [t for _, t in _removed_lines(base, path)]
                bad = [t for t in rm if not fm_key.match(t)]
                if bad:
                    E.append(f"history rewritten in {path}: {shorten(bad[0], 90)!r}"
                             + (f" (+{len(bad) - 1} more lines)" if len(bad) > 1 else ""))
            continue
        if path.startswith("game/canon/") and path.endswith(".md") and path != "game/canon/names.md":
            if st == "D":
                E.append(f"card deleted: {path} — mark it status: dead or gone instead")
                continue
            if st == "R":
                E.append(f"card renamed: {path} → {new} — ids never change")
                continue
            if st == "A":
                added.setdefault(path.split("/")[2], []).append(Path(path).stem)
                if "/facts/" in path and (ROOT / path).exists():
                    new_edges += [(Path(path).stem, who, ks) for who, ks in _edges_in_text(read(ROOT / path))]
                continue
            modified.append(Path(path).stem)
            old = git("show", f"{base}:{path}", check=False).stdout
            smap = _section_map(old)
            for ln, txt in _removed_lines(base, path):
                sec = smap.get(ln, "")
                t = txt.strip()
                if sec == "_front" and t.startswith("id:"):
                    E.append(f"{path}: the id changed — ids never change")
                elif sec.lower() in ADD_ONLY_SECTIONS and t and not t.startswith("<!--"):
                    W.append(f"{path}: removed from {sec}: {shorten(t, 100)} — fine only if the player ruled it "
                             "(or it's a compact trim); record it in the session's Rulings")
            if "/facts/" in path:
                cur = read(ROOT / path) if (ROOT / path).exists() else ""
                new_edges += [(Path(path).stem, who, ks) for who, ks in sorted(_edges_in_text(cur) - _edges_in_text(old))]
        elif path == "game/canon/names.md" and st in ("M", "D"):
            for _, txt in _removed_lines(base, path):
                if txt.strip().startswith("-"):
                    W.append(f"names.md: removed {shorten(txt, 80)} — burned names stay burned")
        elif path == "game/campaign.md" and st == "M":
            old = git("show", f"{base}:{path}", check=False).stdout
            smap = _section_map(old)
            for ln, txt in _removed_lines(base, path):
                if smap.get(ln, "").lower() in CAMPAIGN_KEEP_SECTIONS and txt.strip() and not txt.strip().startswith("<!--"):
                    W.append(f"campaign.md: removed from {smap[ln]}: {shorten(txt, 100)} — make sure the player meant it")
    if added:
        S.append("new cards: " + "; ".join(f"{k} {', '.join(v)}" for k, v in sorted(added.items())))
    if modified:
        S.append(f"changed cards ({len(modified)}): " + ", ".join(sorted(set(modified))))
    if new_edges:
        S.append("knowledge added: " + "; ".join(f"{who} {'knows' if ks == 'k' else 'suspects'} {fid}"
                                                  for fid, who, ks in new_edges[:40])
                 + (f" (+{len(new_edges) - 40} more)" if len(new_edges) > 40 else ""))
    return E, W, S


def cmd_audit(args):
    E1, W1 = validate()
    E2, W2, S = audit(args.since)
    base = args.since or last_save_ref()
    print(f"Audit against {base or 'nothing (no saves yet)'}")
    for s in S:
        print(f"• {s}")
    print_issues(E1 + E2, W1 + W2)
    print(f"{len(E1 + E2)} error(s), {len(W1 + W2)} warning(s)")
    if E1 or E2:
        raise SystemExit(1)


# --------------------------------------------------------------------------- saving


def next_save_number(cur: int) -> int:
    """One past now.md's save and past every save tag, so a new save never reuses a number (after a
    merge, GitHub may already have the next one)."""
    used = [int(t[5:]) for t, _, _ in (save_tags() if in_git() else []) if re.fullmatch(r"save-\d+", t)]
    return max([cur] + used) + 1


def snapshot_files(paths) -> dict:
    """{path: exact bytes, or None if it doesn't exist}, to put back with restore_snapshot."""
    return {Path(p): (Path(p).read_bytes() if Path(p).exists() else None) for p in paths}


def restore_snapshot(snap: dict):
    for p, data in snap.items():
        if data is None:
            if p.exists():
                p.unlink()
        else:
            p.write_bytes(data)
    if in_git():
        git("reset", "-q", "--", "game", check=False)


def update_index(n: int, save_no: int):
    sp = session_file(n)
    sfm, _ = parse_front(read(sp)) if sp.exists() else ({}, "")
    chat = chat_link(str(sfm.get("chat", "")))
    row = (f"| S{n:02d} | {sfm.get('played', '')} | {sfm.get('days', '')} | save-{save_no:04d} | "
           f"{f'[chat]({chat})' if chat else ''} | {sfm.get('title', '')} |")
    _put_index_row(f"| S{n:02d} |", row)


def _put_index_row(prefix: str, row: str):
    if not INDEX.exists():
        write(INDEX, read(TEMPLATES / "index.md"))
    lines = read(INDEX).rstrip("\n").split("\n")
    for i, line in enumerate(lines):
        if line.startswith(prefix):
            lines[i] = row
            break
    else:
        lines.append(row)
    write(INDEX, "\n".join(lines) + "\n")


def cmd_save(args):
    nfm, _ = read_now()
    status = nfm.get("status")
    n = to_int(nfm.get("session"))
    cur = to_int(nfm.get("save"))
    trailers = trailers_for(args)
    if args.setup:
        if n != 0:
            raise GMError("--setup is only for session zero, and this game is past it.")
    elif status == "blank" or (status == "in-play" and n == 0):
        raise GMError("This is session zero. Save it with: ./gm save --setup \"Session zero\"")
    elif status != "in-play" and not args.edit:
        raise GMError("No session is open. To save edits made between sessions, use --edit.")
    if status == "in-play" and not args.setup and not session_file(n).exists():
        raise GMError(f"Write the session chronicle first: ./gm new session, then fill {rel(session_file(n))}.")
    if args.edit and status == "saved" and in_git():
        base = last_save_ref()
        changed = git("diff", "--name-only", base, "--", "game").stdout.strip() if base else "?"
        untracked = git("ls-files", "--others", "--exclude-standard", "--", "game").stdout.strip()
        if not changed and not untracked:
            print("Nothing changed since the last save.")
            return
    refuse_mid_merge()
    online = remote_guard() if (in_git() and not args.no_push) else False
    if status == "in-play":
        sync_transcript(quiet=False)
    cfm, _ = read_campaign()
    campaign_changes = {}
    if args.setup and cfm.get("status") == "blank":
        campaign_changes = {"status": "active"}
        if not cfm.get("created"):
            campaign_changes["created"] = dt.date.today().isoformat()
    E, W = validate(campaign_status="active" if campaign_changes else None)
    AE, AW, S = audit()
    for s in S:
        print(f"• {s}")
    print_issues(E + AE, W + AW, quiet_ok=True)
    if E:
        raise GMError("Fix the errors above, then save again. Nothing was committed.")
    if AE and not args.force:
        raise GMError("The audit found history or cards being destroyed (above). Fix it; use --force only if the "
                      "player explicitly ruled it. Nothing was committed.")
    # The save is all or nothing: if the commit fails, these files go back to how they were, so the
    # game isn't left claiming a save that git never recorded.
    before = snapshot_files([CAMPAIGN, NOW, session_file(n), INDEX, BOOT])
    new = next_save_number(cur)
    if campaign_changes:
        set_front(CAMPAIGN, campaign_changes)
    set_front(NOW, {"save": new, "status": "saved"})
    if status == "in-play" and not args.setup:
        set_front(session_file(n), {"save": f"save-{new:04d}"})
        update_index(n, new)
    if args.setup:
        _put_index_row("| S00 |", f"| S00 | {dt.date.today().isoformat()} | setup | save-{new:04d} |  | {args.title} |")
    write(BOOT, build_boot_text())
    if not in_git():
        print(f"Saved locally as save {new} (not a git checkout, so nothing was committed).")
        return
    tag = f"save-{new:04d}"
    try:
        committed = git_commit(f"{args.title}\n\n{tag} · session {n}", trailers)
    except GMError as ex:
        restore_snapshot(before)
        raise GMError(f"The commit failed, so nothing was saved; every file is back as it was.\n{indent(str(ex))}")
    if not committed:
        restore_snapshot(before)
        print("Nothing changed since the last save.")
        return
    tagged = True
    try:
        git_tag(tag, args.title)
    except GMError as ex:
        tagged = False
        print(f"⚠ The save is committed, but tagging it failed ({one_line(str(ex))}). ./gm re-creates the tag from "
              "the commit automatically; ./gm status does it now.")
    sha = git("rev-parse", "--short", "HEAD").stdout.strip()
    if online and push_or_warn(tags=[tag] if tagged else []):
        web = remote_web_url()
        print(f"✓ Saved {tag} ({sha}) and pushed." + (f" {web}/commit/{sha}" if web else ""))
    else:
        print(f"✓ Saved {tag} ({sha}) locally." + (" Push with ./gm push when GitHub is reachable." if has_remote() else ""))


def do_checkpoint(message: str, trailers, push: bool = True, quiet: bool = False, sync: bool = True) -> bool:
    """Commit (and push) game/ as it is now. `sync=False` skips the transcript export, for commits made
    as her new message arrives: that message belongs to the turn just starting, not the settled ones."""
    refuse_mid_merge()
    nfm, _ = read_now()
    n = to_int(nfm.get("session"))
    if sync and nfm.get("status") == "in-play":
        sync_transcript(quiet=True)
    online = remote_guard() if push else False
    if not git_commit(f"checkpoint S{n}: {message or 'session in progress'}", trailers):
        ahead = online and git("rev-list", "--count", f"origin/{current_branch()}..HEAD",
                               check=False).stdout.strip() not in ("", "0")
        if ahead and push_or_warn():
            print("Nothing new to checkpoint; pushed the commits GitHub didn't have yet.")
        elif not quiet:
            print("Nothing new to checkpoint.")
        return False
    sha = git("rev-parse", "--short", "HEAD").stdout.strip()
    pushed = online and push_or_warn()
    if not quiet or pushed:
        print(f"✓ Checkpoint {sha}" + (" pushed." if pushed else " committed locally."))
    return True


def cmd_checkpoint(args):
    if not in_git():
        raise GMError("Checkpoints need git.")
    E, _ = validate()
    if E:
        print("⚠ Checkpointing with errors (fix them before the save):")
        print_issues(E, [], quiet_ok=True)
    message = " ".join(args.message)
    if play_mode():
        # In play every command already commits locally, and settled turns go to GitHub by themselves.
        commit_turn()
        if args.no_push or not has_remote():
            print("✓ Committed locally.")
        elif args.now:
            remote_guard()
            git_push()
            print("✓ Everything so far is on GitHub, this turn included.")
        else:
            push_settled(TURN["turns"], background=False)
            print(f"✓ GitHub has everything up to {turn_buffer()} turns back; the latest turns stay in this chat "
                  "so she can regenerate them freely. --now sends those too.")
        return
    do_checkpoint(message, trailers_for(args), push=not args.no_push)


def cmd_push(args):
    if not has_remote():
        raise GMError("No remote to push to.")
    remote_guard()
    git_push()
    print("✓ pushed")


def save_tag_clashes() -> list:
    """[(tag, local commit)] for save tags that exist both here and on GitHub, naming different commits."""
    r = git("ls-remote", "--tags", "origin", "refs/tags/save-*", check=False)
    remote = {}
    for line in r.stdout.split("\n"):
        sha, _, ref = line.partition("\t")
        if not ref.startswith("refs/tags/save-"):
            continue
        name = ref[len("refs/tags/"):]
        if name.endswith("^{}"):
            remote[name[:-3]] = sha  # the peeled commit wins over the tag object
        else:
            remote.setdefault(name, sha)
    out = []
    for tag, sha in sorted(remote.items()):
        if not tag_exists(tag):
            continue
        local = git("rev-parse", f"refs/tags/{tag}^{{commit}}", check=False).stdout.strip()
        if local and local != sha and git("rev-parse", f"refs/tags/{tag}", check=False).stdout.strip() != sha:
            out.append((tag, local))
    return out


def cmd_sync(args):
    """Bring in commits GitHub has that this clone doesn't: a merge, never a rewrite.

    Unsaved work in game/ is committed first (a local checkpoint), so the merge only ever combines
    commits. If the two sides can't be combined, the merge is undone and the clone is exactly as it
    was, with that work safe in the checkpoint."""
    if not has_remote():
        raise GMError("No remote to sync with.")
    if merge_in_progress():
        raise GMError("A git merge is already half-done in this clone. Finish it (fix the files, git add them, "
                      "git commit --no-edit) or undo it (git merge --abort), then run ./gm sync again.")
    branch = current_branch()
    # No --tags here: a save tag both sides made (two chats, same save number) would make the whole fetch
    # fail. Tags that point into the fetched history come along anyway; clashes are settled below.
    r = git("fetch", "origin", branch, check=False)
    if r.returncode != 0:
        raise GMError(f"Couldn't fetch from GitHub:\n{(r.stderr or r.stdout).strip() or '(git gave no reason)'}")
    incoming = git("log", "--oneline", f"HEAD..origin/{branch}").stdout.strip()
    if not incoming:
        print("Already up to date with GitHub.")
        return
    other = [ln for ln in git("status", "--porcelain").stdout.split("\n")
             if ln.strip() and not ln[3:].strip('"').startswith("game/")]
    if other:
        raise GMError("There are uncommitted changes outside game/ (below). ./gm sync only carries game/ changes. "
                      "Commit or undo these first. Nothing was changed.\n" + indent("\n".join(other)))
    clashes = save_tag_clashes()
    trailers = trailers_for(args)
    if git("status", "--porcelain", "--", "game").stdout.strip():
        do_checkpoint("before sync", trailers, push=False, quiet=True)
        print("Unsaved changes in game/ were checkpointed locally first.")
    for tag, local_sha in clashes:
        # GitHub's tag wins, so every clone agrees on what each save number means. This clone's save
        # stays in the history (and merges in below); only its label moves.
        git("tag", "-d", tag)
        git("fetch", "-q", "origin", f"refs/tags/{tag}:refs/tags/{tag}", check=False)
        print(f"⚠ GitHub and this clone each made a {tag}. GitHub's keeps the name; this clone's (commit "
              f"{local_sha[:7]}) is still in the history. After this sync, record the merged game as a new save: "
              "./gm save --edit \"merged\".")
    msg = f"sync: merge GitHub's {branch}\n"
    if trailers:
        msg += "\n" + "\n".join(trailers) + "\n"
    r = subprocess.run(["git", "-C", str(ROOT), *git_identity_args(), "merge", "-q", "--no-edit", "-m", msg,
                        f"origin/{branch}"], capture_output=True, text=True)
    if r.returncode != 0:
        conflicts = git("diff", "--name-only", "--diff-filter=U", check=False).stdout.strip()
        git("merge", "--abort", check=False)
        raise GMError("GitHub's commits and this clone's can't be combined automatically: both changed the same "
                      "lines. The merge was undone, so this clone is exactly as it was (unsaved work is in a local "
                      "checkpoint). Show the player the files below and ask which version wins; engine/procedures/"
                      "save.md says how to finish by hand."
                      + (f"\nConflicting files:\n{indent(conflicts)}" if conflicts
                         else f"\n{(r.stderr or r.stdout).strip()}"))
    bad = files_with_conflict_markers()
    print("Brought in from GitHub:\n" + indent(incoming))
    if bad:
        print("⚠ Conflict markers came in with those commits: "
              + ", ".join(f"{p}:{ln}" for p, ln in bad) + ". Fix them before saving.")
    elif push_or_warn():
        print("Pushed the merged history to GitHub.")
    print("Next: ./gm status and ./gm validate. The boot card rebuilds at the next save.")


def cmd_rewind(args):
    tags = save_tags()
    if in_git() and recover_save_tags():
        tags = save_tags()
    if not args.target:
        if not tags:
            print("No saves yet.")
            return
        for t, date, subject in tags:
            print(f"{t}  {date}  {subject}")
        return
    target = args.target
    if re.fullmatch(r"\d+", target):
        target = f"save-{int(target):04d}"
    if target not in {t for t, _, _ in tags}:
        raise GMError(f"No save called {target}. ./gm rewind lists them.")
    nfm, _ = read_now()
    if nfm.get("status") == "in-play":
        raise GMError("A session is open. Save it or discard it first (./gm session discard --yes).")
    refuse_mid_merge()
    dirty = git("status", "--porcelain", "--", "game").stdout.strip()
    if dirty:
        raise GMError("There are unsaved edits in game/ (below). Save them with ./gm save --edit \"...\" (or undo "
                      "them) before rewinding. Nothing was changed.\n" + indent(dirty))
    if not args.yes:
        raise GMError(f"This sets the game back to {target}. Sessions saved after it move to history/scrapped/ "
                      "(nothing is deleted; git keeps everything). Confirm with --yes.")
    online = remote_guard() if not args.no_push else False
    cur = to_int(nfm.get("save"))
    at_target = set(git("ls-tree", "-r", "--name-only", target, "--", "game/history").stdout.split("\n"))
    later = []
    for sub in ("sessions", "logs", "transcripts"):
        for p in numbered(GAME / "history" / sub):
            if p.relative_to(ROOT).as_posix() not in at_target:
                later.append(p)
    new = next_save_number(cur)
    kept = _preserve_to_scrapped(later, f"rewound-{dt.date.today().isoformat()}")
    restore_game_to(target)
    set_front(NOW, {"save": new, "status": "saved"})
    write(BOOT, build_boot_text())
    tag = f"save-{new:04d}"
    try:
        git_commit(f"rewind to {target}\n\n{tag} · the game is back where {target} left it", trailers_for(args))
    except GMError as ex:
        # All or nothing: put game/ back exactly as it was (the tree was clean, so HEAD is the truth).
        for p in kept:
            if p.exists():
                p.unlink()
        restore_game_to("HEAD")
        git("reset", "-q", "--", "game", check=False)
        raise GMError(f"The commit failed, so nothing was rewound; game/ is back as it was.\n{indent(str(ex))}")
    tagged = True
    try:
        git_tag(tag, f"rewind to {target}")
    except GMError as ex:
        tagged = False
        print(f"⚠ The rewind is committed, but tagging it failed ({one_line(str(ex))}). ./gm re-creates the tag "
              "from the commit automatically; ./gm status does it now.")
    if online:
        push_or_warn(tags=[tag] if tagged else [])
    print(f"✓ Rewound to {target}; recorded as {tag}.")
    for p in kept:
        print(f"  kept {rel(p)}")


def engine_signatures(commits: list) -> dict:
    """commit -> the object ids of ENGINE_PATHS in it (None where missing), in one git call."""
    if not commits:
        return {}
    query = "".join(f"{c}:{p}\n" for c in commits for p in ENGINE_PATHS)
    r = subprocess.run(["git", "-C", str(ROOT), "cat-file", "--batch-check"], input=query,
                       capture_output=True, text=True)
    out = r.stdout.split("\n")
    sigs, n = {}, len(ENGINE_PATHS)
    for i, c in enumerate(commits):
        chunk = out[i * n:(i + 1) * n]
        sigs[c] = tuple(None if (not x.strip() or x.rstrip().endswith(" missing")) else x.split()[0] for x in chunk)
    return sigs


def engine_edited_here():
    """None if this game's committed engine files are exactly some pristine engine: any Deembase commit
    just fetched (FETCH_HEAD's history), any local 'engine: update from deembase' commit, or the game's
    first commit (made from the template). Otherwise the engine files that differ from the closest one,
    as `git diff --name-status` lines."""
    pristine = git("rev-list", "--max-count=5000", "FETCH_HEAD", check=False).stdout.split()
    pristine += git("log", "--format=%H", "--grep=^engine: update from deembase", "HEAD", check=False).stdout.split()
    roots = git("rev-list", "--max-parents=0", "HEAD", check=False).stdout.split()
    shallow = git_dir() / "shallow"
    if shallow.exists():
        # In a shallow clone the cut-off commits look like roots, but they're just wherever the clone stopped.
        cut = set(read(shallow).split())
        roots = [r for r in roots if r not in cut]
    pristine = list(dict.fromkeys(pristine + roots))
    head = engine_signatures(["HEAD"])["HEAD"]
    sigs = engine_signatures(pristine)
    if head in set(sigs.values()):
        return None
    if not pristine:
        return ["(no Deembase history to compare with)"]
    # The closest pristine version, file by file, so the list names only what was actually edited.
    files = {}
    for line in git("ls-tree", "-r", "HEAD", "--", *ENGINE_PATHS).stdout.split("\n"):
        meta, _, path = line.partition("\t")
        if path:
            files[path] = meta.split()[2]
    paths = list(files)
    query = "".join(f"{c}:{p}\n" for c in pristine for p in paths)
    out = subprocess.run(["git", "-C", str(ROOT), "cat-file", "--batch-check"], input=query,
                         capture_output=True, text=True).stdout.split("\n")
    def score(i):
        chunk = out[i * len(paths):(i + 1) * len(paths)]
        return sum(1 for p, x in zip(paths, chunk) if x.split(" ")[0] == files[p])
    best = pristine[max(range(len(pristine)), key=score)]
    return [ln for ln in git("diff", "--name-status", best, "HEAD", "--", *ENGINE_PATHS,
                             check=False).stdout.split("\n") if ln.strip()]


INSTRUCTIONS = "engine/project_instructions.md"


def copyable(text: str) -> str:
    """Text in a markdown code fence longer than any backtick run inside it, so it pastes back out whole."""
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}markdown\n{text.rstrip()}\n{fence}"


def cmd_engine_update(args):
    if args.instructions:
        if not (ROOT / INSTRUCTIONS).exists():
            raise GMError(f"No {INSTRUCTIONS} here.")
        print(f"{INSTRUCTIONS} (engine {engine_version()}), ready to copy. Give the player the whole block, "
              "exactly as printed, to paste into this game's Claude project instructions.\n")
        print(copyable(read(ROOT / INSTRUCTIONS)))
        return
    if not in_git():
        raise GMError("Needs git.")
    url = args.url or DEEMBASE_URL
    if is_deembase():
        raise GMError("This is Deembase itself; there's nothing to update from.")
    dirty = git("status", "--porcelain", "--", *ENGINE_PATHS).stdout.strip()
    if dirty and not args.force:
        raise GMError("Engine files have uncommitted changes in this game (below). Engine changes belong in "
                      "Deembase: make the change there instead, then update. --force throws these away.\n" + indent(dirty))
    old_version = engine_version()
    r = git("fetch", "-q", url, args.branch, check=False)
    if r.returncode != 0:
        raise GMError("Couldn't fetch Deembase. If it's private, attach it to this session first (add_repo "
                      "meretriciousminx-create/Deembase, read access), then run this again.\n"
                      + (r.stderr or r.stdout).strip())
    if git("cat-file", "-e", "FETCH_HEAD:engine/tools/gm.py", check=False).returncode != 0:
        raise GMError(f"{url} doesn't look like Deembase (no engine/tools/gm.py). Nothing was changed.")
    edited = engine_edited_here()
    if edited and not args.force:
        raise GMError("This game's engine files don't match any version of Deembase, so they were edited here "
                      "(below). Engine changes belong in Deembase: move the change there first, then update. "
                      "--force overwrites them. Nothing was changed.\n" + indent("\n".join(edited)))
    sha = git("rev-parse", "--short", "FETCH_HEAD").stdout.strip()
    old_instructions = git("show", f"HEAD:{INSTRUCTIONS}", check=False).stdout
    upstream = set(git("ls-tree", "-r", "--name-only", "FETCH_HEAD", "--", *ENGINE_PATHS).stdout.split("\n")) - {""}
    for p in ENGINE_PATHS:
        if git("cat-file", "-e", f"FETCH_HEAD:{p}", check=False).returncode == 0:
            git("checkout", "FETCH_HEAD", "--", p)
    tracked = set(git("ls-files", "--", *ENGINE_PATHS).stdout.split("\n")) - {""}
    for f in sorted(tracked - upstream):
        git("rm", "-q", "--", f)
    git("add", "-A", "--", *[p for p in ENGINE_PATHS if (ROOT / p).exists()])
    if git("diff", "--cached", "--quiet", check=False).returncode == 0:
        print(f"Engine already matches Deembase {sha} ({old_version}).")
        return
    print(git("diff", "--cached", "--stat").stdout)
    new_version = engine_version()
    msg = f"engine: update from deembase {sha} ({old_version} → {new_version})\n"
    trailers = trailers_for(args)
    if trailers:
        msg += "\n" + "\n".join(trailers) + "\n"
    r = subprocess.run(["git", "-C", str(ROOT), *git_identity_args(), "commit", "-q", "-F", "-"],
                       input=msg, capture_output=True, text=True)
    if r.returncode != 0:
        raise GMError(r.stderr or r.stdout)
    print(f"✓ Engine updated from Deembase {sha}: {old_version} → {new_version}. Push with ./gm push "
          "(or it goes up with the next save).")
    changelog = ENGINE / "CHANGELOG.md"
    if changelog.exists() and new_version != old_version:
        print("\nWhat changed (engine/CHANGELOG.md):\n" + "\n".join(read(changelog).split("\n")[:25]))
    new_instructions = read(ROOT / INSTRUCTIONS) if (ROOT / INSTRUCTIONS).exists() else ""
    if new_instructions and new_instructions != old_instructions:
        print(f"\n⚠ {INSTRUCTIONS} changed. The player pastes it into this game's Claude project, replacing the "
              "old instructions. Give it to her in your final message: the whole block below, from its opening "
              "fence to its closing fence, exactly as printed. Don't summarize, tidy or fix it.\n")
        print(copyable(new_instructions))
    else:
        print(f"\n{INSTRUCTIONS} didn't change: nothing for the player to paste.")


def cmd_trailers(args):
    if not in_git():
        raise GMError("Needs git.")
    if args.clear:
        p = trailer_file()
        if p.exists():
            p.unlink()
        print("Cleared the stored commit trailers.")
        return
    if args.lines:
        remember_trailers(args.lines)
        print("Stored. Every commit ./gm makes will end with:\n" + indent("\n".join(args.lines)))
        return
    t = stored_trailers()
    print("\n".join(t) if t else "No stored trailers.")


# --------------------------------------------------------------------------- status


def cmd_status(args):
    cfm, _ = read_campaign()
    nfm, _ = read_now()
    print(f"{cfm.get('title') or 'Untitled game'} · engine {engine_version()}")
    print(f"session {nfm.get('session')} · save {nfm.get('save')} · {nfm.get('status')}")
    if nfm.get("status") == "in-play":
        lp = log_file(to_int(nfm.get("session")))
        n_lines = sum(1 for ln in read(lp).split("\n") if ln.startswith("- ")) if lp.exists() else 0
        print(f"open session log: {rel(lp)} ({n_lines} entries)")
        tp = transcript_file(to_int(nfm.get("session")))
        if tp.exists():
            tt = read(tp)
            gaps = len(re.findall(r"(?m)^> GAP:", tt))
            print(f"transcript: {len(TURN_HEAD_RE.findall(tt))} turn(s) recorded"
                  + (f", {gaps} GAP line(s) for the save to fill" if gaps else ""))
    if in_git():
        tags = save_tags()
        want = to_int(nfm.get("save"))
        if want > 0 and f"save-{want:04d}" not in {t for t, _, _ in tags}:
            if recover_save_tags(only=f"save-{want:04d}"):
                tags = save_tags()
        print(f"git: {current_branch()} @ {git('rev-parse', '--short', 'HEAD', check=False).stdout.strip()} · "
              f"last save {tags[0][0] if tags else 'none yet'}")
        if want > 0 and f"save-{want:04d}" not in {t for t, _, _ in tags}:
            print(f"⚠ now.md is at save {want}, but save-{want:04d} can't be found, as a tag or in the history this "
                  "clone has. Don't discard, rewind or save until it's found: git fetch --tags --deepen=5000 origin")
        dirty = [d for d in git("status", "--porcelain", "--", "game").stdout.split("\n") if d.strip()]
        print(f"unsaved changes in game/: {len(dirty)}")
        eng = git("status", "--porcelain", "--", *ENGINE_PATHS).stdout.strip()
        if eng and not is_deembase():
            print("⚠ engine files have local changes (engine fixes belong in Deembase):\n" + indent(eng))
        if stored_trailers():
            print(f"commit trailers stored: {len(stored_trailers())}")
        if play_mode():
            local = git("rev-list", "--count", f"origin/{current_branch()}..HEAD", check=False).stdout.strip() or "?"
            print(f"in play: every turn is committed here; GitHub stays {turn_buffer()} turns behind "
                  f"({local} commit(s) not there yet). HEAD is detached on purpose.")
        jl = find_jsonl() if turns_enabled() else None
        if jl:
            print(f"regenerated replies: undone automatically ({len(load_turns(jl.stem))} turn(s) on record in this chat)")
        elif turns_enabled():
            told = load_turns(TOLD)
            if told:
                print(f"regenerated replies and the transcript: by ./gm turn new (no local session file in this "
                      f"chat; {len(told)} turn(s) on record, latest {told[-1]['id']})")
            else:
                print("regenerated replies and the transcript: no local session file in this chat, so start every "
                      "reply with ./gm turn new <latest turn id> (start, on the chat's first reply), passing your "
                      "previous reply and her message on stdin")
    E, W = validate()
    print(f"validate: {len(E)} error(s), {len(W)} warning(s)" + (" — run ./gm validate" if E or W else ""))


# --------------------------------------------------------------------------- cli


def build_parser():
    p = argparse.ArgumentParser(prog="gm", description="Deembase game-master tool. Run from the repo root.",
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="Most used: prep, card, knows, recall, name, roll, scene, log, resume, "
                                       "checkpoint, save.")
    sub = p.add_subparsers(dest="cmd", metavar="<command>")

    def add(name, fn, help_, **kw):
        sp = sub.add_parser(name, help=help_, description=help_, **kw)
        sp.set_defaults(fn=fn)
        return sp

    def trailer(sp):
        sp.add_argument("--trailer", action="append", default=[],
                        help="a line to end the commit message with (repeatable). Default: the stored ones "
                             "(./gm trailers)")

    sp = add("prep", cmd_prep, "Scene prep: cards for who's here, what each knows and doesn't, hazards between them.")
    sp.add_argument("who", nargs="*", help="people and factions (names or ids); @place for the location")
    sp.add_argument("--place", help="the location (same as @place)")
    sp.add_argument("--intimate", action="store_true",
                    help="a scene turning sexual: add each person's In bed notes (romance games)")

    sp = add("card", cmd_card, "Show one card, with what the person knows.")
    sp.add_argument("name", nargs="+")
    sp.add_argument("--history", action="store_true", help="include the History section")
    sp.add_argument("--intimate", action="store_true", help="include their In bed notes (romance games)")

    sp = add("knows", cmd_knows, "Who knows a fact, or what a person knows and doesn't.")
    sp.add_argument("target", nargs="+", help="a person, faction or fact")

    sp = add("recall", cmd_recall, "Search canon, session chronicles, logs and transcripts.")
    sp.add_argument("words", nargs="+")
    sp.add_argument("--scope", choices=["canon", "history", "transcripts", "all"], default="all")
    sp.add_argument("--any", action="store_true", help="match any word instead of all")
    sp.add_argument("--max", type=int, default=12)
    sp.add_argument("--scrapped", action="store_true", help="also search scrapped sessions (not canon)")

    sp = add("name", cmd_name, "Check a new name against every name already in use.")
    sp.add_argument("candidate", nargs="+")

    sp = add("list", cmd_list, "List cards.")
    sp.add_argument("type", nargs="?")
    sp.add_argument("--status")
    sp.add_argument("--tier")

    sp = add("new", cmd_new, "Make a card from its template (types: pc npc fact place faction thread item doc lore), "
                            "or the session chronicle (new session).")
    sp.add_argument("type")
    sp.add_argument("name", nargs="*")
    sp.add_argument("--id", help="choose the id instead of deriving it from the name")
    sp.add_argument("--set", action="append", metavar="KEY=VALUE", help="set front matter (repeatable)")
    sp.add_argument("--force", action="store_true", help="create even if the name collides")

    sp = add("set", cmd_set, "Set front matter on a card: ./gm set kit-marrow where=the-lantern last_seen=S7.4")
    sp.add_argument("id")
    sp.add_argument("pairs", nargs="+", metavar="KEY=VALUE")
    sp.add_argument("--force", action="store_true", help="allow a key the template doesn't have")

    sp = add("add", cmd_add, "Add a bullet to a card section: ./gm add kit-marrow Voice '\"Worth it.\" (S5.12)'")
    sp.add_argument("id")
    sp.add_argument("section", help="section name; Parent/Sub for a ### subsection (Gear/Carrying)")
    sp.add_argument("text", nargs="+")
    sp.add_argument("--new", action="store_true", help="create a section the template doesn't have")

    sp = add("learn", cmd_learn, "Record that someone knows a fact: ./gm learn <fact> <who> \"how (S7.3)\"")
    sp.add_argument("fact")
    sp.add_argument("who", help="person/faction id or name, public, or group:<name>")
    sp.add_argument("how", nargs="+")

    sp = add("suspect", cmd_suspect, "Record that someone suspects a fact: ./gm suspect <fact> <who> \"why (S7.3)\"")
    sp.add_argument("fact")
    sp.add_argument("who")
    sp.add_argument("how", nargs="+")

    sp = add("roll", cmd_roll, "Roll dice. Give an action (reads the PC's rating) or a number of dice.")
    sp.add_argument("action", help="an action name (sway, prowl...) or a number")
    sp.add_argument("--pos", help="controlled, risky or desperate: how bad failure gets (required)")
    sp.add_argument("--eff", help="limited, standard or great: how much one action gets done (required)")
    sp.add_argument("--bonus", type=int, default=0, help="extra dice (+1d from an ability, assist; -1 for moderate harm)")
    sp.add_argument("--stakes", help="the one threat at stake, printed and logged (required)")
    sp.add_argument("--fortune", action="store_true", help="a fortune roll (the world, not the PC)")
    sp.add_argument("--clock", help="a clock this roll works on: a success ticks it by effect (a fortune roll: "
                                    "1, 2, 3 or 5 by result)")
    sp.add_argument("--pc", help="which PC, if there's more than one")

    sp = add("harm", cmd_harm, "Her injuries: list, add \"<injury>\" <1|2|3>, heal \"<injury>\" [levels].")
    sp.add_argument("action", nargs="?", choices=["list", "add", "heal"], default="list")
    sp.add_argument("what", nargs="*", help="the injury, specifically; add: then its level")
    sp.add_argument("--level", type=int, help="add: 1 lesser, 2 moderate, 3 severe")
    sp.add_argument("--why", help="heal: what healed it, for the log")
    sp.add_argument("--pc", help="which PC, if there's more than one")

    sp = add("resist", cmd_resist, "Special armor: resist a consequence with an action rated 4+ (one use per breather). "
                                   "No action shows what's ready.")
    sp.add_argument("action", nargs="?", help="the armored action she uses (not the one rolled for the consequence)")
    sp.add_argument("how", nargs="*", help="what she resists, and how she uses the action")
    sp.add_argument("--steps", type=int, choices=[2, 3], default=2, help="2, or 3 for a description that fits "
                                                                        "especially well or is a joy to read")
    sp.add_argument("--no-roll", action="store_true", help="the consequence didn't come from the last roll")
    sp.add_argument("--pc", help="which PC, if there's more than one")

    sp = add("breather", cmd_breather, "A stretch of safety she called: armor refreshes, lesser harm goes, and it "
                                       "lists what needs care.")
    sp.add_argument("--pc", help="which PC, if there's more than one")

    sp = add("clock", cmd_clock, "Clocks for what one roll can't settle: list, new, tick, done. "
                                 "./gm clock new \"Interior patrols\" 6; ./gm clock tick \"Interior patrols\" 2")
    sp.add_argument("action", nargs="?", choices=["list", "new", "tick", "done"], default="list")
    sp.add_argument("name", nargs="*", help="the clock's name (what it counts toward or the danger it is)")
    sp.add_argument("--size", type=int, help="new: 4, 6, 8 or 12 segments")
    sp.add_argument("--danger", action="store_true", help="new: a danger clock (ticks on consequences)")
    sp.add_argument("--hidden", action="store_true", help="new: behind the screen (her character can't know it)")
    sp.add_argument("--on", help="new: put it on this thread or faction card instead of the scene")
    sp.add_argument("--filled", type=int, default=0, help="new: segments already filled")
    sp.add_argument("--n", type=int, help="tick: how many segments (default 1; negative winds it back)")
    sp.add_argument("--why", help="tick, done: what moved it, for the log")
    sp.add_argument("--force", action="store_true", help="new --on: replace the card's existing clock")

    sp = add("scene", cmd_scene, "Move the story: update now.md and log the scene. "
                                 "./gm scene --time evening --place the-lantern --present kit,bo \"Ines walks in\"")
    sp.add_argument("text", nargs="*", help="what's happening (logged)")
    sp.add_argument("--day")
    sp.add_argument("--date")
    sp.add_argument("--time")
    sp.add_argument("--place", help="place id or name")
    sp.add_argument("--present", help="comma-separated people (ids or names)")
    sp.add_argument("--pc-now", help="replace now.md's 'PC right now' (wearing, carrying, state)")
    sp.add_argument("--situation", help="replace now.md's Situation")

    sp = add("log", cmd_log, "Add a line to the session log. ./gm log help lists the kinds.")
    sp.add_argument("kind")
    sp.add_argument("text", nargs="*")

    sp = add("session", cmd_session, "Session bookkeeping: start, show, discard.")
    sp.add_argument("action", choices=["start", "show", "discard"])
    sp.add_argument("--chat", help="this chat's id or link, for the record")
    sp.add_argument("--yes", action="store_true")
    sp.add_argument("--no-push", action="store_true")
    trailer(sp)

    sp = add("transcript", cmd_transcript, "Transcripts: sync (export new turns of this chat) or tail (last turns).")
    sp.add_argument("action", choices=["sync", "tail"])
    sp.add_argument("--n", type=int, default=6)
    sp.add_argument("--session", type=int)
    sp.add_argument("--all", action="store_true", help="tail: include OOC turns")

    sp = add("boot", cmd_boot, "Print the boot card, or rebuild it with --build.")
    sp.add_argument("--build", action="store_true")
    sp.add_argument("--quiet", action="store_true")

    add("resume", cmd_resume, "After context compression: boot card, player rules, live now, this session's log.")
    add("status", cmd_status, "Where things stand: session, save, git, validation.")
    add("validate", cmd_validate, "Check every file for format and reference errors.")

    sp = add("audit", cmd_audit, "Validate, then check changes since the last save (history intact, nothing lost).")
    sp.add_argument("--since", help="compare with this ref instead of the last save")

    sp = add("save", cmd_save, "Save: validate, audit, bump the save number, rebuild boot, commit, tag, push.")
    sp.add_argument("title")
    sp.add_argument("--setup", action="store_true", help="the session-zero save of a new game")
    sp.add_argument("--edit", action="store_true", help="save edits made between sessions")
    sp.add_argument("--force", action="store_true", help="save despite audit errors (only on the player's ruling)")
    sp.add_argument("--no-push", action="store_true")
    trailer(sp)

    sp = add("checkpoint", cmd_checkpoint, "Commit and push the session so far (no save number). In play, turns are "
                                           "committed as they happen and GitHub stays a few turns behind; --now "
                                           "sends everything.")
    sp.add_argument("message", nargs="*")
    sp.add_argument("--no-push", action="store_true")
    sp.add_argument("--now", action="store_true", help="in play: send GitHub everything, the latest turns included")
    trailer(sp)

    add("push", cmd_push, "Push commits and save tags to GitHub.")
    add("sync", cmd_sync, "Bring in commits GitHub has that this clone doesn't (a merge; nothing is rewritten).")

    sp = add("rewind", cmd_rewind, "List saves, or set the game back to one (nothing is deleted).")
    sp.add_argument("target", nargs="?")
    sp.add_argument("--yes", action="store_true")
    sp.add_argument("--no-push", action="store_true")
    trailer(sp)

    sp = add("engine-update", cmd_engine_update, "Copy the latest engine from Deembase into this game (never touches game/).")
    sp.add_argument("--url", help=f"default {DEEMBASE_URL}")
    sp.add_argument("--branch", default="main")
    sp.add_argument("--force", action="store_true")
    sp.add_argument("--instructions", action="store_true",
                    help="change nothing: print this game's project instructions, ready to copy")
    trailer(sp)

    sp = add("trailers", cmd_trailers, "Store the lines every commit should end with (attribution), or show them.")
    sp.add_argument("lines", nargs="*")
    sp.add_argument("--clear", action="store_true")

    sp = add("turn", cmd_turn, "This turn so far: what changed since her message arrived. Regenerated replies and "
                               "edited messages are undone; `undo` goes back to an earlier turn's start. Where the "
                               "chat has no local session file, start every reply with `new <latest turn id>` "
                               "(`new start` on the chat's first reply), with a here-doc on stdin holding "
                               "`::reply` (your previous reply, word for word) and `::her` (her message): the "
                               "transcript is recorded from it.")
    sp.add_argument("action", nargs="?", choices=["status", "undo", "new"], default="status")
    sp.add_argument("rest", nargs="*", help="new: the latest turn id the chat shows (start on the chat's first "
                                            "reply; latest when a summary dropped every id)")
    sp.add_argument("--turns", type=int, default=1,
                    help="undo: how many turns before this one to go back (default 1; 0 = just this turn so far)")

    add("help", lambda a: p.print_help(), "Show this help.")
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "fn", None):
        parser.print_help()
        return 0
    if args.cmd == "log" and args.kind.lower() == "help":
        print("\n".join(f"  {k:9} {v}" for k, v in LOG_KINDS.items()))
        return 0
    if args.cmd != "help":
        try:
            turn_guard()
        except Exception as ex:  # never let the regenerate check block the command itself
            print(f"⚠ Couldn't check for a regenerated reply: {ex}", file=sys.stderr)
        try:
            refused = not is_read_only(args) and chained_after_undo()
        except Exception:  # the guard never breaks a command
            refused = False
        if refused:
            print(f"✗ {chain_refused(sys.argv[1:] if argv is None else list(argv))}", file=sys.stderr)
            return 1
    code = 0
    try:
        args.fn(args)
    except GMError as ex:
        print(f"✗ {ex}", file=sys.stderr)
        code = 1
    except BrokenPipeError:
        pass
    except SystemExit as ex:  # ./gm name exits non-zero on a clash, so `./gm name X && ./gm log ...` stops
        code = ex.code if isinstance(ex.code, int) else 1
    try:
        commit_turn()  # in play, the reply never ends with loose changes for the app to stop on
    except Exception as ex:
        print(f"⚠ Couldn't commit this turn locally: {ex}", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
