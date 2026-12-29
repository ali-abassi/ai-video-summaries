"""Verify that valid episodes compile cleanly + build all agent indexes, and broken packages fail closed."""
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
            capture_output=True,
            text=True,
        )
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stdout + result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)

    def episode(self, day, slug, *, extra_meta=None, summary_extra=None, transcript_extra=None):
        self.build("new", day, slug)
        d = self.root / "episodes" / day / slug
        meta = json.loads((d / "episode.json").read_text())
        self.assertEqual(meta["uploaded"], day)
        meta.update(
            title=f"Ada on {slug}",
            guests=[{"name": "Ada", "role": "Founder", "x": "ada"}],
            show="Show",
            host="Alex",
            episode_url=URL,
            minutes=40,
            topics=["AI", "evals"],
            one_line="She says it.",
            moments=[dict(title="A", start="01:05", x_post="https://x.com/aliabassix/status/1")],
        )
        if extra_meta:
            meta.update(extra_meta)
        (d / "episode.json").write_text(json.dumps(meta))
        (d / "notes.pdf").write_text("pdf")
        for name in ("README.md", "research.md", "summary.md", "transcript.md"):
            f = d / name
            text = re.sub(r"<!-- (?!moments:).*?-->", "", f.read_text())
            text = text.replace("(LINK)", f"({URL}&t={754 if name == 'summary.md' else 0}s)")
            text = text.replace("## Host", "## Host\nAlex hosts Show.")
            text = text.replace("## Guests", "## Guests\nAda is a guest.")
            if name == "transcript.md":
                # Realistic raw.py prepare() multi-paragraph format with timestamps & speaker prefixes
                text += (
                    f"\n\n[01:05]({URL}&t=65s) Ada — We run deterministic code checks before\n\n"
                    f"[01:22]({URL}&t=82s) Ada — calling any model judge in production.\n"
                )
                if transcript_extra:
                    text += "\n\n" + transcript_extra + "\n"
            if name == "summary.md" and summary_extra:
                text += "\n\n" + summary_extra + "\n"
            f.write_text(text.format(**dict(meta, guests="Ada")))
        return d

    def test_archive_agent_indexes_and_cross_paragraph_quotes(self):
        # Cross-paragraph quote + ordinary prose with two short quoted terms ("evals", "ship")
        summary_extra = (
            'The "evals" step means you write down every failure you see before you "ship".\n\n'
            '> "We run deterministic code checks before calling any model judge in production."'
        )
        self.episode(
            "2026-12-26",
            "before",
            extra_meta={
                "claims": [
                    {
                        "speaker": "Ada",
                        "claim": "Code checks precede model judges",
                        "quote": "We run deterministic code checks before calling any model judge",
                        "start": "01:05",
                        "topic": "evals",
                    }
                ]
            },
            summary_extra=summary_extra,
        )
        day = "2026-12-27"
        one = self.episode(
            day,
            "first",
            extra_meta={
                "claims": [
                    {
                        "speaker": "Ada",
                        "claim": "Deterministic checks run first",
                        "quote": "deterministic code checks before calling",
                        "start": "01:05",
                        "topic": "evals",
                    }
                ]
            },
        )
        ex = self.episode(day, "second", extra_meta={"transcript_mode": "excerpts_only"})
        self.build()

        # Verify excerpts_only is visibly marked on human & agent surfaces (including summary.md)
        self.assertIn("Excerpts only", (ex / "info.md").read_text())
        self.assertIn("excerpts only", (ex / "README.md").read_text())
        self.assertIn("excerpts only", (ex / "summary.md").read_text())
        self.assertIn("[excerpts only]", (self.root / "llms.txt").read_text())
        # Switching back to full restores clean label bidirectionally
        ex_meta = json.loads((ex / "episode.json").read_text())
        ex_meta["transcript_mode"] = "full"
        (ex / "episode.json").write_text(json.dumps(ex_meta))
        self.build()
        self.assertNotIn("excerpts only", (ex / "README.md").read_text())
        self.assertNotIn("excerpts only", (ex / "summary.md").read_text())
        ex_meta["transcript_mode"] = "excerpts_only"
        (ex / "episode.json").write_text(json.dumps(ex_meta))
        self.build()

        # Verify agent-native indexes + raw_base + raw_urls
        idx = json.loads((self.root / "index.json").read_text())
        self.assertEqual(idx["episode_count"], 3)
        self.assertIn("raw.githubusercontent.com", idx["raw_base"])
        self.assertTrue(idx["episodes"][0]["raw_urls"]["summary"].startswith(idx["raw_base"]))
        self.assertEqual(idx["episodes"][0]["moments"][0]["start_sec"], 65)
        self.assertEqual(len(idx["episodes"][0]["transcript_sha256"]), 64)

        guests = json.loads((self.root / "guests.json").read_text())
        self.assertEqual(guests["guest_count"], 1)
        self.assertIn("x:ada", guests["guests"])
        self.assertEqual(len(guests["guests"]["x:ada"]["episodes"]), 3)
        self.assertEqual(len(guests["guests"]["x:ada"]["claims"]), 2)

        # Verify sync_x_links.py succeeds and rolls back on broken rebuild + rejects outside dirs
        sync_proc = subprocess.run(
            [
                sys.executable,
                self.root / "scripts/sync_x_links.py",
                str(one),
                "--thread",
                "https://x.com/aliabassix/status/99901",
                "--clip",
                "1=https://x.com/aliabassix/status/99902",
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
        )
        self.assertEqual(sync_proc.returncode, 0, sync_proc.stderr)
        idx2 = json.loads((self.root / "index.json").read_text())
        first_rec = next(r for r in idx2["episodes"] if r["slug"] == "first")
        self.assertEqual(first_rec["x_thread"], "https://x.com/aliabassix/status/99901")
        self.assertEqual(first_rec["moments"][0]["x_post"], "https://x.com/aliabassix/status/99902")

        # Reject outside directory
        outside = self.root / "outside"
        outside.mkdir()
        bad_sync = subprocess.run(
            [
                sys.executable,
                self.root / "scripts/sync_x_links.py",
                str(outside),
                "--thread",
                "https://x.com/aliabassix/status/99903",
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(bad_sync.returncode, 0)

        # Rollback on failed rebuild
        saved_ep = (one / "episode.json").read_bytes()
        (ex / "notes.pdf").unlink()
        fail_sync = subprocess.run(
            [
                sys.executable,
                self.root / "scripts/sync_x_links.py",
                str(one),
                "--thread",
                "https://x.com/aliabassix/status/99999",
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(fail_sync.returncode, 0)
        self.assertEqual((one / "episode.json").read_bytes(), saved_ep)

    def test_quote_bypass_and_excerpts_still_verified(self):
        # Claude B1 exact bypass repro: short quoted term before fabricated long quote
        d = self.episode(
            "2026-12-27",
            "bypass-check",
            summary_extra=(
                'He calls it "vibes", adding emphatically afterwards: '
                '"this completely invented ten word quote never appeared anywhere"'
            ),
        )
        self.build(error="long quote not found")
        # Even in excerpts_only mode, ungrounded quotes MUST still fail
        meta = json.loads((d / "episode.json").read_text())
        meta["transcript_mode"] = "excerpts_only"
        (d / "episode.json").write_text(json.dumps(meta))
        self.build(error="long quote not found")

    def test_blocks_speaker_splicing_misattribution_wrong_time_and_wrapped_odd_quotes(self):
        # 1. Cross-speaker splicing MUST fail: Alex + Ada across speaker turn cannot pass as one quote
        d = self.episode(
            "2026-12-27",
            "splice-check",
            transcript_extra=(
                f"[02:00]({URL}&t=120s) Alex — So you would never ship this feature\n\n"
                f"[02:05]({URL}&t=125s) Ada — without running real code evals first."
            ),
            summary_extra='> "So you would never ship this feature without running real code evals first."',
        )
        self.build(error="contiguous speaker passage")

        # 2. Multi-line wrapped fabricated quote MUST fail
        (d / "summary.md").write_text(
            f"# Summary\n\n[02:00]({URL}&t=120s)\n\n"
            '"This completely fabricated quote wraps across\ntwo markdown lines and still gets caught."\n'
        )
        self.build(error="contiguous speaker passage")

        # 3. Unbalanced quote mark MUST fail (prevents odd-quote bypass)
        (d / "summary.md").write_text(
            f'# Summary\n\n[02:00]({URL}&t=120s) He said "unbalanced quote without closing.\n'
        )
        self.build(error="unbalanced quote marks")

        # 4. Host words attributed to Guest OR claim at wrong timestamp MUST fail
        (d / "summary.md").write_text(f"# Summary\n\n[02:00]({URL}&t=120s) Clean summary.\n")
        meta = json.loads((d / "episode.json").read_text())
        meta["claims"] = [
            {
                "speaker": "Ada",
                "claim": "Host words misattributed to Ada",
                "quote": "So you would never ship this feature",
                "start": "02:00",
            }
        ]
        (d / "episode.json").write_text(json.dumps(meta))
        self.build(error="not spoken by 'Ada'")

        meta["claims"] = [
            {
                "speaker": "Ada",
                "claim": "Right speaker wrong minute",
                "quote": "without running real code evals first",
                "start": "15:00",
            }
        ]
        (d / "episode.json").write_text(json.dumps(meta))
        self.build(error="does not match the transcript time")

        # 5. Same guest without X handle in second episode merges into existing x:ada key
        meta["claims"] = []
        meta["guests"] = [{"name": "Ada", "role": "Founder"}]
        (d / "episode.json").write_text(json.dumps(meta))
        self.episode("2026-12-26", "with-handle")
        self.build()
        guests = json.loads((self.root / "guests.json").read_text())["guests"]
        self.assertEqual(list(guests.keys()), ["x:ada"])
        self.assertEqual(len(guests["x:ada"]["episodes"]), 2)

    def test_guest_keys_unicode_and_claims_and_topics_validation(self):
        # Non-Latin + accented guest names do not collapse to empty or collide
        self.episode(
            "2026-12-27",
            "unicode-guests",
            extra_meta={
                "guests": [
                    {"name": "José", "role": "Researcher"},
                    {"name": "Jos", "role": "Engineer"},
                    {"name": "李飞飞", "role": "Professor"},
                ]
            },
        )
        self.build()
        guests = json.loads((self.root / "guests.json").read_text())["guests"]
        self.assertEqual(len(guests), 3)
        self.assertIn("name:josé", guests)
        self.assertIn("name:jos", guests)
        self.assertIn("name:李飞飞", guests)

        # Reject invalid topics string, bad timestamp, unknown claim speaker, ungrounded claim quote
        bad = self.episode("2026-12-27", "bad-claims")
        ep_path = bad / "episode.json"
        base_meta = json.loads(ep_path.read_text())

        for mut, expected_err in [
            ({"topics": "AI"}, "topics must be a list"),
            ({"x_thread": "https://evil.example/status/1"}, "invalid x_thread"),
            (
                {
                    "claims": [
                        {
                            "speaker": "Unknown Person",
                            "claim": "Something",
                            "quote": "deterministic code checks before calling",
                            "start": "01:05",
                        }
                    ]
                },
                "not in episode guests or host",
            ),
            (
                {
                    "claims": [
                        {
                            "speaker": "Ada",
                            "claim": "Out of bounds",
                            "quote": "deterministic code checks before calling",
                            "start": "99:99",
                        }
                    ]
                },
                "needs start like 12:34",
            ),
            (
                {
                    "claims": [
                        {
                            "speaker": "Ada",
                            "claim": "Past duration",
                            "quote": "deterministic code checks before calling",
                            "start": "55:00",
                        }
                    ]
                },
                "exceeds episode duration",
            ),
            (
                {
                    "claims": [
                        {
                            "speaker": "Ada",
                            "claim": "Fabricated",
                            "quote": "never spoken anywhere in this video",
                            "start": "01:05",
                        }
                    ]
                },
                "supporting quote not spoken by",
            ),
        ]:
            with self.subTest(expected_err=expected_err):
                ep_path.write_text(json.dumps({**base_meta, **mut}))
                self.build(error=expected_err)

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
