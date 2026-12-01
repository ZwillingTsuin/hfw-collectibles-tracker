"""Done rules, counting, and the hard rule: only group "site" becomes a map marker. No save files needed."""
import argparse
import contextlib
import hashlib
import io
import json
import logging
import os
import sys
import tempfile
import time
import unittest
import unittest.mock
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import mappacks  # noqa: E402
from tools import clean_data  # noqa: E402
import server  # noqa: E402
import tracklog  # noqa: E402


def quiet():
    """Back to no log output, and let go of files in temporary folders."""
    for handler in list(tracklog.log.handlers):
        tracklog.log.removeHandler(handler)
        handler.close()
    tracklog.log.addHandler(logging.NullHandler())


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
        for url in ("http://example.org/a.zip", "ftp://example.org/a.zip", "file://server/share/a.zip",
                    "file:////server/share/a.zip"):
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
        self.assertEqual(command[2:], ["--port", "4790", "--no-browser"])


class Redaction(unittest.TestCase):
    home, users = r"C:\Users\Jane Doe", ["Jane Doe"]

    def clean(self, text):
        out = tracklog.redact(text, self.home, self.users)
        self.assertNotRegex(out.lower(), r"jane|doe", out)
        return out

    def test_profile_folder_in_every_spelling(self):
        for text in (self.home + r"\Documents\x.dat", "c:/users/jane doe/Documents/x.dat",
                     r"[Errno 13] denied: 'C:\\Users\\Jane Doe\\x.dat'", "file:///C:/Users/Jane%20Doe/x.zip",
                     self.home, "opening " + self.home + " failed"):
            self.assertIn("%USERPROFILE%", self.clean(text), text)

    def test_user_name_on_its_own_and_other_profiles(self):
        self.assertEqual(self.clean("owner Jane Doe."), "owner %USERPROFILE%.")
        self.assertEqual(self.clean(r"D:\Users\JANEDO~1\AppData\x"), r"%USERPROFILE%\AppData\x")
        self.assertEqual(tracklog.redact(r"C:\Users\Other Person\x", self.home, []), r"%USERPROFILE%\x")

    def test_account_number_and_address_login(self):
        out = self.clean(r"Documents\Horizon Forbidden West Complete Edition\76561190000000001\autosave0.dat")
        self.assertEqual(out, r"Documents\Horizon Forbidden West Complete Edition\<id>\autosave0.dat")
        self.assertEqual(self.clean("https://me:secret@example.org/a.zip"), "https://example.org/a.zip")

    def test_ordinary_text_stays(self):
        text = r"save read: quicksave3.dat, 812345 bytes from D:\Saves, decoded in 0.18 s"
        self.assertEqual(self.clean(text), text)

    def test_every_log_line_and_traceback_is_redacted(self):
        with tempfile.TemporaryDirectory() as tmp:
            tracklog.setup(tmp)
            try:
                name = str(Path.home() / "secret folder" / "x.dat")
                with contextlib.redirect_stderr(io.StringIO()):
                    tracklog.setup(tmp)
                    try:
                        raise OSError(13, "denied", name)
                    except OSError:
                        tracklog.log.exception("cannot read %s", name)
                written = Path(tmp, "tracker.log").read_text(encoding="utf-8")
                for text in (written, tracklog.text()):
                    self.assertIn("Traceback", text)
                    self.assertIn("%USERPROFILE%", text)
                    self.assertNotIn(str(Path.home()).lower(), text.lower().replace("\\\\", "\\"))
            finally:
                quiet()


class LogContents(unittest.TestCase):
    def test_a_save_read_logs_no_contents(self):
        info = {"file": "autosave0.dat", "title": "SECRET QUEST - Level 9 - 1:00:00", "quest": "SECRET QUEST",
                "kind": "Autosave", "position": [1234.56, -987.65]}
        done = {"fact": {"SECRETFACT"}, "quest": set(), "container": set()}
        meta = {"build": "b1", "format": 5, "bytes": 99}
        with tempfile.TemporaryDirectory() as tmp:
            tracklog.setup(Path(tmp) / "logs")
            try:
                Path(tmp, "autosave0.dat").write_bytes(b"x")
                old = Path(tmp, "autosave0.dat").stat().st_mtime - 60
                os.utime(Path(tmp, "autosave0.dat"), (old, old))
                app = server.App(Path(tmp) / "settings.json")
                app.settings["source"] = tmp
                with unittest.mock.patch.object(server, "read_save", return_value=(info, done, None, meta)):
                    app.refresh()
                text = tracklog.text()
                self.assertIn("save read: autosave0.dat, 99 bytes, game build b1", text)
                for secret in ("SECRET", "1234.5", "987.6", "Autosave"):
                    self.assertNotIn(secret, text)
            finally:
                quiet()


class UnreadableBlocks(unittest.TestCase):
    """A save of which only a part can be read (seen with two saves from 2024)."""

    def test_a_missing_block_is_unknown_not_empty(self):
        problems = {}
        tree = {"FactDatabase": {"c": {"bool": [("yes", True)]}},
                "QuestSystem": {"Story": {"Objectives": []}}}  # the wrong object, as after a decoder resync
        done = server.ticks(tree, problems)
        self.assertEqual(done, {"fact": {"yes"}, "quest": None, "container": None})
        self.assertEqual(sorted(problems), ["container", "quest"])

    def test_quests_without_objectives_still_read(self):
        tree = {"QuestSystem": {"Story": {"QuestSaves": [{"QuestResourceUUID": "q", "State": "Succeeded"}]}}}
        self.assertEqual(server.ticks(tree)["quest"], {"q"})

    def test_lost_is_neither_done_nor_missing(self):
        data = server.load_collectables()
        done = everything(data) | {"quest": None, "container": None}
        shown = server.view(data, done)
        for have, total in shown["counts"].values():
            self.assertEqual(have, total)  # nothing lost is counted as missing
        types = {t["id"]: t for t in shown["types"]}
        self.assertEqual((types["vista"]["total"], types["vista"]["lost"]), (0, 9))
        self.assertEqual(types["loot_greenshine"]["total"], 0)
        for item in shown["markers"] + shown["unclear"] + shown["quests"]:
            if item["lost"]:
                self.assertFalse(item["collected"] or item["readable"], item["id"])


class Search(unittest.TestCase):
    """Walking past saves that cannot be read, and coming back after the folder was gone."""

    def make(self, folder, names):
        old = time.time() - 1000
        for age, name in enumerate(names):  # first name = newest
            path = Path(folder, name)
            path.write_bytes(name.encode())
            os.utime(path, (old - age, old - age))

    @staticmethod
    def reader(path):
        if "auto" in Path(path).name:
            raise ValueError("broken")
        done = {"fact": set(), "quest": set(), "container": set()}
        return {"file": Path(path).name}, done, None, {"build": "b", "format": 1, "bytes": 1}

    def test_walks_past_many_unreadable_saves(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make(tmp, [f"autosave{i}.dat" for i in range(6)] + ["quicksave1.dat"])
            app = server.App(Path(tmp) / "settings.json")
            app.settings["source"] = tmp
            with unittest.mock.patch.object(server, "read_save", self.reader):
                for _ in range(server.TRIES + 1):
                    app.refresh()
            self.assertEqual(app.save, {"file": "quicksave1.dat"})
            self.assertIn("6 newer saves could not be read", app.error)
            self.assertIsNotNone(app.seen)

    def test_says_so_when_the_shown_save_is_all_that_is_left(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make(tmp, ["quicksave1.dat"])
            app = server.App(Path(tmp) / "settings.json")
            app.settings["source"] = tmp
            with unittest.mock.patch.object(server, "read_save", self.reader):
                app.refresh()
                Path(tmp, "quicksave1.dat").unlink()
                self.make(tmp, ["autosave0.dat"])
                app.refresh()
            self.assertEqual(app.save, {"file": "quicksave1.dat"})
            self.assertIn("could not be read", app.error)

    def test_the_banner_goes_when_the_folder_is_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp, "saves")
            folder.mkdir()
            self.make(folder, ["quicksave1.dat"])
            app = server.App(Path(tmp) / "settings.json")
            app.settings["source"] = str(folder)
            with unittest.mock.patch.object(server, "read_save", self.reader):
                app.refresh()
                folder.rename(Path(tmp, "away"))
                app.refresh()
                self.assertTrue(app.error)
                Path(tmp, "away").rename(folder)
                app.refresh()
            self.assertIsNone(app.error)


class Startup(unittest.TestCase):
    def test_settings_with_byte_order_mark_and_broken_ones(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "settings.json")
            for text, expected in (('\ufeff{"source": "x", "pack_source": "y"}', {"source": "x", "pack_source": "y"}),
                                   ("[]", {}), ('{"source": 5, "other": "z"}', {}), ("{", {}), ("", {})):
                path.write_text(text, encoding="utf-8")
                self.assertEqual(server.load_settings(path), expected, text)

    def test_choice_survives_settings_that_cannot_be_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = server.App(Path(tmp, "missing folder", "settings.json"))
            app.store("source", "x")
            self.assertEqual((app.settings["source"], app.unsaved), ("x", True))
            self.assertIn("could not be saved", app.notice())

    def test_port_range(self):
        self.assertEqual(server.port_number("65535"), 65535)
        for bad in ("70000", "-1", "abc"):
            with self.assertRaises(argparse.ArgumentTypeError):
                server.port_number(bad)

    def test_restart_does_not_apply_the_folder_again(self):
        command = server.restart_command(["--folder", "a", "--folder=b", "--settings", "s"], 5)
        self.assertEqual(command[2:], ["--settings", "s", "--port", "5", "--no-browser"])

    def test_default_save_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            moved = Path(tmp, "OneDrive", "Documents")
            (moved / server.GAME_FOLDER).mkdir(parents=True)
            with unittest.mock.patch.dict(os.environ, {}, clear=False), \
                    unittest.mock.patch.object(server, "documents_dir", return_value=moved):
                os.environ.pop("HFWSAVE_SAVE_DIR", None)
                self.assertEqual(server.default_save_dir(), moved / server.GAME_FOLDER)
                os.environ["HFWSAVE_SAVE_DIR"] = tmp
                self.assertEqual(server.default_save_dir(), Path(tmp))

    def test_errors_on_the_page_are_plain(self):
        for e in (OSError(13, "Permission denied", "C:/x/y.tmp"), TypeError("'list' object"), RecursionError()):
            text = server.friendly(e)
            self.assertNotIn("y.tmp", text)
            self.assertNotIn("object", text)


class Remove(unittest.TestCase):
    def test_a_level_in_use_stays_whole(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "extra" / "7" / "1").mkdir(parents=True)
            (Path(tmp) / "extra" / "7" / "1" / "2.png").write_bytes(b"t")
            (Path(tmp) / "packs.json").write_text(json.dumps(
                {"tag": "t", "standard": {"levels": [0, 6], "unpacked": 1},
                 "packs": [{"level": 7, "name": "High", "file": "p.zip", "bytes": 1, "unpacked": 1}]}))
            packs = mappacks.Packs(Path(tmp))
            with unittest.mock.patch.object(mappacks.os, "replace", side_effect=PermissionError(32, "in use")):
                with self.assertRaisesRegex(ValueError, "in use"):
                    packs.remove(7)
            self.assertTrue((Path(tmp) / "extra" / "7" / "1" / "2.png").is_file())
            packs.remove(7)
            self.assertFalse(packs.installed(7))
            self.assertEqual(list((Path(tmp) / "extra").iterdir()), [])


class ShippedData(unittest.TestCase):
    raw = server.DATA_FILE.read_text(encoding="utf-8")

    def test_no_internal_names_or_copied_notes(self):
        for word in ("GameHub", "wiki", "Wiki", ".md", "game+"):
            self.assertNotIn(word, self.raw)

    def test_it_has_been_through_the_cleaning_step(self):
        data = json.loads(self.raw)
        self.assertEqual(clean_data.clean(json.loads(self.raw)), data)
        self.assertEqual(clean_data.dump(data), self.raw)


class Places(unittest.TestCase):
    def test_places(self):
        places = server.load_places()
        self.assertEqual({p["kind"] for p in places}, {"campfire", "settlement"})
        self.assertTrue(all(p["name"] is None for p in places if p["kind"] == "campfire"))


if __name__ == "__main__":
    unittest.main()
