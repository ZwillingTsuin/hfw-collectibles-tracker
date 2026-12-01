"""Done rules, counting, and the hard rule: only group "site" becomes a map marker. No save files needed."""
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


def everything(data):
    """A made-up save state in which every readable rule is fulfilled."""
    done = {"fact": set(), "quest": set(), "container": set()}
    rules = [i["done"] for i in data["items"]]
    rules += [e["done"] for t in data["types"] for e in (t.get("unmatched") or {}).get("entries", [])]
    for rule in filter(None, rules):
        done[rule["by"]].update(rule.get("ids") or [rule["id"]])
    return done


class Rules(unittest.TestCase):
    data = server.load_collectables()
    by_id = {d["id"]: d for d in data["items"]}

    def check(self, done):
        shown = server.view(self.data, done)
        self.assertTrue(shown["markers"])
        for m in shown["markers"]:
            self.assertEqual(self.by_id[m["id"]]["group"], "site")
        for q in shown["quests"]:
            self.assertNotIn("pos", q)
            self.assertEqual(self.by_id[q["id"]]["group"], "quest")
        sites = sum(d["group"] == "site" and bool(d["pos"]) for d in self.by_id.values())
        self.assertEqual(len(shown["markers"]), sites)
        listed = sum(len(shown[k]) for k in ("markers", "quests", "unclear"))
        self.assertEqual(listed, len(self.by_id))
        return shown

    def test_nothing_done(self):
        shown = self.check(server.NOTHING_DONE)
        self.assertEqual([c[0] for c in shown["counts"].values()], [0, 0, 0, 0])

    def test_everything_done(self):
        shown = self.check(everything(self.data))
        for key, (have, total) in shown["counts"].items():
            self.assertEqual(have, total, key)  # 100 % must be reachable
        for t in shown["types"]:
            self.assertEqual(t["done"], t["total"], t["id"])
        for group in ("markers", "quests", "unclear"):
            for item in shown[group]:
                self.assertEqual(item["collected"], item["readable"], item["id"])

    def test_totals(self):
        types = {t["id"]: t for t in server.view(self.data, server.NOTHING_DONE)["types"]}
        self.assertEqual((types["aerial"]["total"], types["aerial"]["items"]), (6, 12))  # 12 spots, 6 captures
        self.assertEqual((types["pangea"]["total"], types["pangea"]["items"]), (5, 5))
        for name in ("barrier", "metal_flower", "firegleam"):
            self.assertEqual((types[name]["readable"], types[name]["total"]), (False, 0), name)
        self.assertEqual(sum(t["total"] for t in types.values() if t["group"] == "datapoints"),
                         sum(d["type"].startswith("dp_") for d in self.data["items"]))

    def test_unknown_group_is_never_a_marker(self):
        data = {"types": [{"id": "t", "title": "T", "group": "collectibles"}],
                "items": [{"id": "a", "type": "t", "name": "n", "group": "new", "pos": [1, 2], "done": None}]}
        self.assertEqual(server.view(data, server.NOTHING_DONE)["markers"], [])


class DoneRules(unittest.TestCase):
    done = {"fact": {"f"}, "quest": {"q"}, "container": {"c"}}

    def test_each_rule_reads_its_own_set(self):
        self.assertTrue(server.is_done({"by": "fact", "id": "f"}, self.done))
        self.assertTrue(server.is_done({"by": "quest", "id": "q"}, self.done))
        self.assertTrue(server.is_done({"by": "container", "ids": ["x", "c"]}, self.done))
        for rule in ({"by": "fact", "id": "q"}, {"by": "quest", "id": "f"}, {"by": "container", "ids": ["f"]}):
            self.assertFalse(server.is_done(rule, self.done), rule)

    def test_no_or_unknown_rule_is_never_done(self):
        for rule in (None, {}, {"by": "map_state", "id": "f"}):
            self.assertFalse(server.is_done(rule, self.done))
            self.assertFalse(server.readable(rule))

    def test_ticks_from_a_decoded_tree(self):
        tree = {
            "FactDatabase": {"ctx": {"bool": [("yes", True), ("no", False)], "int": [("number", 3)]}, "_tail": {}},
            "QuestSystem": {"Story": {"Representations": [], "QuestSaves": [
                {"QuestResourceUUID": name, "State": state, "StartTime": 0, "LastProgressTime": 0, "RunState": 0,
                 "Sections": []} for name, state in (("won", "Succeeded"), ("open", "Active"))]}},
            "EconomyManagerRestoreState": {"LootContainerStates": [
                {"LootEntityUUID": "emptied", "Items": []},
                {"LootEntityUUID": "full", "Items": [{"InventoryItemResourceUUID": "i", "InventoryItemUUID": "u",
                                                      "Amount": 1}]}]}}
        self.assertEqual(server.ticks(tree), {"fact": {"yes"}, "quest": {"won"}, "container": {"emptied"}})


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
