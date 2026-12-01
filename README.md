# HFW Data Point Map

A small local web page for **Horizon Forbidden West (PC)**: it reads your save and shows on a map which datapoints
you have collected and which are still missing. Prototype; the name may still change.

## What it does

- You choose a save file or the save folder. With a folder, the page updates by itself when the game writes a new save.
- **Map spots:** collected and missing datapoints, plus a dot for your position at save time (autosaves may keep the
  position of the last save point).
- **From quests:** datapoints that arrive with a quest are listed with that quest (and section, if known) instead of
  being put on the map. If the source quest is not known, the list says so.
- **Unclear:** datapoints whose place is not confirmed have their own list. You can show such a spot on demand; it
  is drawn differently and marked as unconfirmed.
- Only datapoints with a confirmed place become map spots. The server enforces this: it never sends a position for
  a quest datapoint.
- Names of missing datapoints (and quest hints) are hidden until you switch them on. Quest names are always shown.
- Filters per datapoint type, counters "collected / total".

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
| `--tiles PATH` | folder with map tiles (remembered) |
| `--settings FILE` | settings file (default `settings.json` next to `server.py`) |

The default save folder is `Documents\Horizon Forbidden West Complete Edition` (override with the environment
variable `HFWSAVE_SAVE_DIR`). The newest save in the folder and its direct sub-folders counts. Use it with one
playthrough: if the folder holds several, the most recently written save wins.

## Map background

The repository contains no map. Without further setup the background is the **fog-of-war image stored in your own
save** (coarse, 64 m per pixel).

If you have map tiles locally, point the app at their folder (folder button > Map tiles, or `--tiles`). Expected
layout: `{z}/{x}/{y}.png`, 256 px tiles, zoom 0-9 (zoom 2 and up is used), Leaflet `CRS.Simple`; at zoom 9, pixel
`x = (worldX + 5632) * 8`, `y = (9216 - worldY) * 8` (metres, world y points north). Missing tiles are simply left
empty. This project does not provide or create tiles.

## Privacy and safety

- **Read-only.** Save files are only opened for reading. Nothing is written to the save folder. The only file the
  app writes is its own settings file (chosen save path and tile folder). The browser stores view preferences in
  `localStorage`.
- **Local.** The server binds `127.0.0.1` only, so other devices cannot reach it. It rejects requests with a
  foreign `Host` or `Origin` header, so other web sites cannot use it through your browser. It has no accounts and
  no authentication: other programs on the same PC can talk to it.
- **No upload.** The server makes no network connections. Your save data is not sent anywhere.
- **One external request, from the page:** this prototype loads the map library [Leaflet](https://leafletjs.com/)
  1.9.4 from `cdnjs.cloudflare.com` (pinned with a subresource integrity hash, no referrer). Like any web request
  it shows cdnjs your IP address and browser; it carries no save data. A Content-Security-Policy limits the page to
  this server and cdnjs. Without internet the lists and counters work, the map does not.
- It is short: `server.py`, `web/`, and the decoder in `vendor/hfwsave/`. Read it before you run it if you like.

## Where the data comes from

`data/datapoints.json` is an extract from the game's data: for each datapoint its id, the save fact that marks it as
collected, name, type, world position or source quest, and notes on why it was sorted into its group. Some quest
hints were also checked against community wiki pages. The list is currently marked as a draft and may contain
mistakes; "Unclear" means just that. It was made for game version 1.5.80.0.

The repository contains **no game graphics, map tiles, icons or save files**. The icons are drawn for this tool.

Saves are read with [hfwsave](vendor/hfwsave) v0.3.0 (a copy of the author's save decoder, GPL-3.0, including a
type description from [odradek](https://github.com/ShadelessFox/odradek) by ShadelessFox, GPL-3.0). It was tested on
PC saves of game version 1.5.80.0; saves from old game versions without an embedded schema are not supported.

## Layout

```
server.py             local server: reads saves, serves the page, the fog image and local tiles
web/                  the page (plain HTML, CSS, JavaScript; no build step)
data/datapoints.json  the datapoint list
vendor/hfwsave/       save decoder (unchanged copy of v0.3.0)
tests/                python -m unittest
```

Built with AI assistance (Claude, through Claude Code).

## License

[GPL-3.0](LICENSE).

An unofficial fan project, not affiliated with, endorsed by or connected to Guerrilla Games or Sony Interactive
Entertainment. Horizon Forbidden West is a trademark of its owners.
