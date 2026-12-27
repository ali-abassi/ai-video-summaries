"""python3 scripts/test_build.py : a full page passes, and each broken one is refused before anything is written."""
import json, re, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; URL = "https://www.youtube.com/watch?v=abc"
def trial(change=None):
    t = Path(tempfile.mkdtemp())
    for x in ("template", "scripts"): shutil.copytree(ROOT/x, t/x)
    (t/"README.md").write_text("<!-- episodes:start -->\nold\n<!-- episodes:end -->\n"); (t/"episodes").mkdir()
    run = lambda *a: subprocess.run([sys.executable, t/"scripts/build.py", *a], capture_output=True, text=True)
    run("new", "2026-12-27-show-ada"); d = t/"episodes/2026-12-27-show-ada"
    e = dict(title="Ada on Show", guests=[{"name": "Ada"}], show="Show", episode_url=URL, uploaded="2026-12-27", minutes=40, one_line="She says it.", moments=[dict(title="A", start="01:05", x_post="https://x.com/a/status/1")])
    (d/"episode.json").write_text(json.dumps(e)); (d/"notes.pdf").write_text("pdf")
    for f in d.glob("*.md"):
        s = re.sub(r"<!-- (?!moments:).*?-->\n?", "", f.read_text(), flags=re.S).replace("(LINK)", f"({URL}&t=754s)" if "12:34" in f.read_text() else f"({URL}&t=0s)")
        f.write_text(s.format(**{k: str(v) for k, v in e.items()} | dict(guests="Ada")))
    if change: change(d)
    p = run(); return p.returncode, p.stdout+p.stderr, (t/"README.md").read_text(), (d/"README.md").read_text()
c, out, front, page = trial(); assert c == 0 and "She says it." in front and "old" not in front and "&t=65s" in page and "[the clip on X](https://x.com/a/status/1)" in page, out
def edit(name, a, b): return lambda d: (d/name).write_text((d/name).read_text().replace(a, b))
for why, change in {"still has template text": edit("research.md", "## Terms", "<!-- hint -->"), "does not link the full episode": edit("transcript.md", URL, "x"), "opens another minute": edit("README.md", "t=754s", "t=12s"),
                    "does not exist": lambda d: (d/"notes.pdf").unlink(), "one_line is empty": edit("episode.json", "She says it.", ""), "start like 12:34": edit("episode.json", "01:05", "soon"), "no videos": lambda d: (d/"a.mp4").write_text("x")}.items():
    c, out, front, _ = trial(change); assert c and why in out and "old" in front, (why, out)
print("ok: 8 cases")
