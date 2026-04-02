#!/usr/bin/env python3
"""
Classify recovered media files into high / medium / low likelihood of being
personal photos or videos, then copy them to sorted/high|medium|low/.

Scoring factors:
  + Extension: RAW/HEIC=+10, camera video=+7, BMP/GIF=-3
  + File size: large=more personal, tiny=likely icon/thumb
  + EXIF: DateTimeOriginal=+4, GPS=+3
  + Dimensions: high-megapixel=+3, tiny dimensions=-2
  + Filename: IMG_/DSC_/VID_=+2 each hit; icon/logo/setup=-4 each hit

Tiers:
  HIGH   score >= 6
  MEDIUM score  1-5
  LOW    score <= 0
"""

import argparse
import shutil
import sys
from pathlib import Path

try:
    from PIL import Image, ExifTags
    PIL_OK = True
except ImportError:
    PIL_OK = False
    print("Warning: Pillow not found – EXIF/dimension checks disabled", file=sys.stderr)

WORKING    = Path.home() / "working"
RECUP_GLOB = "recup_dir.*"
OUT_BASE   = WORKING / "sorted"
HIGH_DIR   = OUT_BASE / "high"
MED_DIR    = OUT_BASE / "medium"
LOW_DIR    = OUT_BASE / "low"

MEDIA_EXT = {
    ".jpg", ".jpeg", ".png", ".gif", ".heic", ".heif", ".tiff", ".tif",
    ".bmp", ".webp", ".raw", ".cr2", ".nef", ".arw", ".dng",
    ".mp4", ".mov", ".avi", ".mkv", ".m4v", ".3gp", ".wmv", ".flv", ".mts", ".m2ts",
}

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".heic", ".heif", ".tiff", ".tif", ".webp", ".bmp", ".gif"}
VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".m4v", ".3gp", ".wmv", ".flv", ".mts", ".m2ts"}
RAW_EXT   = {".cr2", ".nef", ".arw", ".dng", ".raw"}

PERSONAL_FILENAME = ["img_", "dsc", "dcim", "vid_", "mov_", "photo", "pict", "cam", "snapshot",
                     "selfie", "gopro", "iphone", "android", "samsung", "pixel"]
SYSTEM_FILENAME   = ["icon", "logo", "button", "setup", "install", "thumb", "cursor",
                     "sprite", "banner", "splash", "preview", "tile", "resource",
                     "asset", "toolbar", "widget", "ui_", "_ui", "bg_", "_bg",
                     "wallpaper_default", "placeholder"]


def get_exif_info(path: Path) -> tuple[bool, bool, int, int]:
    """Return (has_datetime_exif, has_gps, width, height). Fast – reads header only."""
    if not PIL_OK:
        return False, False, 0, 0
    ext = path.suffix.lower()
    if ext not in IMAGE_EXT or ext in {".gif", ".bmp", ".webp"}:
        # Still get dimensions for non-EXIF images
        try:
            with Image.open(path) as img:
                w, h = img.size
            return False, False, w, h
        except Exception:
            return False, False, 0, 0
    try:
        with Image.open(path) as img:
            w, h = img.size
            exif_data = img._getexif() if hasattr(img, "_getexif") else None
        if not exif_data:
            return False, False, w, h
        tag_names = {v: k for k, v in ExifTags.TAGS.items()}
        has_dt  = 306 in exif_data or 36867 in exif_data  # DateTime / DateTimeOriginal
        has_gps = 34853 in exif_data                        # GPSInfo
        return has_dt, has_gps, w, h
    except Exception:
        return False, False, 0, 0


def score_file(path: Path) -> int:
    ext        = path.suffix.lower()
    size       = path.stat().st_size
    name_lower = path.stem.lower()
    score      = 0

    # --- Extension ---
    if ext in RAW_EXT:
        score += 10
    elif ext in {".heic", ".heif"}:
        score += 8
    elif ext in {".mts", ".m2ts", ".3gp"}:
        score += 7
    elif ext in {".bmp"}:
        score -= 3
    elif ext in {".gif"}:
        score -= 4

    # --- Size (images) ---
    if ext in IMAGE_EXT:
        if size > 3_000_000:
            score += 6
        elif size > 1_000_000:
            score += 4
        elif size > 300_000:
            score += 2
        elif size > 80_000:
            score += 1
        elif size < 20_000:
            score -= 4
        elif size < 50_000:
            score -= 2

    # --- Size (video) ---
    if ext in VIDEO_EXT:
        if size > 50_000_000:
            score += 9
        elif size > 10_000_000:
            score += 7
        elif size > 2_000_000:
            score += 4
        elif size > 500_000:
            score += 2
        elif size < 200_000:
            score -= 3

    # --- EXIF + dimensions ---
    has_dt, has_gps, w, h = get_exif_info(path)
    if has_dt:
        score += 4
    if has_gps:
        score += 3
    if w and h:
        mp = (w * h) / 1_000_000
        if mp >= 4:
            score += 3
        elif mp >= 1:
            score += 1
        elif mp < 0.1:
            score -= 2

    # --- Filename patterns ---
    for pat in PERSONAL_FILENAME:
        if pat in name_lower:
            score += 2
    for pat in SYSTEM_FILENAME:
        if pat in name_lower:
            score -= 4

    return score


def tier(score: int) -> str:
    if score >= 6:
        return "high"
    if score >= 1:
        return "medium"
    return "low"


def dest_for(tier_name: str) -> Path:
    return {"high": HIGH_DIR, "medium": MED_DIR, "low": LOW_DIR}[tier_name]


def safe_copy(src: Path, dest_dir: Path) -> Path:
    dest = dest_dir / src.name
    if dest.exists():
        stem, suffix = src.stem, src.suffix
        i = 1
        while dest.exists():
            dest = dest_dir / f"{stem}_{i}{suffix}"
            i += 1
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    return dest


def fmt_size(n_bytes: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n_bytes < 1024:
            return f"{n_bytes:.1f} {unit}"
        n_bytes /= 1024
    return f"{n_bytes:.1f} TB"


def main():
    parser = argparse.ArgumentParser(description="Classify recovered media into high/medium/low.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Score and report counts without copying anything")
    parser.add_argument("--no-exif", action="store_true",
                        help="Skip EXIF/dimension checks (much faster, less accurate)")
    args = parser.parse_args()

    if args.no_exif:
        global PIL_OK
        PIL_OK = False

    recup_dirs = sorted(
        WORKING.glob(RECUP_GLOB),
        key=lambda p: int(p.name.split(".")[-1])
    )
    total_dirs = len(recup_dirs)
    print(f"Found {total_dirs} recup_dir directories.")
    if args.dry_run:
        print("[DRY RUN – no files will be copied]\n")

    counts = {"high": 0, "medium": 0, "low": 0}
    sizes  = {"high": 0, "medium": 0, "low": 0}
    errors = 0

    for i, rdir in enumerate(recup_dirs, 1):
        if i % 50 == 0 or i == total_dirs:
            print(f"  [{i}/{total_dirs}]  high={counts['high']}  med={counts['medium']}  low={counts['low']}", flush=True)

        for f in rdir.iterdir():
            if not f.is_file():
                continue
            if f.suffix.lower() not in MEDIA_EXT:
                continue
            try:
                s = score_file(f)
                t = tier(s)
                counts[t] += 1
                sizes[t]  += f.stat().st_size
                if not args.dry_run:
                    safe_copy(f, dest_for(t))
            except Exception as e:
                errors += 1
                if errors <= 10:
                    print(f"  WARN {f.name}: {e}", file=sys.stderr)

    print(f"\n{'='*50}")
    print(f"Results{'(DRY RUN)' if args.dry_run else ''}:")
    print(f"  HIGH   {counts['high']:>7,} files  {fmt_size(sizes['high'])}")
    print(f"  MEDIUM {counts['medium']:>7,} files  {fmt_size(sizes['medium'])}")
    print(f"  LOW    {counts['low']:>7,} files  {fmt_size(sizes['low'])}")
    print(f"  Errors {errors:>7,}")
    total_files = sum(counts.values())
    total_size  = sum(sizes.values())
    print(f"  TOTAL  {total_files:>7,} files  {fmt_size(total_size)}")
    if not args.dry_run:
        print(f"\nOutput:")
        print(f"  {HIGH_DIR}")
        print(f"  {MED_DIR}")
        print(f"  {LOW_DIR}")
        print(f"\nNext: run the dupe checker on sorted/high/ first:")
        print(f"  cd ~/working/photos")
        print(f"  .venv/bin/python3 media_dupe_checker.py ~/working/sorted/high/")


if __name__ == "__main__":
    main()
