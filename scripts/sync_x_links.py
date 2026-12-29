#!/usr/bin/env python3
"""Backfill X thread and per-clip URLs into an episode's episode.json and rebuild indexes.

Validates URL format (`https://x.com/aliabassix/status/<digits>`), ensures the target
episode lives inside this repo's `episodes/` directory, and rolls back `episode.json`
if `scripts/build.py` fails so no partial state is left behind.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = (ROOT / "episodes").resolve()
X_URL = re.compile(r"^https://x\.com/aliabassix/status/[0-9]+$")


def validate_url(url: str) -> str:
    if not X_URL.fullmatch(url.strip()):
        raise ValueError(f"Expected https://x.com/aliabassix/status/<id>, got {url!r}")
    return url.strip()


def sync(episode_dir: Path, thread_url: str | None, clip_links: dict[int, str], *, rebuild: bool = True):
    resolved = episode_dir.resolve()
    if not resolved.is_relative_to(ARCHIVE) or resolved == ARCHIVE:
        raise ValueError(f"Episode directory must be inside {ARCHIVE}: {resolved}")
    ep_path = resolved / "episode.json"
    if not ep_path.is_file():
        raise FileNotFoundError(f"Missing {ep_path}")
    original_bytes = ep_path.read_bytes()
    data = json.loads(original_bytes.decode("utf-8"))
    if thread_url:
        data["x_thread"] = validate_url(thread_url)
    moments = data.get("moments", [])
    for idx, url in sorted(clip_links.items()):
        if idx < 1 or idx > len(moments):
            raise ValueError(f"Clip index {idx} out of range (1..{len(moments)})")
        moments[idx - 1]["x_post"] = validate_url(url)
    ep_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    if rebuild:
        try:
            subprocess.run([sys.executable, str(ROOT / "scripts/build.py")], cwd=ROOT, check=True)
        except BaseException:
            ep_path.write_bytes(original_bytes)
            raise
    return data


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("episode", type=Path)
    ap.add_argument("--thread", help="X thread opener URL")
    ap.add_argument(
        "--clip",
        action="append",
        default=[],
        help="1-indexed clip mapping: N=https://x.com/aliabassix/status/...",
    )
    ap.add_argument("--no-rebuild", action="store_true")
    args = ap.parse_args()

    clips: dict[int, str] = {}
    for item in args.clip:
        if "=" not in item:
            ap.error(f"Expected N=URL for --clip, got {item!r}")
        k, v = item.split("=", 1)
        clips[int(k)] = v

    sync(args.episode.resolve(), args.thread, clips, rebuild=not args.no_rebuild)
    print(f"Synced X links for {args.episode}")


if __name__ == "__main__":
    main()
