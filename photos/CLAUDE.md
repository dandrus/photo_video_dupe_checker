# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the script

```bash
# Normal run (scans ~/working/photos/staging by default)
.venv/bin/python3 media_dupe_checker.py

# Preview without moving anything
.venv/bin/python3 media_dupe_checker.py --dry-run

# Scan a specific input directory
.venv/bin/python3 media_dupe_checker.py /path/to/input --dry-run

# Check organized/ for internal duplicates
.venv/bin/python3 media_dupe_checker.py --verify
```

## Architecture

Single-script tool (`media_dupe_checker.py`) that deduplicates and organizes photos/videos.

**Pipeline:**
1. Load persistent hash index from `organized/.index.json`; hash any unindexed files already in `organized/`
2. Recursively scan the input directory for media files (skips hidden files)
3. SHA-256 hash every staging file; classify as: new unique, staging dupe, or library dupe
4. Move staging dupes and library dupes → `dupes/`
5. For each unique file, extract a date, rename to `YYYY-MM-DD_HHMMSS_originalname.ext`, move → `organized/YYYY/MM/`
6. Save updated index; write run log to `logs/YYYY-MM-DD_HHMMSS.csv`

**Date extraction priority (images and video):**
1. `exiftool` — DateTimeOriginal, CreateDate, DateTime, TrackCreateDate, MediaCreateDate
2. `ffprobe` — creation_time / date tags
3. Fallback: file mtime

**External dependencies:** `exiftool` (system), `ffprobe` (system).

**Directory layout:**
- `staging/` — default input; may contain nested subdirectories
- `organized/` — output, structured as `YYYY/MM/YYYY-MM-DD_HHMMSS_name.ext`
- `organized/.index.json` — persistent hash→relative-path map for cross-run dedup
- `dupes/` — duplicates moved here (flat directory)
- `logs/` — one CSV per run: action, source, destination, date_source, date, existing_copy

The script refuses to scan `organized/` or `dupes/` as input to prevent re-processing output.
