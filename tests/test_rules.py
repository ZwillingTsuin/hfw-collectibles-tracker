"""The hard rule: only datapoints of group "site" become map markers. No save files needed."""
import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import mappacks  # noqa: E402
import server  # noqa: E402


class Rules(unittest.TestCase):
    data = server.load_datapoints()

    def check(self, collected):
        shown = server.view(self.data, collected)
        by_id = {d["id"]: d for d in self.data["datapoints"]}
        self.assertTrue(shown["markers"])
        for m in shown["markers"]:
            self.assertEqual(by_id[m["id"]]["group"], "site")
        for q in shown["quests"]:
            self.assertNotIn("pos", q)
        sites = sum(d["group"] == "site" and bool(d["pos"]) for d in by_id.values())
        self.assertEqual(len(shown["markers"]), sites)
        listed = sum(len(shown[k]) for k in ("markers", "quests", "unclear"))
        self.assertEqual(listed, len(by_id))
        self.assertEqual(sum(c[0] for c in shown["counts"].values()),
                         sum(d["fact"] in collected for d in by_id.values()))

    def test_nothing_collected(self):
        self.check(set())

    def test_everything_collected(self):
        self.check({d["fact"] for d in self.data["datapoints"]})

    def test_unknown_group_is_never_a_marker(self):
        data = {"datapoints": [{"id": "a", "fact": "f", "kind": "k", "group": "new", "pos": [1, 2], "name": "n"}]}
        self.assertEqual(server.view(data, set())["markers"], [])


class Saves(unittest.TestCase):
    def test_save_names(self):
        for name in ("autosave0.dat", "manualsave12.dat", "quicksave3.dat"):
            self.assertTrue(server.is_save_name(name))
        for name in ("profile.dat", "autosave0.bak", "notes.txt"):
            self.assertFalse(server.is_save_name(name))


class Png(unittest.TestCase):
    def test_fog_veil(self):
        png = server.png_indexed(2, 2, bytes([0, 94, 200, 255]), server.FOG_PALETTE, server.FOG_ALPHAS)
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertIn(b"tRNS", png)
        self.assertGreater(server.FOG_ALPHAS[0], server.FOG_ALPHAS[94])
        self.assertEqual(server.FOG_ALPHAS[255], 0)


class Packs(unittest.TestCase):
    """Download checks, against a made-up pack in a temporary folder (file://, no network)."""

    def run_pack(self, entries, **change):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "map").mkdir()
            with zipfile.ZipFile(tmp / "p.zip", "w") as z:
                for name in entries:
                    z.writestr(name, b"tile")
            data = (tmp / "p.zip").read_bytes()
            pack = {"id": "high", "name": "High", "level": 7, "file": "p.zip", "bytes": len(data),
                    "unpacked": 4 * len(entries), "files": len(entries),
                    "sha256": hashlib.sha256(data).hexdigest()} | change
            (tmp / "map" / "packs.json").write_text(json.dumps(
                {"tag": "t", "standard": {"levels": [0, 6], "unpacked": 1}, "packs": [pack]}))
            packs = mappacks.Packs(tmp / "map", tmp.as_uri())
            packs.download(7)
            packs.thread.join(20)
            written = sorted(p.relative_to(tmp).as_posix() for p in tmp.rglob("*.png"))
            result = packs.installed(7), packs.native_max(), written, packs.status()["rows"][1]["error"]
            if packs.installed(7):
                packs.remove(7)
                self.assertEqual(packs.native_max(), 6)
            return result

    def test_good_pack(self):
        installed, native, written, error = self.run_pack(["7/1/2.png", "7/1/3.png"])
        self.assertEqual((installed, native, error), (True, 7, None))
        self.assertEqual(written, ["map/extra/7/1/2.png", "map/extra/7/1/3.png"])

    def test_rejected(self):
        for entries, change in ((["7/1/2.png"], {"sha256": "0" * 64}), (["7/1/2.png"], {"bytes": 10}),
                                (["7/1/2.png", "../evil.png"], {}), (["7/1/2.png", "8/1/2.png"], {}),
                                (["7/1/2.png"], {"files": 2})):
            with self.subTest(entries=entries, change=change):
                installed, native, written, error = self.run_pack(entries, **change)
                self.assertEqual((installed, native, written), (False, 6, []))
                self.assertTrue(error)

    def test_sources(self):
        for url in ("https://example.org/a.zip", "file:///c/a.zip", "http://127.0.0.1:8000/a.zip"):
            self.assertTrue(mappacks.allowed_url(url), url)
        for url in ("http://example.org/a.zip", "ftp://example.org/a.zip", "file://server/share/a.zip"):
            self.assertFalse(mappacks.allowed_url(url), url)


class Paths(unittest.TestCase):
    home = r"C:\Users\Jane Doe"

    def test_user_folder_is_not_shown(self):
        for text, shown in ((self.home + r"\Documents\Saves", r"Documents\Saves"),
                            ("c:/users/jane doe/Documents/a.dat", "Documents/a.dat"),
                            (r"denied: 'C:\Users\Jane Doe\x.dat'", "denied: 'x.dat'"),
                            (self.home, "%USERPROFILE%")):
            self.assertEqual(server.pretty(text, self.home), shown)

    def test_other_paths_stay(self):
        for text in (r"D:\Saves", self.home + r"2\Saves", None):
            self.assertEqual(server.pretty(text, self.home), text)


class Restart(unittest.TestCase):
    def test_same_arguments_same_port_no_new_tab(self):
        command = server.restart_command(["--folder", "x", "--port", "0", "--port=9", "--no-browser"], 4790)
        self.assertEqual(command[2:], ["--folder", "x", "--port", "4790", "--no-browser"])


class Places(unittest.TestCase):
    def test_places(self):
        places = server.load_places()
        self.assertEqual({p["kind"] for p in places}, {"campfire", "settlement"})
        self.assertTrue(all(p["name"] is None for p in places if p["kind"] == "campfire"))


if __name__ == "__main__":
    unittest.main()
