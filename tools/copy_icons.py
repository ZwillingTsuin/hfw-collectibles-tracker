"""
Copy the few map symbols the page uses into web/icons/.

  python tools/copy_icons.py <game data folder>

<game data folder> holds map/layers.json (categories with an "icon" id) and icons/icons.json (id -> PNG file
below icons/), made from the game files by the author's own map tooling (not part of this repository). It is only
read. The symbols are the game's own graphics; see README.md.
"""
import json
import shutil
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "web" / "icons"
# categories of layers.json the page needs; each is saved as web/icons/<category>.png
CATEGORIES = ("dp_text", "dp_audio", "dp_holo", "dp_glyph", "dp_rcc", "dp_relic", "black_box", "salvage",
              "campfire", "settlement")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    game = Path(sys.argv[1])
    layers = json.loads((game / "map" / "layers.json").read_text(encoding="utf-8"))
    library = json.loads((game / "icons" / "icons.json").read_text(encoding="utf-8"))["icons"]
    ids = {c["id"]: c.get("icon") for g in layers["groups"] for c in g["categories"]}
    sources = {}
    for category in CATEGORIES:
        entry = library.get(ids.get(category) or "")
        if not entry or not entry.get("file"):
            sys.exit(f"no icon file for {category}")
        sources[category] = game / "icons" / entry["file"]
    OUT.mkdir(parents=True, exist_ok=True)
    for category, source in sources.items():
        shutil.copyfile(source, OUT / f"{category}.png")
    print(f"{len(sources)} icons -> web/icons/")


if __name__ == "__main__":
    main()
