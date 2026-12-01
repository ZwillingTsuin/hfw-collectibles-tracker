"""The hard rule: only datapoints of group "site" become map markers. No save files needed."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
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
    def test_png_header(self):
        png = server.png_indexed(2, 2, bytes([0, 94, 200, 255]), server.FOG_PALETTE)
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(len(server.FOG_PALETTE), 256)


if __name__ == "__main__":
    unittest.main()
