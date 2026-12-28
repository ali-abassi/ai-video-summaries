"""Run the archive builder against real temporary folders, including failure cases."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
URL = "https://www.youtube.com/watch?v=abc"


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("template", "scripts"):
            shutil.copytree(ROOT / name, self.root / name)
        (self.root / "episodes").mkdir()
        self.front = self.root / "README.md"
        self.front.write_text("<!-- episodes:start -->\nold\n<!-- episodes:end -->\n")

    def build(self, *args, error=None):
        result = subprocess.run(
            [sys.executable, self.root / "scripts/build.py", *args],
            capture_output=True, text=True)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stdout + result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)

    def episode(self, day, slug):
        self.build("new", day, slug)
        d = self.root / "episodes" / day / slug
        meta = json.loads((d / "episode.json").read_text())
        self.assertEqual(meta["uploaded"], day)
        meta.update(title=f"Ada on {slug}", guests=[{"name": "Ada"}],
                    show="Show", host="Alex", episode_url=URL, minutes=40,
                    one_line="She says it.",
                    moments=[dict(title="A", start="01:05", x_post="https://x.com/a/status/1")])
        (d / "episode.json").write_text(json.dumps(meta))
        (d / "notes.pdf").write_text("pdf")
        for name in ("README.md", "research.md", "summary.md", "transcript.md"):
            f = d / name
            text = re.sub(r"<!-- (?!moments:).*?-->", "", f.read_text())
            text = text.replace("(LINK)", f"({URL}&t={754 if name == 'summary.md' else 0}s)")
            text = text.replace("## Host", "## Host\nAlex hosts Show.")
            text = text.replace("## Guests", "## Guests\nAda is a guest.")
            f.write_text(text.format(**dict(meta, guests="Ada")))
        return d

    def test_archive(self):
        self.episode("2026-12-26", "before")
        day = "2026-12-27"
        one = self.episode(day, "first")
        self.episode(day, "second")
        self.build()
        info = (one / "info.md").read_text()
        for field in ("Ada on first", URL, "Channel** Show", "Host** Alex", "Guests** Ada"):
            self.assertIn(field, info)
        home = self.front.read_text()
        self.assertNotIn("old", home)
        self.assertLess(home.index(day), home.index("2026-12-26"))
        self.assertEqual(home.count(f"### [{day}]"), 1)
        for slug in ("first", "second"):
            self.assertIn(f"episodes/{day}/{slug}/info.md", home)
            self.assertIn(f"{slug}/summary.md", (one.parent / "README.md").read_text())
        page = (one / "README.md").read_text()
        self.assertIn("&t=65s", page)
        self.assertIn("[the clip on X](https://x.com/a/status/1)", page)
        self.build("new", day, "first", error="Already exists")
        self.build("new", "2026-02-30", "wrong", error="YYYY-MM-DD")
        self.build("new", day, "../bad", error="YYYY-MM-DD")
        self.build()
        self.assertEqual(home, self.front.read_text())

    def test_invalid_packages_leave_the_index_alone(self):
        d = self.episode("2026-12-27", "first")
        cases = [
            ("episode.json", "2026-12-27", "2026-12-26", "folder date"),
            ("episode.json", "She says it.", "", "one_line is empty"),
            ("episode.json", "01:05", "soon", "start like 12:34"),
            ("episode.json", "Alex", "", "host is empty"),
            ("research.md", "## Host", "## Missing", "Host section"),
            ("research.md", "## Guests", "## Missing", "Guests section"),
            ("research.md", "## Terms", "<!-- hint -->", "still has template text"),
            ("transcript.md", URL, "x", "does not link the full episode"),
            ("summary.md", "t=754s", "t=12s", "opens another minute"),
        ]
        for name, old, new, error in cases:
            with self.subTest(error=error):
                f = d / name
                saved = f.read_text()
                f.write_text(saved.replace(old, new))
                self.build(error=error)
                f.write_text(saved)
        for name in ("summary.md", "notes.pdf"):
            f = d / name
            f.rename(d / "hold.md")
            self.build(error=name)
            (d / "hold.md").rename(f)
        (d / "a.mp4").write_text("x")
        self.build(error="no videos")
        self.assertIn("old", self.front.read_text())
        self.assertFalse((d.parent / "README.md").exists())


if __name__ == "__main__":
    unittest.main()
