#!/usr/bin/env python3
"""python3 scripts/build.py new 2026-12-27-show-guest   a new episode folder from template/
python3 scripts/build.py                              checks every episode, then rebuilds the clip lists and the front page
Nothing is written when a check fails, so a half finished page can never go out."""
import json, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLIPS = "https://github.com/ali-abassi/ai-video-summaries/releases/download"  # the films of an episode are files of the release with its name
PAGES = ("README.md", "research.md", "transcript.md")

def at(url, clock):
    s = 0
    for part in clock.split(":"): s = s*60 + int(part)
    return f"{url}{'&' if '?' in url else '?'}t={s}s"

def check(d):
    bad, e = [], json.loads((d/"episode.json").read_text())
    for k in ("title", "guests", "show", "episode_url", "uploaded", "minutes", "one_line", "clips"):
        if not e.get(k): bad.append(f"episode.json: {k} is empty")
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", e.get("uploaded", "")): bad.append("episode.json: uploaded is not a date")
    for name in PAGES:
        f = d/name
        if not f.exists(): bad.append(f"{name} is missing"); continue
        t = f.read_text()
        if e.get("episode_url") and e["episode_url"] not in t: bad.append(f"{name} does not link the full episode")
        if left := re.findall(r"\{[a-z_]+\}|\(LINK\)|<!-- (?!clips:)", t): bad.append(f"{name} still has template text: {left[0]}")
        for clock, url in re.findall(r"\[(\d+(?::\d\d)+)\]\(([^)]+)\)", t):
            if url != at(e.get("episode_url", ""), clock): bad.append(f"{name}: {clock} opens another minute")
        for link in re.findall(r"\]\((?!https?://|#|mailto:)([^)]+)\)", t):
            if not (d/link).exists(): bad.append(f"{name}: {link} does not exist")
    for c in e.get("clips", []):
        if not c.get("title") or not re.fullmatch(r"\d\d-[a-z0-9-]+\.mp4", c.get("file", "")): bad.append(f"clip {c.get('file')}: needs a title and a file name like 01-short-name.mp4")
    big = [f.name for f in d.rglob("*") if f.is_file() and f.stat().st_size > 20e6]
    if big: bad.append(f"over 20 MB, belongs in the release: {big}")
    return e, bad

def between(text, mark, new):
    return re.sub(rf"<!-- {mark}:start -->.*?<!-- {mark}:end -->", lambda _: f"<!-- {mark}:start -->\n{new}\n<!-- {mark}:end -->", text, flags=re.S)

def main():
    if sys.argv[1:2] == ["new"]:
        d = ROOT/"episodes"/sys.argv[2]; shutil.copytree(ROOT/"template", d); return print(d)
    done, wrong = [], 0
    for d in sorted((ROOT/"episodes").glob("20*"), reverse=True):
        e, bad = check(d); done.append((d, e))
        for b in bad: print(f"{d.name}: {b}"); wrong += 1
    if wrong: sys.exit(f"{wrong} to fix, nothing was written")
    rows = ["| Uploaded | Episode | In one line |", "|---|---|---|"]
    for d, e in done:
        who = ", ".join(g["name"] for g in e["guests"]); u = e["episode_url"]
        clips = "\n".join(f"{n}. [{c['title']}]({CLIPS}/{d.name}/{c['file']}) · [{c['start']} in the episode]({at(u, c['start'])})" + (f" · [on X]({c['x_post']})" if c.get("x_post") else "") for n, c in enumerate(e["clips"], 1))
        p = d/"README.md"; p.write_text(between(p.read_text(), "clips", clips))
        rows.append(f"| {e['uploaded']} | [{who} on {e['show']}](episodes/{d.name}/README.md) | {e['one_line']} |")
    if done:
        p = ROOT/"README.md"; p.write_text(between(p.read_text(), "episodes", "\n".join(rows)))
    print(f"ok, {len(done)} episodes")

if __name__ == "__main__": main()
