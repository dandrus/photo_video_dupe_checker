# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Python environment

Scripts use a standard Python 3 environment. Install dependencies with:
```bash
pip install Pillow
```
External tools `exiftool` and `ffprobe` must be installed on your system for `media_dupe_checker.py`.

## Scripts

### link_recup_media.py
Hard-links all media files from `~/working/recup_dir.*` (PhotoRec recovery output) into a flat `~/working/recup_batch/` directory. Zero extra disk space since hard links require the same filesystem.

```bash
python3 link_recup_media.py
```

### classify_media.py
Scores and sorts media files from `~/working/recup_dir.*` into `~/working/sorted/high|medium|low/` based on likelihood of being a personal photo or video.

```bash
# Preview counts without copying
python3 classify_media.py --dry-run

# Run (copies files to sorted/)
python3 classify_media.py

# Skip EXIF/dimension checks (faster, less accurate)
python3 classify_media.py --no-exif
```

**Scoring summary:** RAW/HEIC extensions, large file size, EXIF DateTimeOriginal/GPS, camera-style filenames (IMG_, DSC_, etc.) all increase score. Small size, BMP/GIF, and system-style filenames (icon, logo, thumb, etc.) decrease it. Tier cutoffs: HIGH ≥ 6, MEDIUM 1–5, LOW ≤ 0.

## Overall pipeline

```
PhotoRec recovery → recup_dir.* directories
       ↓
link_recup_media.py  →  ~/working/recup_batch/  (flat, hard-linked)
       ↓
classify_media.py    →  ~/working/sorted/high|medium|low/
       ↓
media_dupe_checker.py (in photos/)  →  organized/YYYY/MM/
```

After classify_media.py, the recommended next step is deduplication with `media_dupe_checker.py`. See `photos/CLAUDE.md` for its usage.

## Dependencies

- `Pillow` — optional; enables EXIF and dimension scoring in `classify_media.py`. If missing, those checks are skipped automatically.
- `exiftool` (system) and `ffprobe` (system) — used by `media_dupe_checker.py` for date extraction.
