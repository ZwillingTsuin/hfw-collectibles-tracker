"""
The log: a rotating file (logs/tracker.log) plus the recent entries in memory, for "Report a problem".

Every line, tracebacks included, passes redact() before it reaches the file, the memory or the console.
What gets logged is decided by the callers: versions, file names, sizes, timings, counts and errors. Never the
contents of a save, the player's position or what has been collected. Nothing is sent anywhere.
Standard library only. GPL-3.0, see LICENSE.
"""
import collections
import logging
import logging.handlers
import os
import re
import sys
import urllib.parse
from pathlib import Path

FILE_NAME = "tracker.log"
FILE_BYTES, OLD_FILES = 512 * 1024, 2  # three files of 512 KB at most
KEEP = 400                             # entries kept in memory
HIDDEN = "%USERPROFILE%"

log = logging.getLogger("tracker")
log.setLevel(logging.INFO)
log.propagate = False
log.addHandler(logging.NullHandler())


def _user_names(home):
    names = {os.environ.get("USERNAME"), os.environ.get("USER"), Path(home).name}
    # very short names would blank out parts of ordinary words
    return sorted((n for n in names if n and len(n) >= 3), key=len, reverse=True)


def redact(text, home=None, users=None):
    """Remove the user profile folder and the user name (they usually carry a real name)."""
    home = str(home or Path.home())
    users = _user_names(home) if users is None else users
    # the profile folder with any kind of slash, doubled (as in error messages) or percent-encoded
    parts = [p for p in re.split(r"[\\/]+", home) if p]
    if len(parts) > 1:
        pattern = r"(?:[\\/]+|%5C|%2F)".join(
            "(?:%s|%s)" % (re.escape(p), re.escape(urllib.parse.quote(p, safe=":"))) for p in parts)
        text = re.sub(pattern + r"(?![^\\/'\"\s:%)\],;])", HIDDEN, text, flags=re.I)
    # any other profile folder, also in its short form (C:\Users\NAME~1)
    text = re.sub(r"(?:[A-Za-z]:)?[\\/]+Users[\\/]+(?!Public\b)(?:[^\\/'\"<>|:*?\n]+(?=[\\/])|[^\\/'\"\s]+)",
                  HIDDEN, text, flags=re.I)
    for name in users:
        for form in {name, urllib.parse.quote(name)}:
            text = re.sub(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(form), HIDDEN, text, flags=re.I)
    # the game's folder per account is the account id; and no login data in addresses
    text = re.sub(r"(Complete(?: |%20)Edition(?:[\\/]+|%5C|%2F))\d{4,}", r"\1<id>", text, flags=re.I)
    return re.sub(r"(\w+://)[^/\s'\"@]+@", r"\1", text)


class Redacting(logging.Formatter):
    def __init__(self):
        super().__init__("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")

    def format(self, record):
        return redact(super().format(record))


class Recent(logging.Handler):
    def __init__(self):
        super().__init__()
        self.entries = collections.deque(maxlen=KEEP)

    def emit(self, record):
        self.entries.append(self.format(record))


recent = Recent()
_file = None


def setup(folder):
    """Log to <folder>/tracker.log, to memory and to the console. Without a writable folder: the other two."""
    global _file
    for handler in list(log.handlers):
        log.removeHandler(handler)
        handler.close()
    handlers = [recent]
    recent.entries.clear()
    path = Path(folder) / FILE_NAME
    problem = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # the end of the previous run, so that a report after a restart still shows what happened
        if path.is_file():
            with open(path, "rb") as f:
                f.seek(max(0, path.stat().st_size - 32 * 1024))
                tail = f.read().decode("utf-8", "replace").splitlines()[-150:]
            recent.entries.extend(redact(line) for line in tail)
        _file = logging.handlers.RotatingFileHandler(path, maxBytes=FILE_BYTES, backupCount=OLD_FILES,
                                                     encoding="utf-8", delay=True)
        handlers.append(_file)
    except OSError as e:
        problem = e
    if sys.stderr:  # there is none under pythonw
        console = logging.StreamHandler(sys.stderr)
        console.setLevel(logging.WARNING)
        handlers.append(console)
    for handler in handlers:
        handler.setFormatter(Redacting())
        log.addHandler(handler)
    if problem:
        log.warning("no log file: %s: %s", type(problem).__name__, problem)


def close_file():
    """Let go of the log file, so that a restarted server can rotate it (Windows locks open files)."""
    global _file
    if _file:
        log.removeHandler(_file)
        _file.close()
        _file = None


def text():
    return "\n".join(recent.entries)
