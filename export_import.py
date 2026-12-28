"""export_import.py — the input layer for Bowerbird.

The plugin is data-in: it never talks to YouTube and never reads a browser
profile. Items arrive one of two ways:

  * ``items`` — an inline array the AGENT collected through the host's own
    browser tool (the host owns that consent and its own session), in the
    normalized ``saved_items`` schema;
  * ``path`` — a file INSIDE the owner-selected ``import_dir``
    directory (the plugin setting; a path outside it —
    symlinks resolved — is refused by load_file) Four shapes are understood:
      - a normalized ``saved_items.json`` array (the documented schema);
      - a Google Takeout playlist CSV (``Liked videos.csv`` — two columns
        ``Video Id,Time Added``; the Data Portability spelling
        ``Video ID,Playlist Video Creation Timestamp`` also parses);
      - YouTube Activity JSON from Takeout (entries with ``title`` and
        ``titleUrl``, optional ``subtitles`` channel + ``time``);
      - a plain text file with one YouTube URL per line.

Nothing is guessed silently: a file that yields no usable items raises
ImportValidationError, and every item is validated before it enters the
pipeline.

Normalized saved_items schema (one object per video):

    {
      "id": "dQw4w9WgXcQ",          # required, the YouTube video id
      "title": "Video title",        # optional but recommended
      "channel": "Channel name",     # optional
      "description": "…",            # optional
      "tags": ["automation"],        # optional, list of strings
      "url": "https://…",            # optional, derived from id when absent
      "published_at": "2026-…",      # optional
      "liked_at": "2026-…",          # optional (Takeout "Time Added")
      "kind": "liked" | "watch-later" | "playlist" | "watched"
    }
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

VIDEO_ID_RE = re.compile(r"(?:v=|youtu\.be/|/shorts/|/embed/)([A-Za-z0-9_-]{6,40})")
URL_RE = re.compile(r"https?://\S*youtu[^\s\"'<>]+", re.I)
KINDS = ("liked", "watch-later", "playlist", "watched")


class ImportValidationError(ValueError):
    """A saved-items input is not a usable YouTube saved-items payload."""


def _require_str(item: dict, field: str, idx: int, required: bool = False) -> str:
    value = item.get(field)
    if value is None:
        if required:
            raise ImportValidationError(
                f"items[{idx}].{field} must be a non-empty string")
        return ""
    if not isinstance(value, str):
        raise ImportValidationError(
            f"items[{idx}].{field} must be a string, got {type(value).__name__}")
    if required and not value.strip():
        raise ImportValidationError(
            f"items[{idx}].{field} must be a non-empty string")
    return value


def normalize_item(idx: int, item) -> dict:
    """Validate one saved item and return its normalized copy."""
    if not isinstance(item, dict):
        raise ImportValidationError(
            f"items[{idx}] must be an object, got {type(item).__name__}")
    raw_id = item.get("id")
    if isinstance(raw_id, int) and not isinstance(raw_id, bool):
        raw_id = str(raw_id)
    if not isinstance(raw_id, str) or not raw_id.strip():
        raise ImportValidationError(
            f"items[{idx}].id must be a non-empty string (the video id)")
    video_id = raw_id.strip()
    title = _require_str(item, "title", idx).strip()
    channel = _require_str(item, "channel", idx).strip()
    description = _require_str(item, "description", idx).strip()
    if not title and not description:
        raise ImportValidationError(
            f"items[{idx}] needs a title or a description so the skill has a name")
    tags = item.get("tags") or []
    if not isinstance(tags, list) or any(not isinstance(t, str) for t in tags):
        raise ImportValidationError(
            f"items[{idx}].tags must be an array of strings")
    url = _require_str(item, "url", idx).strip()
    kind = (item.get("kind") or "liked")
    if not isinstance(kind, str) or kind.strip() not in KINDS:
        raise ImportValidationError(
            f"items[{idx}].kind must be one of {', '.join(KINDS)}")
    return {
        "id": video_id,
        "title": title,
        "channel": channel,
        "description": description,
        "tags": [t.strip() for t in tags if t.strip()],
        "url": url or f"https://www.youtube.com/watch?v={video_id}",
        "published_at": str(item.get("published_at") or "") or None,
        "liked_at": str(item.get("liked_at") or item.get("added_at")
                        or item.get("created_at") or "") or None,
        "kind": kind.strip(),
    }


def _video_id_from_url(url: str) -> str:
    m = VIDEO_ID_RE.search(url or "")
    return m.group(1) if m else ""


# ── the Takeout playlist CSV adapter (Liked videos.csv) ──────────────────────

def _parse_csv(text: str, filename: str) -> list:
    kind = "liked" if "liked" in filename.lower() else "playlist"
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        raise ImportValidationError("the CSV file is empty")
    try:
        dialect = csv.Sniffer().sniff(lines[0][:200], delimiters=",;\t")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","
    rows = list(csv.reader(lines, delimiter=delimiter))

    def _cell(row, *candidates):
        """Index of the first header cell containing any candidate."""
        for i, cell in enumerate(row):
            low = cell.strip().lower()
            for cand in candidates:
                if cand in low:
                    return i
        return None

    header = [c.strip().lower() for c in rows[0]]
    id_col = _cell(header, "video id", "video id", "videoid", "video")
    if id_col is None:
        # no header: accept a first column of plausible video ids
        if all(len(r) >= 1 and re.fullmatch(r"[A-Za-z0-9_-]{6,40}", r[0].strip())
               for r in rows):
            id_col, body = 0, rows
        else:
            raise ImportValidationError(
                "unrecognized CSV: no Video Id column in the header row")
    else:
        body = rows[1:]
    time_col = _cell(header, "time", "timestamp", "added", "date")

    items = []
    for idx, row in enumerate(body):
        if not row or id_col >= len(row):
            continue
        vid = row[id_col].strip()
        if not vid:
            continue
        entry = {"id": vid, "title": vid, "kind": kind}
        if time_col is not None and time_col < len(row) and row[time_col].strip():
            entry["liked_at"] = row[time_col].strip()
        items.append(normalize_item(idx, entry))
    if not items:
        raise ImportValidationError("no video ids found in the CSV")
    return items


# ── the YouTube Activity JSON adapter (Takeout takeout-YYYYMMDD/…) ────────────

def _is_activity_entry(entry: dict) -> bool:
    return ("titleUrl" in entry or "subtitles" in entry) and "id" not in entry


def _from_activity(entry: dict, idx: int) -> dict:
    title_url = entry.get("titleUrl") or entry.get("url") or ""
    vid = _video_id_from_url(str(title_url))
    if not vid:
        raise ImportValidationError(
            f"activity entry[{idx}] has no YouTube video URL (titleUrl)")
    subs = entry.get("subtitles")
    channel = ""
    if isinstance(subs, list) and subs and isinstance(subs[0], dict):
        channel = str(subs[0].get("name") or "")
    return normalize_item(idx, {
        "id": vid,
        "title": str(entry.get("title") or vid),
        "channel": channel,
        "url": str(title_url),
        "liked_at": entry.get("time"),
        # a watch-history / Activity entry is something WATCHED, not liked
        "kind": "watched",
    })


def _parse_json(data) -> list:
    if isinstance(data, dict):
        for key in ("items", "likes", "liked_videos", "videos", "saved_items"):
            value = data.get(key)
            if isinstance(value, list):
                return _from_entries(value)
        if _is_activity_entry(data):
            return [_from_activity(data, 0)]
        raise ImportValidationError(
            "JSON object has no items/likes/liked_videos/videos array")
    if isinstance(data, list):
        return _from_entries(data)
    raise ImportValidationError(
        f"expected a JSON array of saved items, got {type(data).__name__}")


def _from_entries(entries: list) -> list:
    items = []
    for idx, entry in enumerate(entries):
        if isinstance(entry, dict) and _is_activity_entry(entry):
            items.append(_from_activity(entry, idx))
        else:
            items.append(normalize_item(idx, entry))
    return items


def _parse_text_urls(text: str) -> list:
    urls = URL_RE.findall(text)
    items = []
    seen = set()
    for url in urls:
        vid = _video_id_from_url(url)
        if not vid or vid in seen:
            continue
        seen.add(vid)
        items.append(normalize_item(len(items), {
            "id": vid, "title": vid, "url": url, "kind": "liked"}))
    if not items:
        raise ImportValidationError("no YouTube video URLs found in the file")
    return items


def resolve_import_path(path, import_dir, check_read=None) -> Path:
    """Admit ONE file import (the path guard).

    The owner-selected directory — the ``import_dir`` plugin setting, which
    only the user edits in the plugin settings (a tool call can never set
    it) — is the boundary. The path must resolve INSIDE it: a relative path
    is taken inside the directory, every symlink is followed
    (``resolve(strict=True)``) and the resolved location is compared against
    the resolved directory, so ``..`` and a symlink pointing out both fail.
    With no directory configured, file imports are refused outright (inline
    ``items`` need no folder).

    ``check_read`` is the host's own read guard (Hermes' file-read
    protection via ``ctx.policy.check_read``: credential stores, ``.env``
    files, ...). Any non-empty answer refuses the read. ``None`` = the host
    exposes no policy facade (older Hermes / unit stubs).
    """
    raw_dir = str(import_dir or "").strip()
    if not raw_dir:
        raise ImportValidationError(
            "file imports need the owner-selected import_dir setting: set "
            "it in the plugin settings (Plugins -> this plugin -> "
            "import_dir), then pass a path inside it — or pass inline items")
    root = Path(raw_dir).expanduser()
    try:
        root_real = root.resolve(strict=True)
    except OSError as exc:
        raise ImportValidationError(
            f"import_dir is not readable: {root} ({exc})") from exc
    if not root_real.is_dir():
        raise ImportValidationError(
            f"import_dir is not a directory: {root_real}")
    candidate = Path(str(path)).expanduser()
    if not candidate.is_absolute():
        candidate = root_real / candidate
    try:
        real = candidate.resolve(strict=True)
    except OSError as exc:
        raise ImportValidationError(
            f"import file not found: {candidate} ({exc})") from exc
    if real == root_real or not real.is_relative_to(root_real):
        raise ImportValidationError(
            f"import file is outside the owner-selected import_dir "
            f"({root_real}): {path}")
    if check_read is not None:
        blocked = check_read(str(real))
        if blocked:
            raise ImportValidationError(
                f"import file refused by Hermes file-read protection: "
                f"{blocked}")
    return real


def load_file(path, import_dir=None, check_read=None) -> list:
    """Load + validate any supported YouTube saved-items file."""
    file_path = resolve_import_path(path, import_dir, check_read)
    try:
        text = file_path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportValidationError(
            f"import file {file_path} is not UTF-8 text: {exc}") from exc
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        return _parse_csv(text, file_path.name)
    if suffix == ".json":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ImportValidationError(
                f"import file {file_path} is not valid JSON: {exc}") from exc
        return _parse_json(data)
    # anything else: try JSON, then one-URL-per-line
    try:
        return _parse_json(json.loads(text))
    except json.JSONDecodeError:
        return _parse_text_urls(text)


def load(path=None, items=None, import_dir=None, check_read=None) -> list:
    """Exactly one of path/items (path wins); a validated saved-items list.

    File imports are limited to the owner-selected ``import_dir`` (see
    :func:`resolve_import_path`); inline ``items`` need no folder.
    """
    if path:
        return load_file(path, import_dir=import_dir, check_read=check_read)
    if items is not None:
        if not isinstance(items, list):
            raise ImportValidationError(
                f"expected a JSON array of saved items, got "
                f"{type(items).__name__}")
        return [normalize_item(idx, it) for idx, it in enumerate(items)]
    raise ImportValidationError(
        "bowerbird_import needs a saved-items file (path) or an inline "
        "array (items)")
