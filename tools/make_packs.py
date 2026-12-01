"""
Build the optional map packs and their manifest.

  python tools/make_packs.py <tile folder> [--out dist/packs] [--manifest map/packs.json]

<tile folder> holds {z}/{x}/{y}.png and is only read. One zip per optional zoom level is written to --out
(git-ignored by default; later attached to a GitHub release). The manifest records what the app may download:
size, file count and SHA-256 of every archive, plus the size of the zoom levels that ship in the repository.
The archives are reproducible: same tiles, same bytes.
"""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TAG = "maps-v1"  # the release the packs belong to
STANDARD = range(0, 7)
PACKS = [("high", "High", 7), ("very_high", "Very high", 8)]
GITHUB_LIMIT = 2 * 1024 ** 3  # per release asset


def tiles(folder, level):
    return sorted(Path(folder, str(level)).glob("*/*.png"), key=lambda p: (int(p.parent.name), int(p.stem)))


def main():
    ap = argparse.ArgumentParser(description="Build the optional map packs")
    ap.add_argument("tiles")
    ap.add_argument("--out", default=str(ROOT / "dist" / "packs"))
    ap.add_argument("--manifest", default=str(ROOT / "map" / "packs.json"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    shipped = [p for z in STANDARD for p in tiles(args.tiles, z)]
    manifest = {"format": 1, "tag": TAG,
                "standard": {"levels": [STANDARD[0], STANDARD[-1]], "files": len(shipped),
                             "unpacked": sum(p.stat().st_size for p in shipped)},
                "packs": []}
    for pack_id, name, level in PACKS:
        files = tiles(args.tiles, level)
        if not files:
            raise SystemExit(f"no tiles for zoom {level} in {args.tiles}")
        target = out / f"map-z{level}.zip"
        unpacked = 0
        with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED) as z:  # PNG does not shrink further
            for p in files:
                data = p.read_bytes()
                unpacked += len(data)
                z.writestr(zipfile.ZipInfo(f"{level}/{p.parent.name}/{p.name}", (2026, 1, 1, 0, 0, 0)), data)
        size = target.stat().st_size
        if size >= GITHUB_LIMIT:
            raise SystemExit(f"{target.name} is too large for one release asset")
        digest = hashlib.sha256()
        with open(target, "rb") as f:
            while block := f.read(1 << 20):
                digest.update(block)
        manifest["packs"].append({"id": pack_id, "name": name, "level": level, "file": target.name,
                                  "bytes": size, "unpacked": unpacked, "files": len(files),
                                  "sha256": digest.hexdigest()})
        print(f"{target.name}: {len(files)} tiles, {size / 1e6:.1f} MB")
    Path(args.manifest).write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"standard: {len(shipped)} tiles, {manifest['standard']['unpacked'] / 1e6:.1f} MB -> {Path(args.manifest).name}")


if __name__ == "__main__":
    main()
