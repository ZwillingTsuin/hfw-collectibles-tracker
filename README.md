# hfw-collectibles-tracker

Track your Horizon Forbidden West (PC) collectibles from your own save files: datapoints, black boxes, vista points,
survey drones, Greenshine and more. Runs locally and offline, reads saves without ever changing them, and updates
live when the game saves.

![The map with collected and missing collectibles, the type list on the left and the quest list on the right](docs/screenshots/map.png)

A small web page that runs on your own PC. The only thing you give it is a save file or your save folder. It is an
early version.

## What it does

- Shows on a map what you have **collected** and what is **missing**, and where you were when you saved (autosaves
  may keep the position of the last save point).
- With a save **folder** it follows the game: each new save updates the page by itself.
- Puts only things with a confirmed place on the map. Things that **come with a quest** are listed with that quest
  instead; things whose place is **unclear** have their own list, and you can show such a spot on demand.
- Counts "done / total" for map spots, quests, each type and everything together.
- Shows campfires and settlements for orientation, and can darken what your save has not uncovered yet.

| | Type | Entries | Ticked from your save by |
|---|---|---|---|
| ![](docs/screenshots/types/dp_text.png) | Datapoints (text, audio, holograms, glyphs, relic data, RCC) | 416 | a game fact |
| ![](docs/screenshots/types/black_box.png) | Black Boxes | 12 | a game fact |
| ![](docs/screenshots/types/vista.png) | Vista Points | 9 | the finished quest |
| ![](docs/screenshots/types/drone.png) | Survey Drones | 10 | the finished quest |
| ![](docs/screenshots/types/lens.png) | Signal Lenses | 6 | a game fact |
| ![](docs/screenshots/types/ornament.png) | Ornaments | 10 | a game fact |
| ![](docs/screenshots/types/totem.png) | War Totems | 3 | a game fact |
| ![](docs/screenshots/types/trinket.png) | Delvers' Trinkets | 7 | a game fact |
| ![](docs/screenshots/types/aerial.png) | Aerial Captures | 6 | facts and quests; 8 of 12 map spots cannot be ticked |
| ![](docs/screenshots/types/pangea.png) | Pangea Figurines | 5 | facts count them; **not tracked per map spot** |
| ![](docs/screenshots/types/loot_greenshine.png) | Greenshine | 272 | the emptied loot container |
| ![](docs/screenshots/types/loot_brimshine.png) | Brimshine | 98 | the emptied loot container |
| ![](docs/screenshots/types/barrier.png) | Sunken Barriers | 9 spots | **not tracked** |
| ![](docs/screenshots/types/metal_flower.png) | Metal Flowers | 42 spots | **not tracked** |
| ![](docs/screenshots/types/firegleam.png) | Firegleam | 42 spots | **not tracked** |

**Not tracked** means the save does not record it. Those spots are shown with a plain marker and can never turn
into "collected"; their rows in the list show a "not tracked" mark.

## What it touches

> 1. **Reads** your save files, opened for reading only. It writes nothing into the save folder.
> 2. **Writes** only inside its own folder: `settings.json`, `logs/` and, if you download a map pack, `map/extra/`
>    (Python itself may add `__pycache__` folders).
> 3. **Listens** on `127.0.0.1` only: other devices cannot reach it.
> 4. **Goes online** only when you click **Download** on a higher map quality. (The GitHub link under "Report a
>    problem" opens in your browser if you click it.)
> 5. **Sends nothing** by itself: no account, no statistics, no automatic reports.

## Install and start

You need **Windows** and **Python 3.9 or newer** (tested with 3.13 on Windows 11 only). There are no packages to
install and there is no installer. Download this repository (green **Code** button > **Download ZIP**) and unpack
it, or clone it.

If you do not have Python: get it from [python.org](https://www.python.org/downloads/) and keep the option
"tcl/tk" on (it is on by default; it is only used for the "choose folder" window).

### A) With Python, from a terminal

Open a terminal in the unpacked folder and run:

```
python server.py
```

Your browser opens the page (`http://127.0.0.1:4790/`, or another free port if that one is taken). To stop, press
Ctrl+C, close the terminal window or use **menu > Stop server**. If the app is already running, a second start just
opens it.

| Option | Meaning |
|---|---|
| `--port N` | port to use, 0 to 65535 (`0` = any free port) |
| `--no-browser` | do not open the browser |
| `--folder PATH` | save folder or save file (remembered) |
| `--settings FILE` | settings file (default `settings.json` in the app folder) |
| `--log-dir DIR` | folder for the log (default `logs/` in the app folder) |
| `--pack-source URL` | where map packs come from (see "Map quality") |

### B) With a double click on `start.bat`

`start.bat` is a few lines you can read: it looks for Python 3.9 or newer (the `py` launcher first, then `python`),
starts `server.py` with it and keeps the window open if something fails. It installs and downloads nothing. The
empty Microsoft Store placeholder for `python` is skipped; without a suitable Python you get a message that says so.

If the ZIP came from the internet, Windows may warn before running the file ("Windows protected your PC" or an
"Open File - Security Warning"), because it does not know it. Read `start.bat` first; then either choose
**More info > Run anyway**, or, before unpacking, right-click the ZIP > **Properties** > **Unblock**. If you would
rather not, use way A. (How the warning looks has not been tried on a second PC.)

## First steps

![The card shown on the first start](docs/screenshots/first-start.png)

1. **Pick your saves.** Choose **Default save folder**, or **Folder…** / **Single file…**, or paste a path. Later:
   **menu > Save**. The game keeps saves in `Documents\Horizon Forbidden West Complete Edition`; the app asks
   Windows where your Documents folder is, so it also looks there if you moved it to OneDrive or another drive. The
   environment variable `HFWSAVE_SAVE_DIR` overrides it. The newest save in the folder and its direct sub-folders
   counts, so use a folder with one playthrough.
2. **Use the list on the left.** A click shows or hides a type. **Datapoints** switches all datapoints; its arrow
   opens the categories. Greenshine and Brimshine start switched off. Paths on screen are shown without your user
   folder.
3. **Look right.** "From quests" lists what comes with which quest; click a card for the hint. "Unclear" lists
   what has no confirmed place.
4. **Map quality** (optional): **menu > Settings**.

![Datapoint categories on the left, an opened quest card on the right](docs/screenshots/datapoints-and-quests.png)

### Map quality

![The map quality settings](docs/screenshots/map-quality.png)

Zoom levels 0-6 ship with the app. Zoomed in further, the map is scaled up. Sharper levels are optional:

| Level | Zoom | Download | On disk |
|---|---|---|---|
| Standard | 0-6 | included | about 84 MB |
| High | + 7 | about 241 MB | about 240 MB |
| Very high | + 8 (includes High) | about 968 MB more | about 970 MB more |

A pack is downloaded only when you click **Download**, accepted only if its size, SHA-256 and file list match
`map/packs.json`, and unpacked into `map/extra/`. While it installs it needs about twice its size in free space.
**Remove** deletes it again.

Packs are meant to be attached to this project's GitHub releases
(`https://github.com/ZwillingTsuin/hfw-collectibles-tracker/releases/download/maps-v1/<file>`). **Until such a
release exists, Download fails with a message.** Another source can be set with `--pack-source` or `"pack_source"`
in the settings file: an `https://` address, a `file://` folder on this PC, or a server on this PC. The page cannot
change it.

## Something does not work?

Open the menu > **Report a problem** (or **Show details** next to an error message). It shows the recent log, with a
**Copy** button and a link that opens a new issue on GitHub. Paste the log there and say what you did and what you
expected. **Nothing is sent automatically.**

The log is also in `logs/tracker.log` (at most three files of 512 KB). It records versions, file and folder names,
save file sizes and game build, decode times, counts, map pack downloads, restarts and errors with their
tracebacks. Before anything is written, your user profile folder, other `Users\<name>` folders, your Windows user
name (if it has at least three characters) and the account number in the save folder's path are replaced. It does
not record save contents, your position or the list of what you have collected. The replacing is pattern matching,
and error texts come from Python and the save decoder, so **read the log before you post it**. Other folder names
stay as they are.

- **The page does not open:** the console window says why.
- **"... could not be read; showing an older one":** a newer save is damaged, still being written, or a kind the
  decoder cannot read. The details are in the log.
- **"Parts of this save could not be read":** some of it was readable. What was not is marked "not readable in this
  save" and is never shown as missing.
- **The default folder is not found:** use **Folder…** or paste the path.

## Privacy and safety

- **Read-only.** Save files are only opened for reading. Nothing is written into the save folder.
- **Local.** The server binds `127.0.0.1` only. It rejects requests with a foreign `Host` or `Origin` header, so
  other web sites cannot use it through your browser. It has no accounts and no password: **other programs on the
  same PC can talk to it**, for example to point it at another folder or stop it.
- **Offline.** Everything the page needs ships with the app, including the map library
  [Leaflet](https://leafletjs.com/) 1.9.4 (`web/vendor/leaflet/`, byte-identical to the cdnjs release: sha256
  `20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=` for leaflet.js, `p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=` for
  leaflet.css). A Content-Security-Policy lets the page load and contact nothing but the local server.
- **When it goes online:** the server only when you click **Download** on a map pack (by default from GitHub; like
  any download this shows GitHub your IP address). Nothing from your save goes with it. The link to a new GitHub
  issue opens in your browser only when you click it and carries a title only.
- **On screen** the app shows paths without your user profile folder. It cannot hide a name that is part of some
  other folder name.
- **Do not share your app folder as it is:** `settings.json` holds the full path of your save folder, which usually
  contains your user name.
- **No installer, plain source.** The app is `server.py`, `mappacks.py`, `tracklog.py`, `web/` and the decoder in
  `vendor/hfwsave/`. It starts further Python processes only for the "choose folder" window and for
  **Restart server**. Read it before you run it if you like.

## Where the data comes from

`data/collectables.json` lists for each item its type, name, world position or source quest and the rule that ticks
it. It was extracted from the game's data with the author's own tooling (not part of this repository). Some
information about when something can be picked up was checked against community wiki pages; the wording of the
hints is this project's own. `data/places.json` holds campfires and settlements. The lists can contain mistakes.
Some positions are the game's own map markers rather than the exact pickup spot.

**Game material in this repository:** the map tiles (`map/tiles/`), the map border mask (`map/edge.png`), the
symbols (`web/icons/`, and the small copies and screenshots under `docs/screenshots/`) come from the game, and the
names and positions in the lists are game data. They are included for convenience. Rights to them belong to the
game's owners; **this project's license does not and cannot cover them**, and no permission from the owners has
been obtained. A rights holder could ask for their removal, which could affect the whole repository.

The repository contains **no save files**.

## Limits

- Made for and tested with **game version 1.5.80.0** on PC, with one playthrough. PlayStation saves were never
  tried.
- Older saves may be read only in part: of 15 saves from 2024, two cannot be read completely. What cannot be read
  is marked. The lists were made for 1.5.80.0, so an item whose id differs in an old version would show as missing
  without any notice.
- The save decoder checks no checksum: a damaged file is usually rejected, but not always.
- **Survey Drones** are counted when their quest is finished. The game may already hold a drone's module while its
  quest is still open.
- Saves are only looked for under their game names (`autosave0.dat`, `manualsave3.dat`, …); renamed copies are
  ignored.
- Not tried: Python versions other than 3.13, another PC or Windows account, a real pack download from GitHub.

## For developers

```
server.py             local server: reads saves, serves the page, the fog layer and the map tiles
mappacks.py           optional map packs: download, check, unpack, remove
tracklog.py           the log, with the user folder and name removed
web/                  the page (plain HTML, CSS, JavaScript; no build step)
data/                 collectibles list and places
map/                  tiles (zoom 0-6), border mask, packs.json
tools/                prepare the data, the map packs and the symbols
vendor/hfwsave/       save decoder (unchanged copy of v0.3.0)
tests/                python -m unittest
```

`tools/clean_data.py` prepares a new export of the list for shipping. `tools/copy_icons.py`,
`tools/copy_edge.py`, `tools/extract_places.py` and `tools/make_packs.py` build the symbols, the border mask, the
places and the map packs from the author's local map data; others do not have that data. Map tile layout:
`{z}/{x}/{y}.png`, 256 px, Leaflet `CRS.Simple`; at zoom 9, pixel `x = (worldX + 5632) * 8`,
`y = (9216 - worldY) * 8` (metres, world y points north).

## License

The code of this project is licensed under the [GNU GPL version 3](LICENSE). This does not cover the game material
listed above.

- **hfwsave** v0.3.0, the save decoder in `vendor/hfwsave/` (by the author of this project): GPL-3.0, see
  `vendor/hfwsave/LICENSE`.
- **odradek** by ShadelessFox: `vendor/hfwsave/data/types.json` is its Horizon Forbidden West type description
  (`odradek-game-hfw/src/main/resources/types.json`), included unmodified under GPL-3.0.
  <https://github.com/ShadelessFox/odradek>
- **Leaflet** 1.9.4, © Volodymyr Agafonkin and CloudMade: BSD 2-Clause, see `web/vendor/leaflet/LICENSE`.

Built with AI assistance (Claude, through Claude Code).

An unofficial fan project, not affiliated with, endorsed by or connected to Guerrilla Games or Sony Interactive
Entertainment. Horizon Forbidden West is a trademark of its owners.
