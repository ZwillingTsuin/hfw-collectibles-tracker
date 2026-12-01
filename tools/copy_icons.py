"""
Copy the few game symbols the page uses into web/icons/.

  python tools/copy_icons.py <game data folder>

<game data folder> holds map/layers.json and icons/icons.json (id -> PNG file below icons/), made from the game
files by the author's own map tooling (not part of this repository). It is only read. Which symbol a type gets is
the "icon" id in data/collectables.json; campfires and settlements take theirs from layers.json. Every symbol is
saved as web/icons/<type>.png; other PNG files there are removed. The symbols are the game's own graphics; see
README.md.
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "icons"
PLACES = ("campfire", "settlement")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    game = Path(sys.argv[1])
    layers = json.loads((game / "map" / "layers.json").read_text(encoding="utf-8"))
    library = json.loads((game / "icons" / "icons.json").read_text(encoding="utf-8"))["icons"]
    types = json.loads((ROOT / "data" / "collectables.json").read_text(encoding="utf-8-sig"))["types"]
    wanted = {t["id"]: t.get("icon") for t in types}
    wanted |= {c["id"]: c.get("icon") for g in layers["groups"] for c in g["categories"] if c["id"] in PLACES}
    sources = {}
    for name, key in wanted.items():
        entry = library.get(key or "")
        if not entry or not entry.get("file") or not (game / "icons" / entry["file"]).is_file():
            print(f"no icon file for {name} ({key}); the page draws its own")
            continue
        sources[name] = game / "icons" / entry["file"]
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        if old.stem not in sources:
            old.unlink()
    for name, source in sources.items():
        shutil.copyfile(source, OUT / f"{name}.png")
    print(f"{len(sources)} icons -> web/icons/")


if __name__ == "__main__":
    main()
