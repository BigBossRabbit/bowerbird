---
name: bowerbird
description: "Turn your YouTube liked videos into reusable Hermes skills."
version: 1.0.0
author: "BigBossRabbit"
platforms: [darwin, linux, windows]
license: MIT
tags: [youtube, likes, bookmarks, skills, automation, export]
---

# Bowerbird

Turn the videos you liked (or saved to a playlist) on YouTube into reusable
Hermes AI skills — no Google API key, no OAuth client, no browser automation
in the plugin.

**Data-in.** The plugin takes saved-item DATA: an inline `items` array the
agent collected with Hermes's own browser tool, or a file you point it at —
a Google Takeout `Liked videos.csv`, YouTube Activity JSON, or a
`saved_items.json` array. The plugin never touches YouTube, a browser profile
or a cookie store.

## When to Use

- You want your liked YouTube videos turned into runnable Hermes skills.
- You need a refreshed skill library from new likes on a schedule.
- You want a local pipeline that never asks you to wire up the YouTube API.

## What it does

1. **Import** — `bowerbird_import` loads the saved items (file or inline).
2. **Map** — each item becomes a skill identity (name, description, topics).
3. **Categorize** — weighted keyword matching into the fixed domain set
   (15 domains: AI & ML, Bitcoin & Lightning Network, Privacy & Security, Finance & Trading, Development Tools, Social Media, Health & Wellness, Travel & Exploration, Voice & Audio, Video & Streaming, Education & Learning, Gaming & Entertainment, Food & Cooking, Home & DIY, Creative & Design).
4. **Assess** — two tracks: worth integrating into your own makeup, and
   business-opportunity value.
5. **Generate** — Jinja2 renders `SKILL.md` files; registration is opt-in
   (`register_generated_skills`).

Everything is incremental: a persistent seen-ledger means a video you already
processed is never processed again.

## Input shapes

Normalized item schema (`saved_items.json` or inline `items`):

```json
{
  "id": "dQw4w9WgXcQ",
  "title": "Video title",
  "channel": "Channel name",
  "description": "…",
  "tags": ["automation"],
  "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
  "liked_at": "2026-11-01T09:00:00Z",
  "kind": "liked"
}
```

Accepted files when you pass `path`:

- **Takeout playlist CSV** — `Liked videos.csv` (`Video Id,Time Added`), or
  the Data Portability spelling (`Video ID,Playlist Video Creation Timestamp`).
  Ids + timestamps only.
- **YouTube Activity JSON** — Takeout "My Activity" entries with `title` and
  `titleUrl` (optional `subtitles` channel, `time`).
- **saved_items.json** — the normalized array above (or an object with an
  `items` / `likes` / `liked_videos` / `videos` array).
- **Plain text** — one YouTube URL per line.

## Prerequisites

- Python 3.11+ and `jinja2` (installed by Hermes for the plugin path:
  `pip install -r requirements.txt` for the standalone path).
- No Google account connection, no API key, no OAuth client.

## How to Run

Install the plugin and ask the agent to refresh your skill library from your
YouTube likes — it calls `bowerbird_import`. Or, from the repo (standalone
engine, no Hermes):

```bash
cat > ./data/saved_items.json <<'JSON'
[{"id": "dQw4w9WgXcQ", "title": "Example video", "channel": "Example"}]
JSON
python3 scripts/map_items_to_repos.py --data-dir ./data
python3 scripts/categorize_repos.py ./data/new_items.json ./data/categorized_items.json
python3 scripts/assess_repos.py ./data/new_items.json ./data/opportunities.json
python3 scripts/generate_skills.py ./data/categorized_items.json ./generated_skills --template plugin_skill.md.j2
```

## Security Notes

- **No network calls of its own** — no HTTP client in the plugin, no
  telemetry. Optional LLM enrichment goes through the Hermes host (`ctx.llm`)
  with host-owned credentials; `enrich: rules` disables it.
- **Reads only a file inside the owner-selected `import_dir`** (a path
  outside it, symlinks followed, is refused; Hermes' file-read protections
  apply; inline `items` need no folder).
- **No stored credentials.**
- **Nothing is uploaded** (except the optional LLM enrichment).
- All runtime data lives under `plugin-data/bowerbird/`; nothing personal is
  committed.

## Troubleshooting

- **"import_not_found"** → the `path` you passed does not exist.
- **"import_invalid"** → the file is not one of the accepted shapes (a CSV
  with no Video Id column, an empty CSV, an item with no `id`/title).
- **0 new items** → the seen-ledger already has every item; nothing was
  reprocessed.
- **Skills not loadable** → `register_generated_skills` is off by default;
  read `bowerbird_review` first, then turn it on.

## Pitfalls

- A Takeout `Liked videos.csv` has **no titles or channels** — only ids and
  timestamps. Use the Activity JSON or inline items when you want real skill
  names and topics.
- The ledger keys on the video id, so re-exporting the same list is safe.
- Skills are only as fresh as your last export.

