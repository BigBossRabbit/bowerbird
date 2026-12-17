#!/usr/bin/env python3
"""map_items_to_repos.py — map normalized YouTube saved items into the
shared pipeline's ``mapped_items.json`` schema, so the categorize / assess /
generate / ledger stages run unchanged.

Schema mapping (per saved video):

  name             <- slug of the video title (fallback: youtube-<id>)
  description      <- title + (description) + channel context
  topics           <- the item's tags + hashtags found in title/description
  html_url         <- the watch URL (derived from the id when absent)
  owner            <- {login: <channel>}
  stargazers_count <- 0 (YouTube does not expose a like count here)
  _saved_id        <- the stable video id (ledger + review identity)
  _saved_at        <- liked_at / added date when present
  _kind            <- liked | watch-later | playlist

Reads <data-dir>/saved_items.json, writes <data-dir>/mapped_items.json
(default data dir: the repo's data/; see the paths module — the plugin layer
maps into its plugin-data dir).
"""
import argparse
import json
import re
import sys
from pathlib import Path

# The data-dir seam. Flat sibling import, standalone-style.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bowerbird_paths import resolve_data_dir, add_data_dir_arg

HASHTAG_RE = re.compile(r"#([A-Za-z0-9_]+)")
PLATFORM = "youtube"


def slugify(text, fallback="item"):
    """Turn arbitrary text into a safe slug."""
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text or "").strip("-").lower()
    return s[:80] or fallback


def map_item(it):
    """Map ONE normalized saved item into the shared item schema."""
    vid = str(it.get("id") or "")
    title = re.sub(r"\s+", " ", (it.get("title") or "")).strip()
    channel = (it.get("channel") or "").strip()
    desc = re.sub(r"\s+", " ", (it.get("description") or "")).strip()
    haystack = f"{title} {desc}"

    name = slugify(title, f"youtube-{vid}")
    body = title or desc or f"YouTube video {vid}"
    description = body
    if desc and desc != title:
        description = f"{body} — {desc}" if body else desc
    description = description[:1000]

    topics = [str(t).strip().lower()[:40]
              for t in (it.get("tags") or []) if str(t).strip()]
    topics += sorted({h.lower() for h in HASHTAG_RE.findall(haystack)})
    topics = list(dict.fromkeys(topics))[:12]

    url = it.get("url") or f"https://www.youtube.com/watch?v={vid}"
    return {
        "id": f"{PLATFORM}:{vid}",
        "name": name,
        "description": description,
        "language": None,
        "topics": topics,
        "html_url": url,
        "owner": {"login": channel or "unknown"},
        "stargazers_count": 0,
        "_saved_id": vid,
        "_saved_at": it.get("liked_at") or it.get("published_at"),
        "_kind": it.get("kind") or "liked",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="map_items_to_repos",
        description="Map saved_items.json into the mapped_items.json schema.")
    add_data_dir_arg(parser)
    args = parser.parse_args(argv)

    input_file = resolve_data_dir(args.data_dir) / "saved_items.json"
    output_file = resolve_data_dir(args.data_dir) / "mapped_items.json"

    if not input_file.exists():
        sys.exit(f"ERROR: {input_file} not found.")
    with open(input_file, encoding="utf-8") as f:
        items = json.load(f)

    mapped = [map_item(it) for it in items]
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(mapped, f, indent=2, ensure_ascii=False)

    print(f"[map_items_to_repos] Mapped {len(mapped)} saved items -> "
          f"{output_file}")
    print(f"[map_items_to_repos] (target schema: mapped_items.json, "
          f"{len(mapped)} items)")


if __name__ == "__main__":
    main()
