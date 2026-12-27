#!/usr/bin/env python3
"""python3 scripts/build.py new 2026-12-27-show-guest   a new episode folder from template/
python3 scripts/build.py                              checks every episode, then rebuilds the lists of moments and the front page
Nothing is written when a check fails, so a half finished page can never go out."""
import json, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = ("README.md", "research.md", "transcript.md")

def at(url, clock):
    s = 0
    for part in clock.split(":"): s = s*60 + int(part)
    return f"{url}{'&' if '?' in url else '?'}t={s}s"

def check(d):
    bad, e = [], json.loads((d/"episode.json").read_text())
    for k in ("title", "guests", "show", "episode_url", "uploaded", "minutes", "one_line", "moments"):
        if not e.get(k): bad.append(f"episode.json: {k} is empty")
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", e.get("uploaded", "")): bad.append("episode.json: uploaded is not a date")
    for name in PAGES:
        f = d/name
        if not f.exists(): bad.append(f"{name} is missing"); continue
        t = f.read_text()
        if e.get("episode_url") and e["episode_url"] not in t: bad.append(f"{name} does not link the full episode")
        if left := re.findall(r"\{[a-z_]+\}|\(LINK\)|<!-- (?!moments:)", t): bad.append(f"{name} still has template text: {left[0]}")
        for clock, url in re.findall(r"\[(\d+(?::\d\d)+)\]\(([^)]+)\)", t):
            if url != at(e.get("episode_url", ""), clock): bad.append(f"{name}: {clock} opens another minute")
        for link in re.findall(r"\]\((?!https?://|#|mailto:)([^)]+)\)", t):
            if not (d/link).exists(): bad.append(f"{name}: {link} does not exist")
    for m in e.get("moments", []):
        if not m.get("title") or not re.fullmatch(r"\d+(:\d\d)+", m.get("start", "")): bad.append(f"moment {m}: needs a title and a start like 12:34")
    other = [f.name for f in d.rglob("*") if f.is_file() and f.suffix.lower() not in (".md", ".json", ".pdf", ".png", ".jpg")]
    if other: bad.append(f"no videos or other files in here: {other}")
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
        moments = "\n".join(f"{n}. [{m['title']}]({at(u, m['start'])}) at {m['start']}" + (f" · [the clip on X]({m['x_post']})" if m.get("x_post") else "") for n, m in enumerate(e["moments"], 1))
        p = d/"README.md"; p.write_text(between(p.read_text(), "moments", moments))
        rows.append(f"| {e['uploaded']} | [{who} on {e['show']}](episodes/{d.name}/README.md) | {e['one_line']} |")
    if done:
        p = ROOT/"README.md"; p.write_text(between(p.read_text(), "episodes", "\n".join(rows)))
    print(f"ok, {len(done)} episodes")

if __name__ == "__main__": main()
