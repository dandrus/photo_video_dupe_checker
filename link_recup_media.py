#!/usr/bin/env python3
"""
Hard-link all photo/video files from recup_dir.* into a flat recup_batch/ directory.
Hard links use zero extra disk space on the same filesystem.
"""
import os
import sys
from pathlib import Path

WORKING = Path.home() / "working"
DEST = WORKING / "recup_batch"

MEDIA_EXT = {
    ".jpg", ".jpeg", ".png", ".gif", ".heic", ".heif", ".tiff", ".tif",
    ".bmp", ".webp", ".raw", ".cr2", ".nef", ".arw", ".dng",
    ".mp4", ".mov", ".avi", ".mkv", ".m4v", ".3gp", ".wmv", ".flv", ".mts", ".m2ts",
}

def main():
    DEST.mkdir(exist_ok=True)
    recup_dirs = sorted(WORKING.glob("recup_dir.*"), key=lambda p: int(p.name.split(".")[-1]))
    total = len(recup_dirs)
    linked = 0
    skipped = 0

    for i, rdir in enumerate(recup_dirs, 1):
        if i % 100 == 0 or i == total:
            print(f"  [{i}/{total}] {rdir.name}  linked={linked}", flush=True)
        for f in rdir.iterdir():
            if not f.is_file():
                continue
            if f.suffix.lower() not in MEDIA_EXT:
                continue
            dest = DEST / f.name
            # Resolve naming collision by prepending the source dir number
            if dest.exists():
                dir_num = rdir.name.split(".")[-1]
                dest = DEST / f"{dir_num}_{f.name}"
                # If still conflicts, add counter
                counter = 2
                while dest.exists():
                    dest = DEST / f"{dir_num}_{counter}_{f.name}"
                    counter += 1
            try:
                os.link(f, dest)
                linked += 1
            except OSError as e:
                print(f"  WARN: {f} -> {dest}: {e}", file=sys.stderr)
                skipped += 1

    print(f"\nDone. {linked} files linked, {skipped} skipped.")
    print(f"Output: {DEST}")
    print(f"\nNext step:")
    print(f"  cd ~/working/photos")
    print(f"  .venv/bin/python3 media_dupe_checker.py ~/working/recup_batch/")

if __name__ == "__main__":
    main()
