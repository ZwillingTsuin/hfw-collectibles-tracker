"""
Build data/places.json (campfires and settlements, shown on the map for orientation).

  python tools/extract_places.py <layers folder>

The layers folder holds campfire.json and settlement.json, each {"pins": [{"x", "y", "title", ...}]} with game
world metres, made from the game files by the author's own map tooling (not part of this repository).
Only the position and, for settlements, the name are kept. Campfires have no individual names.
"""
import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "places.json"


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    places = []
    for kind in ("campfire", "settlement"):
        pins = json.loads(Path(sys.argv[1], f"{kind}.json").read_text(encoding="utf-8"))["pins"]
        for p in sorted(pins, key=lambda p: (p["x"], p["y"])):
            places.append({"kind": kind, "name": p["title"] if kind == "settlement" else None,
                           "pos": [round(p["x"], 1), round(p["y"], 1)]})
    rows = ",\n".join("  " + json.dumps(p, ensure_ascii=False) for p in places)
    OUT.write_text('{"format": 1, "places": [\n' + rows + "\n]}\n", encoding="utf-8", newline="\n")
    print(f"{len(places)} places -> {OUT.name}")


if __name__ == "__main__":
    main()
