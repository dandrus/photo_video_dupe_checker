#!/usr/bin/env python3
"""
Deduplicate and organize photos/videos.
- Duplicates (by SHA-256) → dupes/
- Unique files → organized/YYYY/MM/YYYY-MM-DD_HHMMSS_originalname.ext
- Persistent hash index of organized/ enables cross-run deduplication
- Run logs written to logs/YYYY-MM-DD_HHMMSS.csv
"""

import argparse
import csv
import hashlib
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).parent
DUPES_DIR = BASE_DIR / "dupes"
ORGANIZED_DIR = BASE_DIR / "organized"
LOGS_DIR = BASE_DIR / "logs"
INDEX_FILE = ORGANIZED_DIR / ".index.json"

MEDIA_EXTENSIONS = {
    ".jpg", ".jpeg", ".jfif", ".png", ".gif", ".heic", ".heif", ".tiff", ".tif",
    ".bmp", ".webp", ".raw", ".cr2", ".nef", ".arw", ".dng",
    ".mp4", ".mov", ".avi", ".mkv", ".m4v", ".3gp", ".3g2", ".wmv", ".flv", ".mts", ".m2ts",
    ".mpg", ".mpeg", ".lrv",
}


def is_media_file(path: Path) -> bool:
    if path.name.startswith("."):
        return False
    return path.suffix.lower() in MEDIA_EXTENSIONS


def sha256(path: Path, chunk=1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk_data := f.read(chunk):
            h.update(chunk_data)
    return h.hexdigest()


def get_date_exiftool(path: Path) -> datetime | None:
    try:
        result = subprocess.run(
            ["exiftool", "-DateTimeOriginal", "-CreateDate", "-DateTime",
             "-TrackCreateDate", "-MediaCreateDate",
             "-s3", "-d", "%Y:%m:%d %H:%M:%S", str(path)],
            capture_output=True, text=True, timeout=30
        )
        for line in result.stdout.strip().splitlines():
            val = line.strip()
            if val and val != "0000:00:00 00:00:00":
                try:
                    return datetime.strptime(val, "%Y:%m:%d %H:%M:%S")
                except ValueError:
                    continue
    except Exception:
        pass
    return None


def get_date_ffprobe(path: Path) -> datetime | None:
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", str(path)],
            capture_output=True, text=True, timeout=30
        )
        data = json.loads(result.stdout)
        tags = data.get("format", {}).get("tags", {})
        for key in ("creation_time", "date", "com.apple.quicktime.creationdate"):
            val = tags.get(key)
            if val:
                for fmt in ("%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d", "%Y:%m:%d %H:%M:%S"):
                    try:
                        return datetime.strptime(val[:26], fmt).replace(tzinfo=timezone.utc)
                    except ValueError:
                        continue
    except Exception:
        pass
    return None


def get_file_date(path: Path) -> tuple[datetime, str]:
    dt = get_date_exiftool(path)
    if dt:
        return dt, "exiftool"
    dt = get_date_ffprobe(path)
    if dt:
        return dt, "ffprobe"
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc), "mtime"


def make_dest_name(dt: datetime, original: Path) -> str:
    return f"{dt.strftime('%Y-%m-%d_%H%M%S')}_{original.name}"


def safe_move(src: Path, dest_dir: Path, dest_name: str, dry_run: bool) -> Path:
    dest = dest_dir / dest_name
    if dest.exists():
        stem, suffix = Path(dest_name).stem, Path(dest_name).suffix
        i = 1
        while dest.exists():
            dest = dest_dir / f"{stem}_{i}{suffix}"
            i += 1
    if not dry_run:
        dest_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))
    return dest


def load_index() -> dict[str, str]:
    if INDEX_FILE.exists():
        try:
            return json.loads(INDEX_FILE.read_text())
        except Exception:
            pass
    return {}


def save_index(index: dict[str, str]) -> None:
    ORGANIZED_DIR.mkdir(parents=True, exist_ok=True)
    INDEX_FILE.write_text(json.dumps(index, indent=2))


def build_index(index: dict[str, str], dry_run: bool) -> dict[str, str]:
    """Hash any organized/ files not yet in the index and update it."""
    if not ORGANIZED_DIR.exists():
        return index
    known_paths = set(index.values())
    new_count = 0
    for path in ORGANIZED_DIR.rglob("*"):
        if not path.is_file() or not is_media_file(path):
            continue
        rel = str(path.relative_to(ORGANIZED_DIR))
        if rel not in known_paths:
            print(f"  Indexing new: {rel}")
            index[sha256(path)] = rel
            new_count += 1
    if new_count and not dry_run:
        save_index(index)
    return index


def verify_organized() -> None:
    """Find and report duplicates within organized/."""
    print(f"Verifying: {ORGANIZED_DIR}\n")
    hash_map: dict[str, list[Path]] = {}
    for path in ORGANIZED_DIR.rglob("*"):
        if path.is_file() and is_media_file(path):
            print(f"  Hashing: {path.relative_to(ORGANIZED_DIR)}")
            hash_map.setdefault(sha256(path), []).append(path)

    dupes_found = False
    for paths in hash_map.values():
        if len(paths) > 1:
            dupes_found = True
            print("\nDUPLICATE GROUP:")
            for p in sorted(paths):
                print(f"  {p.relative_to(ORGANIZED_DIR)}")
    print("\nNo duplicates found in organized/." if not dupes_found else "")


def write_log(log_rows: list[dict], dry_run: bool) -> None:
    if dry_run or not log_rows:
        return
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    run_ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    log_path = LOGS_DIR / f"{run_ts}.csv"
    with open(log_path, "w", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["action", "source", "destination", "date_source", "date", "existing_copy"]
        )
        writer.writeheader()
        writer.writerows(log_rows)
    print(f"Log written: {log_path}")


def main():
    parser = argparse.ArgumentParser(description="Deduplicate and organize photos/videos.")
    parser.add_argument(
        "staging", nargs="?", default=str(BASE_DIR / "staging"),
        help="Input directory to scan (default: ~/working/photos/staging)"
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="Show what would happen without moving any files")
    parser.add_argument("--verify", action="store_true",
                        help="Check organized/ for internal duplicates and exit")
    args = parser.parse_args()

    if args.verify:
        verify_organized()
        return

    staging = Path(args.staging).resolve()
    dry_run = args.dry_run

    for protected in (DUPES_DIR, ORGANIZED_DIR):
        if staging == protected or protected in staging.parents:
            print(f"Error: refusing to scan output directory {protected}")
            return

    if dry_run:
        print("[DRY RUN — no files will be moved]\n")
    print(f"Scanning: {staging}\n")

    # Load persistent index and catch up any unindexed organized/ files
    print("Loading organized/ index...")
    index = build_index(load_index(), dry_run)
    print(f"  {len(index)} file(s) already in library.\n")

    # Collect and hash staging files
    media_files = [p for p in staging.rglob("*") if p.is_file() and is_media_file(p)]
    print(f"Found {len(media_files)} media file(s) in staging.\n")

    hash_map: dict[str, list[Path]] = {}
    for path in media_files:
        print(f"Hashing: {path.relative_to(staging)}")
        hash_map.setdefault(sha256(path), []).append(path)

    # Classify each hash group
    library_dupes: list[tuple[Path, str]] = []  # (path, existing organized/ rel path)
    staging_unique: dict[str, Path] = {}         # hash -> canonical path to keep
    staging_dupes: list[Path] = []

    for h, paths in hash_map.items():
        paths.sort()
        if h in index:
            library_dupes.extend((p, index[h]) for p in paths)
        else:
            staging_unique[h] = paths[0]
            staging_dupes.extend(paths[1:])

    print(f"\nNew unique:                {len(staging_unique)}")
    print(f"Duplicates within staging: {len(staging_dupes)}")
    print(f"Duplicates of library:     {len(library_dupes)}\n")

    log_rows: list[dict] = []

    def record(action, src, dest, date_source="", date="", existing_copy=""):
        log_rows.append({
            "action": action, "source": str(src), "destination": str(dest),
            "date_source": date_source, "date": date, "existing_copy": existing_copy,
        })

    # Move staging-internal dupes
    if staging_dupes:
        print("--- Staging duplicates ---")
        for p in staging_dupes:
            dest = safe_move(p, DUPES_DIR, p.name, dry_run)
            print(f"  {'[DRY RUN]' if dry_run else 'DUPE':10s} {p.name} → dupes/")
            record("dupe_staging", p, dest)

    # Move library dupes
    if library_dupes:
        print("\n--- Library duplicates (already in organized/) ---")
        for p, existing_rel in library_dupes:
            dest = safe_move(p, DUPES_DIR, p.name, dry_run)
            print(f"  {'[DRY RUN]' if dry_run else 'DUPE':10s} {p.name} → dupes/  (matches {existing_rel})")
            record("dupe_library", p, dest, existing_copy=existing_rel)

    if not staging_dupes and not library_dupes:
        print("No duplicates found.")

    # Organize unique files
    print("\n--- Organizing unique files ---")
    for h, p in staging_unique.items():
        dt, date_source = get_file_date(p)
        dest_name = make_dest_name(dt, p)
        dest_dir = ORGANIZED_DIR / f"{dt.year:04d}" / f"{dt.month:02d}"
        dest = safe_move(p, dest_dir, dest_name, dry_run)
        print(f"  {'[DRY RUN]' if dry_run else 'MOVED':10s} [{date_source:8s}] {p.name} → organized/{dt.year:04d}/{dt.month:02d}/{dest_name}")
        record("organized", p, dest, date_source=date_source, date=str(dt.date()))
        if not dry_run:
            index[h] = str(dest.relative_to(ORGANIZED_DIR))

    if not dry_run:
        save_index(index)

    write_log(log_rows, dry_run)
    print("\nDone.")


if __name__ == "__main__":
    main()
