"""
Copy the soft map border into map/edge.png.

  python tools/copy_edge.py <map data folder>

<map data folder> holds edge.png, made by the author's own map tooling (not part of this repository) from the game
files: a 2048 px gray+alpha image covering the whole tile area, black where there is no map. It lies over the
tiles, hides their ragged square border and the untextured filler squares, and fades into the black background.
It is only read.
"""
import shutil
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "map" / "edge.png"


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    source = Path(sys.argv[1], "edge.png")
    if not source.is_file():
        sys.exit(f"no edge.png in {sys.argv[1]}")
    shutil.copyfile(source, OUT)
    print(f"edge.png -> map/ ({OUT.stat().st_size / 1e3:.0f} KB)")


if __name__ == "__main__":
    main()
