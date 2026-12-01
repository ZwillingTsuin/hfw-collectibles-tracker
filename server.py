"""
hfw-collectibles-tracker: a local page that shows which collectibles a Horizon Forbidden West (PC) save has.

  python server.py [--port 4790] [--no-browser] [--folder SAVES] [--settings FILE] [--pack-source URL]

Standard library only. The server binds 127.0.0.1. Save files are opened for reading only; nothing is written
into the save folder. This program writes only its settings file, its log (logs/) and, if you download a map
pack, map/extra/.
It goes online only for such a download.

GPL-3.0, see LICENSE.
"""
import sys

if sys.version_info < (3, 9):  # checked first; keep this file readable for older versions, so the message shows
    sys.exit("hfw-collectibles-tracker needs Python 3.9 or newer (tested with 3.13). This is Python "
             + sys.version.split()[0] + ". Get a current one from https://www.python.org/downloads/")

import argparse
import json
import os
import platform
import re
import struct
import subprocess
import threading
import time
import urllib.request
import webbrowser
import zlib
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor"))
sys.path.insert(1, str(ROOT))
import hfwsave  # noqa: E402
from hfwsave import decoder, ggds, progress  # noqa: E402
import mappacks  # noqa: E402
import tracklog  # noqa: E402
from tracklog import log  # noqa: E402

NAME = "hfw-collectibles-tracker"
VERSION = "0.1.0"
ISSUES = "https://github.com/ZwillingTsuin/hfw-collectibles-tracker/issues/new"

DATA_FILE = ROOT / "data" / "collectables.json"
PLACES_FILE = ROOT / "data" / "places.json"
MAP_DIR = ROOT / "map"
EDGE_FILE = MAP_DIR / "edge.png"
ICON_DIR = ROOT / "web" / "icons"
WEB = ROOT / "web"
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/app.css": ("app.css", "text/css"), "/icons.js": ("icons.js", "text/javascript"),
          "/vendor/leaflet/leaflet.js": ("vendor/leaflet/leaflet.js", "text/javascript"),
          "/vendor/leaflet/leaflet.css": ("vendor/leaflet/leaflet.css", "text/css"),
          **{f"/vendor/leaflet/images/{n}.png": (f"vendor/leaflet/images/{n}.png", "image/png")
             for n in ("layers", "layers-2x", "marker-icon", "marker-icon-2x", "marker-shadow")}}
DEFAULT_PORT = 4790
POLL_S = 3        # how often the save folder is looked at
SETTLE_S = 1.5    # a file younger than this may still be written by the game
TRIES = 3         # attempts before a save that cannot be read is left alone
SEARCH = 30       # how far back to look for a save that can be read
RESTART = 42      # exit code of a restarted server that wants to be restarted again
CHILD_ENV = "HFWDT_RESTARTED"
LONG_POLL_S = 25
FOG_SLOT, FOG_SIDE = 190, 256
GROUPS = ("site", "quest", "unclear")
# The page may load and contact nothing but this server (the browser enforces it).
CSP = ("default-src 'none'; script-src 'self'; "
       "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


# ---------------------------------------------------------------- the default save folder
GAME_FOLDER = "Horizon Forbidden West Complete Edition"


def documents_dir():
    """The Documents folder as Windows knows it. It can be moved, for example into OneDrive or to another drive.
    -> Path or None (not Windows, or Windows does not say)."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

        # FOLDERID_Documents {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
        folder = GUID(0xFDD39AD0, 0x238F, 0x46AF, (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
        out = ctypes.c_wchar_p()
        ask = ctypes.windll.shell32.SHGetKnownFolderPath
        ask.argtypes = [ctypes.POINTER(GUID), wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_wchar_p)]
        result = ask(ctypes.byref(folder), 0, None, ctypes.byref(out))
        path = out.value
        ctypes.windll.ole32.CoTaskMemFree(out)
        if result == 0 and path:
            return Path(path)
    except (OSError, AttributeError, ValueError):
        pass
    try:
        import winreg
        key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            return Path(os.path.expandvars(winreg.QueryValueEx(k, "Personal")[0]))
    except (OSError, ImportError):
        return None


def default_save_dir():
    """$HFWSAVE_SAVE_DIR, else the game's folder in the Documents folder Windows reports, else in ~/Documents.
    Of the last two the one that exists counts."""
    if os.environ.get(ggds.SAVE_DIR_ENV):
        return hfwsave.default_save_dir()
    documents = documents_dir()
    candidates = ([documents / GAME_FOLDER] if documents else []) + [hfwsave.default_save_dir()]
    return next((c for c in candidates if c.is_dir()), candidates[0])


# ---------------------------------------------------------------- paths shown on the page
def pretty(text, home=None):
    """A path (or a message holding paths) without the user profile folder, which carries the user's name."""
    if not isinstance(text, str):
        return text
    parts = [re.escape(p) for p in re.split(r"[\\/]+", str(home or Path.home())) if p]
    if not parts:
        return text
    # any kind of slash, also doubled as in error messages, and as a file:// address
    profile = r"(?:file:/+)?/*" + r"[\\/]+".join(parts) + r"(?![^\\/'\"\s:])"
    text = re.sub(profile + r"[\\/]+", "", text, flags=re.I)
    return re.sub(profile, "%USERPROFILE%", text, flags=re.I)


# ---------------------------------------------------------------- collectables list
def clean(text):
    """Game texts may carry markup such as <sup>...</sup>."""
    return re.sub(r"<[^>]*>|\ufffd", "", text) if isinstance(text, str) else text


def load_collectables(path=DATA_FILE):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if data.get("format") != 1:
        raise ValueError(f"{path.name}: unknown format {data.get('format')!r}")
    return data


# ---------------------------------------------------------------- "done" rules
READABLE_RULES = ("fact", "quest", "container")
NOTHING_DONE = {"fact": frozenset(), "quest": frozenset(), "container": frozenset()}


def _facts(tree):
    return {fact for fact, entries in progress.fact_values(tree).items()
            if any(name == "bool" and value for _, name, value in entries)}


def _quests(tree):
    # not hfwsave.progress.quests: that also needs the objectives, which a damaged quest block may lack
    return {q["QuestResourceUUID"] for q in tree["QuestSystem"]["Story"]["QuestSaves"] if q["State"] == "Succeeded"}


def _containers(tree):
    return {c["guid"] for c in progress.loot_containers(tree) if not c["items"]}


BLOCKS = {"fact": ("facts", _facts), "quest": ("quests", _quests), "container": ("loot containers", _containers)}


def ticks(tree, problems=None):
    """What a decoded save has ticked off, one id set per kind of rule:
    fact = facts that are true, quest = quests that succeeded, container = loot containers that are empty.
    Each block is read on its own: one that cannot be read is None (unknown, which is not the same as "nothing
    done"), and its error goes into problems."""
    done = {}
    for kind, (_, read) in BLOCKS.items():
        try:
            done[kind] = read(tree)
        except Exception as e:  # the decoder leaves out or garbles what it cannot read
            done[kind] = None
            if problems is not None:
                problems[kind] = e
    return done


def readable(rule):
    return bool(rule) and rule.get("by") in READABLE_RULES


def is_lost(rule, done):
    """The save records this, but the block that would say it could not be read from this save."""
    return readable(rule) and done[rule["by"]] is None


def is_done(rule, done):
    """Whether the save has done this. A missing or unknown rule is never done."""
    if not readable(rule) or done[rule["by"]] is None:
        return False
    ids = rule.get("ids") or [rule.get("id")]
    return any(i in done[rule["by"]] for i in ids)


# ---------------------------------------------------------------- what the page gets
def view(data, done):
    """Split the items into what the page may show, and count them.

    Hard rule: only group "site" becomes a map marker. "quest" entries leave this function without any position.
    "unclear" entries keep theirs so the page can show one on demand, marked as unconfirmed.

    What counts: every item of a type the save can tick. A type without any readable rule has no count of done
    items. A type with "unmatched" entries (captures known to the save but not to a map spot) counts those plus
    its items with a readable rule; its other spots are only shown.
    What this save cannot be read for ("lost") is neither done nor missing and is left out of the counts.
    -> {"markers", "quests", "unclear", "types", "counts": {"site", "quest", "all", "datapoints": [done, total]}}"""
    out = {"markers": [], "quests": [], "unclear": []}
    counts = {k: [0, 0] for k in ("site", "quest", "all", "datapoints")}
    types = {t["id"]: {"id": t["id"], "title": clean(t["title"]), "group": t["group"], "done": 0, "total": 0,
                       "items": 0, "lost": 0, "readable": False, "extra": bool(t.get("unmatched"))} for t in data["types"]}
    can_tick = {i["type"] for i in data["items"] if readable(i.get("done"))}

    def count(type_id, have, group=None):
        t = types[type_id]
        t["done"] += have
        t["total"] += 1
        keys = ["all"] + [group] * (group in ("site", "quest")) + ["datapoints"] * (t["group"] == "datapoints")
        for key in keys:
            counts[key][0] += have
            counts[key][1] += 1

    for t in data["types"]:
        for entry in (t.get("unmatched") or {}).get("entries", []):
            types[t["id"]]["readable"] |= readable(entry.get("done"))
            if is_lost(entry.get("done"), done):
                types[t["id"]]["lost"] += 1
            else:
                count(t["id"], is_done(entry.get("done"), done))
    for d in data["items"]:
        group = d["group"] if d["group"] in GROUPS else "unclear"
        t = types[d["type"]]
        known = readable(d.get("done"))
        have = is_done(d.get("done"), done)
        lost = is_lost(d.get("done"), done)
        t["items"] += 1
        t["lost"] += lost
        t["readable"] |= known
        if not lost and (known or (d["type"] in can_tick and not t["extra"])):
            count(d["type"], have, group)
        item = {"id": d["id"], "type": d["type"], "name": clean(d.get("name")), "kind": clean(d.get("kind")),
                "collected": have, "readable": known and not lost, "lost": lost}
        if group == "site" and d.get("pos"):
            out["markers"].append(item | {"pos": d["pos"][:2]})
        elif group == "quest":
            q = d.get("quest")
            out["quests"].append(item | {"quest": q and {k: clean(q.get(k)) for k in ("name", "section", "how")}})
        else:  # unclear, an unknown group, or a site entry without a position
            out["unclear"].append(item | {"pos": d["pos"][:2] if d.get("pos") else None})
    out["types"] = list(types.values())
    out["counts"] = counts
    return out


def load_places(path=PLACES_FILE):
    """Campfires and settlements, for orientation only."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))["places"]
    except (OSError, ValueError, KeyError):
        return []


# ---------------------------------------------------------------- saves (read-only)
def is_save_name(name):
    stem, ext = os.path.splitext(name)
    return ext.lower() == ".dat" and stem.rstrip("0123456789") in ggds.KINDS


def scan(source):
    """-> [(mtime_ns, size, path)] of the save file, or of the saves in the folder and its direct sub-folders
    (the game keeps one sub-folder per user), newest first. Looks at file names and times only."""
    p = Path(source)
    found = []

    def add(path, st):
        found.append((st.st_mtime_ns, st.st_size, str(path)))

    if p.is_file():
        add(p, p.stat())
    else:
        def walk(folder, depth):
            with os.scandir(folder) as it:
                for e in it:
                    try:
                        if e.is_file() and is_save_name(e.name):
                            add(e.path, os.stat(e.path))
                        elif depth and e.is_dir(follow_symlinks=False):
                            walk(e.path, depth - 1)
                    except OSError:
                        pass
        walk(p, 1)
    return sorted(found, reverse=True)


def png_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png_indexed(width, height, pixels, palette, alphas=b""):
    """8-bit palette PNG. pixels: width*height bytes, palette: up to 256 (r, g, b), alphas: opacity per colour."""
    rows = b"".join(b"\0" + pixels[y * width:(y + 1) * width] for y in range(height))
    return (b"\x89PNG\r\n\x1a\n"
            + png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0))
            + png_chunk(b"PLTE", bytes(c for rgb in palette for c in rgb))
            + (png_chunk(b"tRNS", alphas) if alphas else b"")
            + png_chunk(b"IDAT", zlib.compress(rows, 9))
            + png_chunk(b"IEND", b""))


# The fog is laid over the map as a dark veil. Fog values: 0 never seen, about 94 uncovered by a Tallneck,
# 255 walked there; from FOG_CLEAR on the veil is fully transparent.
FOG_CLEAR, FOG_ALPHA = 200, 0.72
FOG_PALETTE = [(11, 8, 12)] * 256
FOG_ALPHAS = bytes(round(255 * FOG_ALPHA * (1 - min(v, FOG_CLEAR) / FOG_CLEAR)) for v in range(256))


def fog_png(result):
    """The save's own fog image (256 x 256, 64 m per pixel, top-left = world -8192, 8192) as PNG, or None."""
    block = result["tree"].get("MapReveal")
    if not block:
        return None
    try:
        reveal, _ = decoder.map_reveal(result["save"], block["_at"], decompress=True)
    except (ValueError, IndexError, struct.error):
        return None
    for _, slot, side, pixels in reveal["Tiles"]:
        if slot == FOG_SLOT and side == FOG_SIDE:
            return png_indexed(side, side, pixels, FOG_PALETTE, FOG_ALPHAS)
    return None


def read_save(path):
    """Decode one save. The file is only opened for reading. -> (info, ticks(), fog png or None)"""
    header, body = ggds.read_body(path)
    if len(body) != header["body_size"]:
        raise ValueError("file is incomplete")
    result = hfwsave.decode(path)
    problems = {}
    done = ticks(result["tree"], problems)
    if all(block is None for block in done.values()):
        raise ValueError("neither facts nor quests nor loot containers could be read") from problems.get("fact")
    info = {k: header.get(k) for k in ("file", "title", "kind", "quest", "level", "playtime_s", "mtime", "note")}
    info["position"] = hfwsave.player_position(body)[:2]
    # for the log: nothing about the contents
    meta = {"build": header.get("build"), "format": header.get("version"), "bytes": os.path.getsize(path),
            "problems": problems, "gaps": [reason for _, _, reason in result.get("gaps", [])]}
    return info, done, fog_png(result), meta


def load_settings(path):
    """The settings file, or {} for none or a broken one. Only the two known keys, as text. A byte order mark, as
    Notepad may write it, is fine."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        log.warning("settings ignored: %s: %s", type(e).__name__, e)
        return {}
    if not isinstance(data, dict):
        log.warning("settings ignored: the file does not hold an object")
        return {}
    return {k: v for k, v in data.items() if k in ("source", "pack_source") and isinstance(v, str)}


# ---------------------------------------------------------------- state + watcher
class App:
    def __init__(self, settings_file, pack_source=None):
        self.settings_file = Path(settings_file)
        self.settings = load_settings(self.settings_file)
        self.unsaved = False  # the settings could not be written
        self.boot = format(time.time_ns(), "x")
        self.n = 0
        self.changed = threading.Condition()
        self.work = threading.Lock()  # one refresh at a time
        self.dialog = threading.Lock()
        self.stopping = threading.Event()
        self.restart = False
        self.logged = {}  # the last message per kind of repeating failure
        self.data, self.data_mtime = None, None
        self.places = load_places()
        self.packs = mappacks.Packs(MAP_DIR, pack_source or self.settings.get("pack_source"), self.bump)
        self.reset()

    def reset(self):
        self.save, self.done, self.fog, self.error = None, NOTHING_DONE, None, None
        self.seen = None  # (source, signature) of the last successful read
        self.failed = {}

    @property
    def version(self):
        return f"{self.boot}-{self.n}"

    def bump(self):
        with self.changed:
            self.n += 1
            self.changed.notify_all()

    def store(self, key, value):
        if value:
            self.settings[key] = value
        else:
            self.settings.pop(key, None)
        try:
            tmp = self.settings_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.settings, indent=1), encoding="utf-8")
            os.replace(tmp, self.settings_file)
            self.unsaved = False
        except OSError as e:  # the choice still counts until the server stops
            self.unsaved = True
            log.error("settings could not be saved: %s: %s", type(e).__name__, e, exc_info=e)

    def set_source(self, path, typed=False):
        """typed: entered by hand, so %NAME% may stand for a folder; a picked path is taken as it is."""
        if typed and not os.path.exists(path):
            path = os.path.expandvars(path)
        path = str(Path(path).expanduser())
        if not os.path.isabs(path):  # the page shows paths relative to the user profile
            path = str(Path.home() / path)
        if not os.path.exists(path):
            raise ValueError("That path does not exist.")
        if os.path.isfile(path) and not path.lower().endswith(".dat"):
            raise ValueError("That is not a .dat save file.")
        if not scan(path):
            raise ValueError("No Horizon Forbidden West saves found there.")
        with self.work:
            self.store("source", path)
            self.reset()
        log.info("save source chosen: %s (%s)", path, "single file" if os.path.isfile(path) else "folder")
        self.refresh()
        self.bump()

    def refresh(self):
        """Reload the collectables list and the newest save if either changed."""
        with self.work:
            dirty = self._refresh_data()
            dirty = self._refresh_save() or dirty
        if dirty:
            self.bump()

    def _refresh_data(self):
        try:
            mtime = DATA_FILE.stat().st_mtime_ns
            if mtime == self.data_mtime:
                return False
            self.data, self.data_mtime = load_collectables(), mtime
            self.logged.pop("data", None)
            log.info("collectables list loaded: format %s, game %s, %d items", self.data.get("format"),
                     self.data.get("game_version"), len(self.data["items"]))
            return True
        except (OSError, ValueError, KeyError) as e:
            self._log_once("data", "collectables list not loaded", e)
            return False

    def _log_once(self, kind, what, e):
        """A failure that comes back every few seconds is logged when it changes."""
        message = f"{type(e).__name__}: {e}"
        if self.logged.get(kind) != message:
            self.logged[kind] = message
            log.error("%s: %s", what, message, exc_info=e)

    def _refresh_save(self):
        source = self.settings.get("source")
        if not source:
            return False
        try:
            files = scan(source)
            self.logged.pop("scan", None)
        except OSError as e:
            self._log_once("scan", f"cannot scan {source}", e)
            files = []
        if not files:
            return self._fail("The save folder cannot be read or holds no saves.")
        signature = (source, tuple(files))
        if signature == self.seen:
            return False
        if signature != self.logged.get("signature"):
            self.logged["signature"] = signature
            log.info("scan: %d save file(s) in %s, newest %s", len(files), source, os.path.basename(files[0][2]))
        # newest first; walk past what cannot be read (the game may still be writing it: tried again next round)
        newer = []  # keys of newer files that could not be read
        for mtime_ns, size, path in files[:SEARCH]:
            key = (path, mtime_ns, size)
            young = 0 <= time.time() - mtime_ns / 1e9 < SETTLE_S
            if young:
                if self.save:
                    return False
                continue
            if self.failed.get(key, 0) >= TRIES:
                newer.append(key)
                continue
            started = time.perf_counter()
            try:
                info, done, fog, meta = read_save(path)
            except Exception as e:  # a half written or unknown file must not stop the watcher
                self.failed[key] = self.failed.get(key, 0) + 1
                newer.append(key)
                log.exception("could not read save %s (%d bytes, attempt %d of %d): %s: %s", Path(path).name, size,
                              self.failed[key], TRIES, type(e).__name__, e)
                continue
            if self.logged.get("read") != key:  # not again while a newer save is being retried
                self.logged["read"] = key
                self._log_read(Path(path).name, meta, done, fog, time.perf_counter() - started)
            error = None
            if newer:
                error = (f"{len(newer)} newer save{'s' if len(newer) > 1 else ''} could not be read; "
                         "showing an older one.")
            same = self.save == info and self.error == error and self.done == done
            self.save, self.done, self.fog, self.error = info, done, fog, error
            if all(self.failed.get(k, 0) >= TRIES for k in newer):
                self.seen = signature
            return not same
        given_up = len(newer) == len(files[:SEARCH]) and all(self.failed.get(k, 0) >= TRIES for k in newer)
        changed = self._fail("The newer saves could not be read; showing the last one that could." if self.save
                             else "No save could be read.")
        if given_up and self.save:
            self.seen = signature
        return changed

    def _log_read(self, name, meta, done, fog, seconds):
        """Name, size, versions, time and counts only."""
        total = view(self.data, done)["counts"]["all"] if self.data else [0, 0]
        for kind, e in meta.get("problems", {}).items():
            log.error("save %s: the %s could not be read: %s: %s", name, BLOCKS[kind][0], type(e).__name__, e,
                      exc_info=e)
        if meta.get("problems") and meta.get("gaps"):
            log.error("save %s: the decoder skipped: %s", name, "; ".join(meta["gaps"][:6]))
        log.info("save read: %s, %d bytes, game build %s, save format %s, decoded in %.2f s; ticks: %s facts, "
                 "%s quests, %s containers; collectibles %d of %d; fog image %s", name, meta["bytes"], meta["build"],
                 meta["format"], seconds,
                 *("unreadable" if done[k] is None else len(done[k]) for k in BLOCKS), *total,
                 "yes" if fog else "no")

    def _fail(self, message):
        self.seen = None  # so that the same files are read again once the folder is back
        if self.error == message:
            return False
        self.error = message
        log.error(message)
        return True

    def watch(self):
        while not self.stopping.wait(POLL_S):
            try:
                self.refresh()
            except Exception as e:
                self._log_once("watcher", "watcher", e)

    def map_status(self):
        status = self.packs.status()
        for row in status["rows"]:
            if row.get("error"):
                row["error"] = pretty(row["error"])
        return status

    def shut_down(self, httpd, restart):
        """End the server, from a request: stop the watcher and a running download, answer waiting pages."""
        log.info("%s requested from the page", "restart" if restart else "stop")
        self.restart = restart
        self.stopping.set()
        self.packs.cancel()
        if self.packs.thread:
            self.packs.thread.join(35)
        self.bump()
        httpd.shutdown()

    def notice(self):
        """What the page should say above the map: a read problem and parts missing from the shown save."""
        parts = [self.error] if self.error else []
        if self.unsaved:
            parts.append("The settings could not be saved: your choice lasts until the server stops.")
        lost = [BLOCKS[k][0] for k in BLOCKS if self.save and self.done[k] is None]
        if lost:
            parts.append(f"Parts of this save could not be read ({', '.join(lost)}); what depends on them is "
                         "marked, not shown as missing.")
        return " ".join(parts) or None

    def state(self):
        with self.work:
            shown = view(self.data or {"types": [], "items": []}, self.done)
            source = self.settings.get("source")
            default = default_save_dir()
            return shown | {
                "version": self.version, "source": pretty(source),
                "source_is_file": bool(source) and os.path.isfile(source),
                "default_dir": pretty(str(default)), "default_exists": default.is_dir(),
                "map": self.map_status(), "places": self.places, "edge": EDGE_FILE.is_file(),
                "icons": sorted(p.stem for p in ICON_DIR.glob("*.png")),
                "save": self.save, "fog": self.fog is not None, "error": pretty(self.notice()),
                "game_version": self.data and self.data.get("game_version"),
            }


# ---------------------------------------------------------------- native "choose" dialog
DIALOG = """
import sys, tkinter
from tkinter import filedialog
root = tkinter.Tk()
root.withdraw()
root.attributes("-topmost", True)
what, start = sys.argv[1], sys.argv[2] or None
if what == "file":
    out = filedialog.askopenfilename(parent=root, initialdir=start, title="Choose a save file",
                                     filetypes=[("Horizon save", "*.dat"), ("All files", "*.*")])
else:
    out = filedialog.askdirectory(parent=root, initialdir=start, title="Choose the save folder", mustexist=True)
sys.stdout.buffer.write((out or "").encode("utf-8"))
"""


def ask_path(what, start):
    """Opens the system's file dialog on this PC. -> path, or "" if cancelled."""
    run = subprocess.run([sys.executable, "-c", DIALOG, what, start or ""], capture_output=True, timeout=600)
    if run.returncode:
        raise ValueError("No file dialog available (Python without tkinter?). Type the path instead.")
    return run.stdout.decode("utf-8").strip()


# ---------------------------------------------------------------- HTTP
def friendly(e):
    """What the page says about a failed request. Details are in the log."""
    if isinstance(e, subprocess.TimeoutExpired):
        return "The file dialog was open for too long."
    if isinstance(e, OSError):
        return "The file or folder could not be accessed" + (f" ({e.strerror})." if e.strerror else ".")
    if isinstance(e, (json.JSONDecodeError, UnicodeError, TypeError, RecursionError)):
        return "The request was not understood."
    return str(e)  # our own messages


class Handler(BaseHTTPRequestHandler):
    app = None
    server_version = NAME
    sys_version = ""

    def log_message(self, *args):
        pass

    def local_request(self):
        """Refuse requests that did not come from this page: protects against DNS rebinding and other web sites."""
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return (self.headers.get("Host") in hosts
                and (origin is None or origin in {f"http://{h}" for h in hosts})
                and self.headers.get("Sec-Fetch-Site") != "cross-site")

    def send(self, body, kind="application/json", status=200, cache="no-store"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        if kind.startswith("text/") or kind == "application/json":
            kind += "; charset=utf-8"
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def refuse(self, status, message=""):
        self.send({"error": pretty(message) or HTTPStatus(status).phrase}, status=status)

    def do_GET(self):
        self.guarded(self.get)

    def guarded(self, handle):
        try:
            handle()
        except (BrokenPipeError, ConnectionError):
            pass
        except Exception as e:
            log.exception("request %s failed: %s: %s", urlsplit(self.path).path, type(e).__name__, e)
            self.refuse(500, "Something went wrong in the local server.")

    def get(self):
        if not self.local_request():
            return self.refuse(403)
        url = urlsplit(self.path)
        app = self.app
        if url.path in STATIC:
            name, kind = STATIC[url.path]
            return self.send((WEB / name).read_bytes(), kind)
        m = re.fullmatch(r"/icons/([a-z_]+)\.png", url.path)
        if m:
            try:
                return self.send((ICON_DIR / f"{m[1]}.png").read_bytes(), "image/png", cache="max-age=3600")
            except OSError:
                return self.refuse(404)
        if url.path == "/api/state":
            since = parse_qs(url.query).get("since", [""])[0]
            if since:  # long poll: answer when something changed
                with app.changed:
                    app.changed.wait_for(lambda: app.version != since or app.stopping.is_set(), LONG_POLL_S)
                if app.version == since:
                    return self.send({"version": since, "unchanged": True})
            return self.send(app.state())
        if url.path == "/api/fog.png":
            fog = app.fog
            return self.send(fog, "image/png") if fog else self.refuse(404)
        if url.path == "/api/ping":
            return self.send({"app": NAME})
        if url.path == "/api/log":
            return self.send({"header": report_header(app), "text": tracklog.text()})
        if url.path == "/api/packs":
            return self.send(app.map_status())
        if url.path == "/edge.png":
            try:
                return self.send(EDGE_FILE.read_bytes(), "image/png", cache="max-age=3600")
            except OSError:
                return self.refuse(404)
        m = re.fullmatch(r"/tiles/(\d{1,2})/(\d{1,6})/(\d{1,6})\.png", url.path)
        if m:
            try:  # only numbers reach the path, so it stays inside the map folder
                data = app.packs.tile_path(*map(int, m.groups())).read_bytes()
            except OSError:
                return self.refuse(404)
            return self.send(data, "image/png", cache="max-age=3600")
        self.refuse(404)

    def do_POST(self):
        self.guarded(self.post)

    def post(self):
        if not self.local_request() or self.headers.get_content_type() != "application/json":
            return self.refuse(403)
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 <= size <= 10_000:
                return self.refuse(413)
            body = json.loads(self.rfile.read(size) or b"{}")
            if not isinstance(body, dict):
                raise TypeError("the request body is not an object")
            path = body.get("path", "")
            if not isinstance(path, str):
                raise ValueError("path must be text")
            app = self.app
            if self.path == "/api/source":
                app.set_source(path or str(default_save_dir()), typed=bool(path))
            elif self.path in ("/api/packs/download", "/api/packs/remove"):
                level = body.get("level")
                if not isinstance(level, int):
                    raise ValueError("level must be a number")
                (app.packs.download if self.path.endswith("download") else app.packs.remove)(level)
            elif self.path in ("/api/restart", "/api/stop"):
                self.send({"ok": True})
                threading.Thread(target=app.shut_down, args=(self.server, self.path == "/api/restart")).start()
                return
            elif self.path == "/api/packs/cancel":
                app.packs.cancel()
            elif self.path == "/api/pick":
                what = body.get("what")
                if what not in ("folder", "file"):
                    return self.refuse(400)
                if not app.dialog.acquire(blocking=False):
                    raise ValueError("A file dialog is already open.")
                try:
                    start = app.settings.get("source")
                    if start and os.path.isfile(start):
                        start = os.path.dirname(start)
                    if not start and default_save_dir().is_dir():
                        start = str(default_save_dir())
                    chosen = ask_path(what, start)
                finally:
                    app.dialog.release()
                if chosen:
                    app.set_source(chosen)
            else:
                return self.refuse(404)
            self.send({"ok": True})
        except (ValueError, TypeError, RecursionError, OSError, subprocess.TimeoutExpired) as e:
            log.warning("request %s refused: %s: %s", urlsplit(self.path).path, type(e).__name__, e, exc_info=e)
            self.refuse(400, friendly(e))


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # on Windows reuse would let two servers share one port

    def handle_error(self, request, client_address):
        error = sys.exc_info()[1]
        if not isinstance(error, ConnectionError):
            log.error("server error: %s: %s", type(error).__name__, error, exc_info=error)


def report_header(app):
    """What a bug report needs to know about this installation."""
    data = app.data or {}
    return "\n".join([f"{NAME} {VERSION}",
                      f"Python {platform.python_version()} on {platform.system()} {platform.release()} "
                      f"({platform.version()}), hfwsave {hfwsave.__version__}",
                      f"collectables list: format {data.get('format')}, game {data.get('game_version')}; "
                      f"map zoom up to {app.packs.native_max()}"])


def serve(app, port, patience=0):
    handler = type("BoundHandler", (Handler,), {"app": app})
    deadline = time.time() + patience  # after a restart the page waits on the same port
    while True:
        try:
            return Server(("127.0.0.1", port), handler)
        except OSError:
            if time.time() >= deadline:
                return Server(("127.0.0.1", 0), handler)  # port taken: any free one
            time.sleep(0.3)


def already_running(port):
    """Whether this app already answers on the port."""
    if not port:
        return False
    try:  # no proxy: this must stay on this PC
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{port}/api/ping", timeout=1.5) as r:
            return json.loads(r.read(200)).get("app") == NAME
    except (OSError, ValueError, AttributeError):
        return False


def port_number(text):
    if not text.isdigit() or int(text) > 65535:
        raise argparse.ArgumentTypeError("a port is a number from 0 to 65535")
    return int(text)


def restart_command(argv, port):
    """The same arguments again, on the same port and without opening another browser tab. Not --folder: it is saved
    already, and the page may have chosen another one since."""
    kept, skip = [], False
    for arg in argv:
        if skip:
            skip = False
        elif arg in ("--port", "--folder"):
            skip = True
        elif not arg.startswith(("--port=", "--folder=")) and arg != "--no-browser":
            kept.append(arg)
    return [sys.executable, str(ROOT / "server.py"), *kept, "--port", str(port), "--no-browser"]


def run_again(command):
    """Run server.py anew. A restarted server only reports back with RESTART, so restarts never pile up."""
    if os.environ.get(CHILD_ENV):
        return RESTART
    code = RESTART
    while code == RESTART:
        try:
            code = subprocess.call(command, env=os.environ | {CHILD_ENV: "1"})
        except KeyboardInterrupt:
            return 0
    return code


def main():
    ap = argparse.ArgumentParser(description=f"{NAME} (local, saves are only read)", allow_abbrev=False)
    ap.add_argument("--port", type=port_number, default=DEFAULT_PORT, help=f"default {DEFAULT_PORT}; 0 = any free port")
    ap.add_argument("--no-browser", action="store_true", help="do not open the browser")
    ap.add_argument("--folder", help="save folder or save file (remembered)")
    ap.add_argument("--settings", default=str(ROOT / "settings.json"), help="settings file")
    ap.add_argument("--log-dir", default=str(ROOT / "logs"), help="folder for the log file")
    ap.add_argument("--pack-source", help="where map packs come from: https, file or a server on this PC "
                    "(default: this project's GitHub release)")
    args = ap.parse_args()
    if not os.environ.get(CHILD_ENV) and already_running(args.port):
        url = f"http://127.0.0.1:{args.port}/"
        print(f"{NAME} is already running: {url}")
        if args.folder:
            print("--folder was not applied; choose the folder in the page (menu > Save).")
        if not args.no_browser:
            webbrowser.open(url)
        return
    tracklog.setup(args.log_dir)
    log.info("start%s", " after a restart" if os.environ.get(CHILD_ENV) else "")
    app = App(args.settings, args.pack_source)
    try:
        if args.folder:
            app.set_source(args.folder)
    except (ValueError, OSError) as e:  # start anyway: the page can choose another folder
        log.warning("--folder was not applied: %s: %s", type(e).__name__, e)
    app.refresh()
    log.info("%s", report_header(app).replace("\n", "; "))
    httpd = serve(app, args.port, 8 if os.environ.get(CHILD_ENV) else 0)
    log.info("listening on 127.0.0.1:%d", httpd.server_address[1])
    threading.Thread(target=app.watch, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    print(f"{NAME}: {url}\nClose this window or press Ctrl+C to stop.", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    port = httpd.server_address[1]
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log.info("stopped with Ctrl+C")
        return
    httpd.server_close()
    if app.restart:
        print("Restarting ...", flush=True)
        log.info("restarting")
        tracklog.close_file()
        sys.exit(run_again(restart_command(sys.argv[1:], port)))
    log.info("stopped from the page")
    print("Stopped from the page.")


if __name__ == "__main__":
    main()
