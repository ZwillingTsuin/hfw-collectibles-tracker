"""
Optional map packs: more detailed zoom levels, downloaded only when the user asks for one.

Zoom 0-6 ship in map/tiles. A pack adds one level in map/extra/<zoom>/ (git-ignored). map/packs.json lists the
archives with size, file count and SHA-256; nothing is unpacked unless the download matches all of them.
Standard library only. GPL-3.0, see LICENSE.
"""
import hashlib
import json
import logging
import os
import re
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

log = logging.getLogger("tracker")

DEFAULT_SOURCE = "https://github.com/ZwillingTsuin/hfw-collectibles-tracker/releases/download/{tag}/"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
SPARE = 100 * 1024 ** 2  # disk space to keep free beyond what a pack needs
CHUNK = 1 << 20


class Cancelled(Exception):
    pass


def allowed_url(url):
    """https anywhere; a local file or a server on this PC for testing. Nothing else."""
    p = urllib.parse.urlsplit(url)
    return (p.scheme == "https"  # file: only on this PC, not a share (file:////server/share)
            or (p.scheme == "file" and p.netloc in ("", "localhost") and not p.path.startswith("//"))
            or (p.scheme == "http" and p.hostname in LOCAL_HOSTS))


def message(e):
    """What the page says about a failed download. Details are in the log."""
    if isinstance(e, urllib.error.HTTPError):
        return f"The download failed: the server answered {e.code}" + (
            " (is there a release yet?)." if e.code == 404 else ".")
    if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return "The download failed: the server could not be reached."
    if isinstance(e, OSError):
        return "The download failed: a file could not be written" + (f" ({e.strerror})." if e.strerror else ".")
    if isinstance(e, zipfile.BadZipFile):
        return "The downloaded archive is damaged; rejected."
    return str(e) if isinstance(e, ValueError) else "The download failed."


class Packs:
    def __init__(self, map_dir, source=None, on_change=lambda: None):
        self.dir = Path(map_dir)
        self.extra = self.dir / "extra"
        self.part = self.extra / f".part-{os.getpid()}"  # its own per process
        try:
            self.manifest = json.loads((self.dir / "packs.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.manifest = {"tag": "", "standard": {"levels": [0, 6], "unpacked": 0}, "packs": []}
        self.source = (source or DEFAULT_SOURCE).replace("{tag}", self.manifest["tag"]).rstrip("/") + "/"
        self.packs = sorted(self.manifest["packs"], key=lambda p: p["level"])
        self.on_change = on_change
        self.lock = threading.Lock()
        self.job = None  # {"level", "step", "done", "total"} while one runs
        self.queue = []
        self.errors = {}
        self.stop = threading.Event()
        self.thread = None

    # ------------------------------------------------------------ what is there
    def installed(self, level):
        # a level folder appears in one rename after it was checked, so if it exists it is complete
        return (self.extra / str(level)).is_dir()

    def native_max(self):
        """Highest zoom level with every level below it present."""
        level = self.manifest["standard"]["levels"][1]
        while self.installed(level + 1):
            level += 1
        return level

    def tile_path(self, z, x, y):
        base = self.dir / "tiles" if z <= self.manifest["standard"]["levels"][1] else self.extra
        return base / str(z) / str(x) / f"{y}.png"

    def status(self):
        with self.lock:
            job = dict(self.job) if self.job else None
            queue, errors = list(self.queue), dict(self.errors)
        rows = [{"level": self.manifest["standard"]["levels"][1], "name": "Standard",
                 "bytes": self.manifest["standard"]["unpacked"], "included": True, "installed": True}]
        for p in self.packs:
            rows.append({"level": p["level"], "name": p["name"], "bytes": p["bytes"], "disk": p["unpacked"],
                         "included": False, "installed": self.installed(p["level"]),
                         "queued": p["level"] in queue, "error": errors.get(p["level"]),
                         "job": job if job and job["level"] == p["level"] else None})
        return {"rows": rows, "busy": bool(job or queue), "max_native": self.native_max()}

    # ------------------------------------------------------------ actions
    def _pack(self, level):
        pack = next((p for p in self.packs if p["level"] == level), None)
        if not pack:
            raise ValueError("Unknown map level.")
        return pack

    def download(self, level):
        """Fetch this level and any missing level below it."""
        self._pack(level)
        with self.lock:
            if self.job or self.queue:
                raise ValueError("A download is already running.")
            wanted = [p for p in self.packs if p["level"] <= level and not self.installed(p["level"])]
            if not wanted:
                return
            need = sum(p["bytes"] + p["unpacked"] for p in wanted) + SPARE
            self.extra.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(self.extra).free < need:
                raise ValueError(f"Not enough free disk space (about {need / 1e9:.1f} GB needed).")
            self.errors.clear()
            self.stop.clear()
            self._clean_leftovers()
            self.queue = [p["level"] for p in wanted]
            log.info("map pack download asked for: zoom %s, from %s", self.queue,
                     self.source.split("?")[0])
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def cancel(self):
        self.stop.set()
        with self.lock:
            if self.job:
                self.job["step"] = "Cancelling"  # a stalled connection takes until its timeout

    def remove(self, level):
        """Delete this level and the ones above it, which need it."""
        self._pack(level)
        with self.lock:
            if self.job or self.queue:
                raise ValueError("Wait for the download to finish or cancel it.")
            try:
                for p in reversed(self.packs):
                    if p["level"] >= level and self.installed(p["level"]):
                        # rename first: that works for the whole level or not at all, so none is left half there
                        trash = self.extra / f".trash-{p['level']}-{time.time_ns()}"
                        os.replace(self.extra / str(p["level"]), trash)
                        shutil.rmtree(trash, ignore_errors=True)
                        log.info("map pack removed: zoom %d", p["level"])
            except OSError as e:
                log.warning("map pack not removed: %s: %s", type(e).__name__, e, exc_info=e)
                raise ValueError("The map level is in use by another program. Try again in a moment.") from e
            finally:
                self.on_change()

    def _clean_leftovers(self):
        """Delete what an earlier removal or a crashed download left behind."""
        for old in list(self.extra.glob(".trash-*")) + list(self.extra.glob(".part*")):
            try:
                if old.name.startswith(".trash") or time.time() - old.stat().st_mtime > 86400:
                    shutil.rmtree(old, ignore_errors=True)
            except OSError:
                pass

    # ------------------------------------------------------------ worker
    def _run(self):
        while True:
            with self.lock:
                if not self.queue:
                    self.job = None
                    break
                pack = self._pack(self.queue.pop(0))
                self.job = {"level": pack["level"], "step": "Downloading", "done": 0, "total": pack["bytes"]}
            try:
                self._install(pack)
                log.info("map pack installed: %s (%d bytes, checksum matched)", pack["file"], pack["bytes"])
            except Exception as e:  # whatever goes wrong: report it, leave nothing half installed
                cancelled = isinstance(e, Cancelled) or self.stop.is_set()  # also a timeout after "Cancel"
                if cancelled:
                    log.info("map pack download cancelled: %s", pack["file"])
                else:
                    log.exception("map pack %s failed: %s: %s", pack["file"], type(e).__name__, e)
                with self.lock:
                    if not cancelled:
                        self.errors[pack["level"]] = message(e)
                    self.queue.clear()
            finally:
                shutil.rmtree(self.part, ignore_errors=True)
            self.on_change()
        self.on_change()

    def _progress(self, step, done, total):
        if self.stop.is_set():
            raise Cancelled()
        with self.lock:
            self.job.update(step=step, done=done, total=total)

    def _install(self, pack):
        shutil.rmtree(self.part, ignore_errors=True)
        self.part.mkdir(parents=True)
        archive = self.part / "pack.zip"
        self._fetch(self.source + pack["file"], archive, pack)
        self._unpack(archive, pack)
        os.replace(self.part / str(pack["level"]), self.extra / str(pack["level"]))

    def _fetch(self, url, target, pack):
        if not allowed_url(url):
            raise ValueError("The pack source must be https (or a local file or server).")
        request = urllib.request.Request(url, headers={"User-Agent": "hfw-collectibles-tracker"})
        digest, done = hashlib.sha256(), 0
        with urllib.request.urlopen(request, timeout=30) as response, open(target, "wb") as out:
            final = response.geturl()
            remote = urllib.parse.urlsplit(url).scheme == "https"
            if not allowed_url(final) or (remote and not final.startswith("https:")):
                raise ValueError("The download was redirected to an unsafe address.")
            while block := response.read(CHUNK):
                done += len(block)
                if done > pack["bytes"]:
                    raise ValueError("The download is larger than expected; rejected.")
                digest.update(block)
                out.write(block)
                self._progress("Downloading", done, pack["bytes"])
        if done != pack["bytes"] or digest.hexdigest() != pack["sha256"]:
            raise ValueError("Checksum does not match; the download was rejected.")

    def _unpack(self, archive, pack):
        name = re.compile(rf"{pack['level']}/\d{{1,6}}/\d{{1,6}}\.png")
        with zipfile.ZipFile(archive) as z:
            entries = z.infolist()
            if (len(entries) != pack["files"] or sum(e.file_size for e in entries) != pack["unpacked"]
                    or not all(name.fullmatch(e.filename) for e in entries)):
                raise ValueError("The archive does not hold the expected tiles; rejected.")
            for i, e in enumerate(entries):
                if i % 100 == 0:
                    self._progress("Unpacking", i, len(entries))
                path = self.part / e.filename  # safe: the name matched digits only
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(z.read(e))
