# hfw-collectibles-tracker

Track your Horizon Forbidden West (PC) collectibles from your own save files: datapoints, black boxes, vista points,
survey drones, Greenshine and more. Runs locally and offline, reads saves without ever changing them, and updates
live when the game saves.

Prototype. The only thing you give it is a save file or your save folder.

## What it does

- You choose a save file or the save folder. With a folder, the page updates by itself when the game writes a new save.
- **Map spots:** collected and missing collectibles, plus a dot for your position at save time (autosaves may keep
  the position of the last save point).
- **From quests:** things that arrive with a quest are listed with that quest (and section, if known) instead of
  being put on the map. If the source quest is not known, the list says so.
- **Unclear:** things whose place is not confirmed have their own list. You can show such a spot on demand; it is
  drawn differently and marked as unconfirmed.
- Only things with a confirmed place become map spots. The server enforces this: it never sends a position for a
  quest item.
- One row per type, each click shows or hides it: **Datapoints** (the row switches all of them, the arrow opens the
  base game and Burning Shores categories), black boxes, vista points, survey drones, signal lenses, ornaments, war totems, aerial captures,
  Pangea figurines, Delvers' trinkets, sunken barriers, metal flowers, firegleam, Greenshine and Brimshine.
  Greenshine and Brimshine start switched off.
- Counters "done / total" for map spots, quests, each type, and in the top bar everything together.
- A quest card shows the name and the quest; click it for the hint, the quest section and the category.

### What the save can and cannot tell

An item is ticked by a fact in the save, by a finished quest, or by an emptied loot container.

- **Not tracked:** where no map spot of a type can ever be ticked (sunken barriers, metal flowers, firegleam,
  Pangea figurines), its row shows only how many there are, with a "not tracked" mark. Barriers, flowers and
  firegleam are left out of the counters. The save does count the 5 Pangea figurines, so they are part of the total
  in the top bar, but it does not tell which spot is which.
- **Aerial captures** are partly tracked: the row counts the 6 the save can tell about; 8 of the 12 map spots
  cannot be ticked.
- Spots that cannot be ticked have a plain marker (no glow, no check mark), and their popup says so.

- Campfires and settlements for orientation, and an optional "where you have been" layer made from your save's
  fog of war. All three can be switched off.

## Start

Needs Python 3 with tkinter (included in the python.org installer for Windows; only used for the "choose folder"
dialog). Developed and tried with Python 3.13 on Windows 11; other versions are untested. No packages to install.

```
python server.py
```

or double-click `start.bat`. The page opens in your browser (`http://127.0.0.1:4790/`, or another free port if that
one is taken). Close the console window to stop.

| Option | Meaning |
|---|---|
| `--port N` | port to use (`0` = any free port) |
| `--no-browser` | do not open the browser |
| `--folder PATH` | save folder or save file (remembered) |
| `--settings FILE` | settings file (default `settings.json` next to `server.py`) |
| `--pack-source URL` | where map packs come from (see below) |

The default save folder is `Documents\Horizon Forbidden West Complete Edition` (override with the environment
variable `HFWSAVE_SAVE_DIR`). The newest save in the folder and its direct sub-folders counts. Use it with one
playthrough: if the folder holds several, the most recently written save wins.

## Map and map quality

The map images **come from the game** (its in-game world map) and are included for convenience. Rights to them
belong to the game's owners; the GPL-3.0 license of this project covers its code, not these images.

The **symbols** for the collectible types, campfires and settlements in `web/icons/` also come from the game and are
included for the same reason, under the same note. Like the game, they use one data symbol for text, glyph, RCC and
relic data. `tools/copy_icons.py` copies them from a local export; without them the page uses its own line icons.

A soft black border (`map/edge.png`, a mask made from the game's map data, see `tools/copy_edge.py`) hides the
ragged square outline of the tiles and untextured filler squares.

Zoom levels 0-6 ship with the repository. Above the highest level you have, the map is scaled up. Under
**menu > Settings** you can download sharper levels:

| Level | Zoom | Download | On disk |
|---|---|---|---|
| Standard | 0-6 | included | about 84 MB |
| High | + 7 | about 241 MB | about 240 MB |
| Very high | + 8 (includes High) | about 968 MB more | about 970 MB more |

A pack is downloaded only when you click **Download**, accepted only if its size, SHA-256 and file list match
`map/packs.json`, and unpacked into `map/extra/` (ignored by git). While it installs it needs about twice its size
in free space. **Remove** deletes it again.

Packs are meant to be attached to this project's GitHub releases
(`https://github.com/ZwillingTsuin/hfw-collectibles-tracker/releases/download/maps-v1/<file>`). **No release exists
yet**, so downloading fails until one does. Another source can be set with `--pack-source` or `"pack_source"` in the
settings file: an `https://` or `file://` address of a folder, or a server on this PC. The page cannot change it.

To build the archives from a tile folder: `python tools/make_packs.py <tile folder>` (writes to `dist/packs/` and
updates `map/packs.json`). Tile layout: `{z}/{x}/{y}.png`, 256 px, Leaflet `CRS.Simple`; at zoom 9, pixel
`x = (worldX + 5632) * 8`, `y = (9216 - worldY) * 8` (metres, world y points north). All-black tiles are left out.

## Restart and stop

The menu button at the top right holds **Save** (choose the save folder or file), **Settings** (map quality),
**About**, and **Restart server** / **Stop server** (stopping asks once more). After a restart the page
reconnects by itself, on the same port. After a stop, start it again with `start.bat` or `python server.py`.

## Something does not work?

Open the menu > **Report a problem** (or **Show details** next to an error message). It shows the recent log, with a
**Copy** button and a link that opens a new issue on GitHub. Paste the log there and say what you did and what you
expected. **Nothing is sent automatically.**

The log is also in `logs/tracker.log` in the app folder (at most three files of 512 KB; ignored by git). It records
versions, file and folder names, save file sizes and build, decode times, counts, map pack downloads, restarts and
errors with their tracebacks. Your user profile folder, your user name and the account number in the save folder
are replaced before anything is written. It never holds save contents, your position or the list of what you have
collected. Error texts come from Python and from the save decoder, so read the log before you post it. If the page
does not open at all, the console window shows what went wrong.

## Privacy and safety

- **Read-only.** Save files are only opened for reading. Nothing is written to the save folder. The only file the
  app writes are its own settings file (the chosen save path), its log (`logs/`) and, if you download a map pack,
  `map/extra/`. The
  browser stores view preferences in `localStorage`.
- **No user name on screen.** Paths are shown without your user profile folder (for example
  `Documents\Horizon Forbidden West Complete Edition`), so a screenshot does not carry your account name.
- **Local.** The server binds `127.0.0.1` only, so other devices cannot reach it. It rejects requests with a
  foreign `Host` or `Origin` header, so other web sites cannot use it through your browser. It has no accounts and
  no authentication: other programs on the same PC can talk to it.
- **Offline.** Everything the page needs ships with the app, including the map library
  [Leaflet](https://leafletjs.com/) 1.9.4 (BSD-2-Clause, `web/vendor/leaflet/`, byte-identical to the cdnjs release:
  sha256 `20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=` for leaflet.js, `p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=`
  for leaflet.css). A Content-Security-Policy lets the page load and contact nothing but the local server.
- **When it goes online:** only when you click **Download** on a higher map quality. Then the server fetches that
  pack (by default from this project's GitHub releases) and checks its SHA-256 before using it. Nothing from your
  save is sent. The link to a new GitHub issue under "Report a problem" opens in your browser only when you click it;
  it carries a title only, nothing from the log.
- It is short: `server.py`, `mappacks.py`, `tracklog.py`, `web/`, and the decoder in `vendor/hfwsave/`. Read it before you run it if you like.

## Where the data comes from

`data/collectables.json` is an extract from the game's data: for each item its type, name, world position or source
quest, the rule that ticks it, and notes on why it was sorted into its group. Some quest hints were also checked
against community wiki pages. The list may contain mistakes; "Unclear" means that its place is not confirmed. Some
positions are the game's own map markers rather than the exact pickup spot. It was made for game version 1.5.80.0.

`data/places.json` holds the positions of campfires and settlements (with settlement names), for orientation. It
was extracted from the game's data with the author's own map tooling and reduced by `tools/extract_places.py`.

The map tiles in `map/tiles/` and the symbols in `web/icons/` come from the game (see above). The other icons of
the page are drawn for this tool. The repository contains **no save files**.

Saves are read with [hfwsave](vendor/hfwsave) v0.3.0 (a copy of the author's save decoder, GPL-3.0, including a
type description from [odradek](https://github.com/ShadelessFox/odradek) by ShadelessFox, GPL-3.0). It was tested on
PC saves of game version 1.5.80.0; saves from old game versions without an embedded schema are not supported.

## Layout

```
server.py             local server: reads saves, serves the page, the fog layer and the map tiles
mappacks.py           optional map packs: download, check, unpack, remove
tracklog.py           the log, with the user folder and name removed
web/                  the page (plain HTML, CSS, JavaScript; no build step)
data/                 collectibles list and places
map/                  tiles (zoom 0-6) and packs.json
tools/                build data/places.json, the map packs and web/icons/
vendor/hfwsave/       save decoder (unchanged copy of v0.3.0)
tests/                python -m unittest
```

Built with AI assistance (Claude, through Claude Code).

## License

[GPL-3.0](LICENSE).

An unofficial fan project, not affiliated with, endorsed by or connected to Guerrilla Games or Sony Interactive
Entertainment. Horizon Forbidden West is a trademark of its owners.
