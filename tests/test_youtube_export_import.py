#!/usr/bin/env python3
"""test_youtube_export_import.py — the input layer (Hermes-free).

Every accepted input shape is proven here: the normalized saved_items array
(inline and file), a Takeout playlist CSV (Liked videos.csv — Video Id,Time
Added, and the Data Portability header spelling), YouTube Activity JSON, a
plain text URL list, and the clean-error paths (missing file, empty CSV, an
item with no usable identity).
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import importlib.util

PLUGIN_PKG = "bowerbird_under_test"


def _load_plugin(pkg=PLUGIN_PKG):
    if pkg in sys.modules:
        return sys.modules[pkg]
    spec = importlib.util.spec_from_file_location(
        pkg, REPO_ROOT / "__init__.py",
        submodule_search_locations=[str(REPO_ROOT)])
    module = importlib.util.module_from_spec(spec)
    module.__path__ = [str(REPO_ROOT)]
    sys.modules[pkg] = module
    spec.loader.exec_module(module)
    return module


class ExportImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plugin = _load_plugin()
        import importlib
        cls.ei = importlib.import_module(PLUGIN_PKG + ".export_import")

    def test_inline_items_normalize(self):
        items = self.ei.load(items=[{"id": "abc123", "title": "T",
                                     "channel": "C", "tags": ["x"]}])
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"],
                         "https://www.youtube.com/watch?v=abc123")
        self.assertEqual(items[0]["kind"], "liked")

    def test_inline_missing_identity_is_invalid(self):
        with self.assertRaises(self.ei.ImportValidationError):
            self.ei.load(items=[{"title": "no id"}])

    def test_inline_missing_text_is_invalid(self):
        with self.assertRaises(self.ei.ImportValidationError):
            self.ei.load(items=[{"id": "abc123"}])

    def test_csv_takeout_liked_videos(self):
        csv_text = ("Video Id,Time Added\n"
                    "dQw4w9WgXcQ,2026-11-01T09:00:00Z\n"
                    "9bZkp7q19f0,2026-11-02T10:00:00Z\n")
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "Liked videos.csv"
            p.write_text(csv_text, encoding="utf-8")
            items = self.ei.load(path=str(p), import_dir=td)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["id"], "dQw4w9WgXcQ")
        self.assertEqual(items[0]["liked_at"], "2026-11-01T09:00:00Z")
        self.assertEqual(items[0]["kind"], "liked")
        self.assertEqual(items[0]["url"],
                         "https://www.youtube.com/watch?v=dQw4w9WgXcQ")

    def test_csv_dataportability_header(self):
        csv_text = ("Video ID,Playlist Video Creation Timestamp,Playlist ID\n"
                    "dQw4w9WgXcQ,2026-01-02T03:04:05+00:00,PLxyz\n")
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "playlist.csv"
            p.write_text(csv_text, encoding="utf-8")
            items = self.ei.load(path=str(p), import_dir=td)
        self.assertEqual(items[0]["id"], "dQw4w9WgXcQ")
        self.assertEqual(items[0]["kind"], "playlist")
        self.assertEqual(items[0]["liked_at"], "2026-01-02T03:04:05+00:00")

    def test_activity_json(self):
        data = [{"title": "A video", "titleUrl":
                 "https://www.youtube.com/watch?v=abcdefghijk",
                 "subtitles": [{"name": "A Channel"}],
                 "time": "2026-11-01T09:00:00Z"}]
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "activity.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            items = self.ei.load(path=str(p), import_dir=td)
        self.assertEqual(items[0]["id"], "abcdefghijk")
        self.assertEqual(items[0]["channel"], "A Channel")
        self.assertEqual(items[0]["title"], "A video")

    def test_saved_items_json_wrapped(self):
        data = {"likes": [{"id": "abc123", "title": "One"}]}
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "x.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            items = self.ei.load(path=str(p), import_dir=td)
        self.assertEqual(items[0]["id"], "abc123")

    def test_text_url_list(self):
        text = ("watch this https://youtu.be/dQw4w9WgXcQ\n"
                "and https://www.youtube.com/watch?v=9bZkp7q19f0\n")
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "list.txt"
            p.write_text(text, encoding="utf-8")
            items = self.ei.load(path=str(p), import_dir=td)
        self.assertEqual([i["id"] for i in items],
                         ["dQw4w9WgXcQ", "9bZkp7q19f0"])

    def test_activity_watch_history_is_watched_not_liked(self):
        """Activity / watch-history entries are things WATCHED: kind watched
        (Liked videos.csv stays kind liked)."""
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "watch-history.json"
            p.write_text(json.dumps([
                {"title": "A watched video",
                 "titleUrl": "https://www.youtube.com/watch?v=aaaaaaaaaaa",
                 "subtitles": [{"name": "Chan"}]}]), encoding="utf-8")
            items = self.ei.load(path=str(p), import_dir=td)
        self.assertEqual(items[0]["kind"], "watched")
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "Liked videos.csv"
            p.write_text("Video Id,Time Added\nabc12345678,2026-11-01 09:00:00\n",
                         encoding="utf-8")
            items = self.ei.load(path=str(p), import_dir=td)
        self.assertEqual(items[0]["kind"], "liked")

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(self.ei.ImportValidationError) as cm:
                self.ei.load(path="nope.json", import_dir=td)
            self.assertIn("not found", str(cm.exception))

    def test_empty_input_is_invalid(self):
        with self.assertRaises(self.ei.ImportValidationError):
            self.ei.load()

    def test_empty_csv_is_invalid(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "Liked videos.csv"
            p.write_text("Video Id,Time Added\n", encoding="utf-8")
            with self.assertRaises(self.ei.ImportValidationError):
                self.ei.load(path=str(p), import_dir=td)


class ImportPathGuardTests(unittest.TestCase):
    """The path guard: file imports live inside the owner-selected import_dir
    (symlinks resolved), Hermes' read guard applies, inline needs no folder."""

    SAMPLE = [{"id": "dQw4w9WgXcQ", "title": "A sample video"}]

    @classmethod
    def setUpClass(cls):
        cls.plugin = _load_plugin()
        cls.ei = importlib.import_module(PLUGIN_PKG + ".export_import")

    def _write(self, td, name="saved_items.json"):
        p = Path(td) / name
        p.write_text(json.dumps(self.SAMPLE), encoding="utf-8")
        return p

    def test_relative_path_resolves_inside_the_directory(self):
        with tempfile.TemporaryDirectory() as td:
            self._write(td)
            items = self.ei.load(path="saved_items.json", import_dir=td)
        self.assertEqual(len(items), 1)

    def test_absolute_path_inside_the_directory_is_accepted(self):
        with tempfile.TemporaryDirectory() as td:
            p = self._write(td)
            items = self.ei.load(path=str(p), import_dir=td)
        self.assertEqual(len(items), 1)

    def test_path_outside_the_directory_is_refused(self):
        with tempfile.TemporaryDirectory() as td, \
                tempfile.TemporaryDirectory() as other:
            p = Path(other) / "saved_items.json"
            p.write_text(json.dumps(self.SAMPLE), encoding="utf-8")
            with self.assertRaises(self.ei.ImportValidationError) as cm:
                self.ei.load(path=str(p), import_dir=td)
        self.assertIn("outside the owner-selected import_dir",
                      str(cm.exception))

    def test_dotdot_escape_is_refused(self):
        with tempfile.TemporaryDirectory() as outer:
            inbox = Path(outer) / "inbox"
            inbox.mkdir()
            (Path(outer) / "saved_items.json").write_text(
                json.dumps(self.SAMPLE), encoding="utf-8")
            with self.assertRaises(self.ei.ImportValidationError) as cm:
                self.ei.load(path="../saved_items.json", import_dir=str(inbox))
        self.assertIn("outside the owner-selected import_dir",
                      str(cm.exception))

    def test_symlink_pointing_outside_is_refused(self):
        with tempfile.TemporaryDirectory() as td, \
                tempfile.TemporaryDirectory() as other:
            target = Path(other) / "saved_items.json"
            target.write_text(json.dumps(self.SAMPLE), encoding="utf-8")
            os.symlink(target, Path(td) / "link.json")
            with self.assertRaises(self.ei.ImportValidationError) as cm:
                self.ei.load(path="link.json", import_dir=td)
        self.assertIn("outside the owner-selected import_dir",
                      str(cm.exception))

    def test_symlink_inside_resolves_and_is_accepted(self):
        with tempfile.TemporaryDirectory() as td:
            real = self._write(td, "real.json")
            os.symlink(real, Path(td) / "alias.json")
            items = self.ei.load(path="alias.json", import_dir=td)
        self.assertEqual(len(items), 1)

    def test_no_import_dir_refuses_the_file_but_inline_still_works(self):
        with tempfile.TemporaryDirectory() as td:
            p = self._write(td)
            with self.assertRaises(self.ei.ImportValidationError) as cm:
                self.ei.load(path=str(p))
        self.assertIn("import_dir", str(cm.exception))
        items = self.ei.load(items=self.SAMPLE)
        self.assertEqual(len(items), 1)

    def test_hermes_read_guard_refusal_blocks_the_read(self):
        with tempfile.TemporaryDirectory() as td:
            self._write(td)
            with self.assertRaises(self.ei.ImportValidationError) as cm:
                self.ei.load(path="saved_items.json", import_dir=td,
                             check_read=lambda p: "Blocked: credential store")
        self.assertIn("Hermes file-read protection", str(cm.exception))

    def test_hermes_read_guard_receives_the_resolved_path(self):
        seen = []
        with tempfile.TemporaryDirectory() as td:
            self._write(td)
            self.ei.load(path="saved_items.json", import_dir=td,
                         check_read=lambda p: seen.append(p) or None)
        self.assertEqual(len(seen), 1)
        self.assertEqual(Path(seen[0]).name, "saved_items.json")
        self.assertTrue(os.path.isabs(seen[0]))


class MapperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plugin = _load_plugin()
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        import importlib
        cls.mapper = importlib.import_module("map_items_to_repos")

    def test_map_item_shape(self):
        mapped = self.mapper.map_item({
            "id": "abc123", "title": "My Video Title", "channel": "Chan",
            "description": "some text", "tags": ["One"],
            "liked_at": "2026-11-01T09:00:00Z", "kind": "liked"})
        self.assertEqual(mapped["_saved_id"], "abc123")
        self.assertEqual(mapped["id"], "youtube:abc123")
        self.assertEqual(mapped["html_url"],
                         "https://www.youtube.com/watch?v=abc123")
        self.assertEqual(mapped["owner"]["login"], "Chan")
        self.assertIn("one", mapped["topics"])
        self.assertEqual(mapped["stargazers_count"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
