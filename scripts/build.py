#!/usr/bin/env python3
"""Create a dated video folder or validate the archive and rebuild its indexes."""
from datetime import date
import json, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = ROOT/"episodes"
PAGES = ("README.md", "summary.md", "research.md", "transcript.md")

def at(url, clock):
    s = 0
    for part in clock.split(":"): s = s*60 + int(part)
    return f"{url}{'&' if '?' in url else '?'}t={s}s"

def valid_date(day):
    try:
        return date.fromisoformat(day).isoformat() == day
    except (TypeError, ValueError):
        return False


def scaffold(day, slug):
    if not valid_date(day) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        sys.exit("Use YYYY-MM-DD and a lowercase video title with hyphens.")
    d = ARCHIVE/day/slug
    if d.exists():
        sys.exit(f"Already exists: {d}")
    shutil.copytree(ROOT/"template", d)
    meta = d/"episode.json"
    e = json.loads(meta.read_text())
    e["uploaded"] = day
    meta.write_text(json.dumps(e, indent=2) + "\n")
    print(d)


def check(d):
    bad, e = [], json.loads((d/"episode.json").read_text())
    for k in ("title", "guests", "host", "show", "episode_url", "uploaded", "minutes", "one_line", "moments"):
        if not e.get(k): bad.append(f"episode.json: {k} is empty")
    if not valid_date(e.get("uploaded")) or e["uploaded"] != d.parent.name:
        bad.append("episode.json: upload date must match the folder date")
    if any(not g.get("name", "").strip() for g in e.get("guests", [])):
        bad.append("episode.json: missing guest name")
    if not (d/"notes.pdf").is_file():
        bad.append("notes.pdf does not exist")
    for name in PAGES:
        f = d/name
        if not f.exists(): bad.append(f"missing {name}"); continue
        t = f.read_text()
        if name == "research.md":
            for heading in ("Host", "Guests"):
                section = re.search(rf"^## {heading}[ \t]*$([\s\S]*?)(?=^## |\Z)", t, re.M)
                if not section or not section[1].strip():
                    bad.append(f"research.md: missing {heading} section")
        if e.get("episode_url") and e["episode_url"] not in t: bad.append(f"{name} does not link the full episode")
        if left := re.findall(r"\{[a-z_]+\}|\(LINK\)|<!-- (?!moments:)", t): bad.append(f"{name} still has template text: {left[0]}")
        for clock, url in re.findall(r"\[(\d+(?::\d\d)+)\]\(([^)]+)\)", t):
            if url != at(e.get("episode_url", ""), clock): bad.append(f"{name}: {clock} opens another minute")
        for link in re.findall(r"\]\((?!https?://|#|mailto:)([^)]+)\)", t):
            if link != "info.md" and not (d/link).exists(): bad.append(f"{name}: {link} does not exist")
    for m in e.get("moments", []):
        if not m.get("title") or not re.fullmatch(r"\d+(:\d\d)+", m.get("start", "")): bad.append(f"moment {m}: needs a title and a start like 12:34")
    other = [f.name for f in d.rglob("*") if f.is_file() and f.suffix.lower() not in (".md", ".json", ".pdf", ".png", ".jpg")]
    if other: bad.append(f"no videos or other files in here: {other}")
    return e, bad

def between(text, mark, new):
    return re.sub(rf"<!-- {mark}:start -->.*?<!-- {mark}:end -->", lambda _: f"<!-- {mark}:start -->\n{new}\n<!-- {mark}:end -->", text, flags=re.S)

def main():
    if len(sys.argv) > 1:
        if len(sys.argv) == 4 and sys.argv[1] == "new":
            return scaffold(*sys.argv[2:])
        sys.exit("Usage: python3 scripts/build.py [new YYYY-MM-DD video-title]")

    ready, errors = [], []
    for day in sorted(ARCHIVE.iterdir(), reverse=True):
        if not day.is_dir() or day.name.startswith("."):
            continue
        if not valid_date(day.name):
            errors.append(f"{day.name}: expected a YYYY-MM-DD directory")
            continue
        for d in sorted(day.iterdir()):
            if not d.is_dir() or d.name.startswith("."):
                continue
            try:
                e, bad = check(d)
            except (FileNotFoundError, json.JSONDecodeError) as exc:
                errors.append(str(exc))
                continue
            errors.extend(f"{day.name}/{d.name}: {msg}" for msg in bad)
            ready.append((d, e))
    if errors:
        sys.exit("\n".join(errors + ["Nothing was written."]))

    groups = {}
    template = (ROOT/"template/info.md").read_text()
    for d, e in ready:
        guests = ", ".join(g["name"] for g in e["guests"])
        info = template.format_map(dict(e, guests=guests))
        (d/"info.md").write_text(info)
        moments = []
        for i, m in enumerate(e["moments"], 1):
            link = at(e["episode_url"], m["start"])
            text = f"{i}. [{m['title']}]({link}) at {m['start']}"
            if m.get("x_post"):
                text += f" · [the clip on X]({m['x_post']})"
            moments.append(text)
        page = d/"README.md"
        page.write_text(between(page.read_text(), "moments", "\n".join(moments)))
        groups.setdefault(d.parent, []).append((d.name, e, guests))

    def entry(prefix, slug, e, guests):
        folder = prefix + slug
        return (f"**[{e['title']}]({folder}/summary.md)**<br>\n"
                f"{e['show']} · {guests}<br>\n{e['one_line']}<br>\n"
                f"[Info]({folder}/info.md) · [Research]({folder}/research.md) · "
                f"[Transcript]({folder}/transcript.md) · [PDF notes]({folder}/notes.pdf)")

    rows = []
    for day, entries in groups.items():
        prefix = f"episodes/{day.name}/"
        rows.append(f"### [{day.name}]({prefix})")
        rows.extend(entry(prefix, *item) for item in entries)
        daily = [f"# {day.name}"] + [entry("", *item) for item in entries]
        (day/"README.md").write_text("\n\n".join(daily) + "\n")
    front = ROOT/"README.md"
    empty = "First summary coming soon. [Clips on X →](https://x.com/aliabassix)"
    front.write_text(between(front.read_text(), "episodes", "\n\n".join(rows) or empty))
    print(f"ok, {len(ready)} episodes")


if __name__ == "__main__":
    main()
