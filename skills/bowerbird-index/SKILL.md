---
name: bowerbird-index
description: "Bowerbird index: the skills the plugin generated and how to open them."
---

# Bowerbird — index

This plugin turns your **YouTube liked videos** (or any saved YouTube list)
into generated Hermes skills, incrementally, from saved-item DATA only.

## The three tools

| Tool | Use it for |
|---|---|
| `bowerbird_import` | Run the pipeline: `items` (inline array) or `path` inside `import_dir` inside `import_dir` (Takeout `Liked videos.csv`, Activity JSON, or `saved_items.json`). No args = read `import_dir/saved_items.json`. |
| `bowerbird_status` | Read-only state: last run, ledger counts, generated + registered skills, pending review items. |
| `bowerbird_review` | Read-only, item by item: text head, category, two-track assessment, the generated skill. Read before registering. |

## How generated skills are named

Each generated skill is registered namespaced as `bowerbird:<name>` and is
listed by `bowerbird_status` / `bowerbird_review`. Load one with:

```
skill_view("bowerbird:<name>")
```

Registration is off by default (`register_generated_skills: false`): the files
are written and reviewable first. A plugin reload re-registers everything
generated before it from the plugin registry.

## Where things live

- Imported item set, ledger, generated skills, assessment output:
  `<hermes home>/plugin-data/bowerbird/`
- Settings (Desktop → Plugins → bowerbird): `import_dir`, `enrich`
  (`llm` | `rules`), `llm_max_items`, `generate_limit`,
  `register_generated_skills`.

## Input schema reminder

```json
[{"id": "dQw4w9WgXcQ", "title": "Video title", "channel": "Channel",
  "description": "…", "tags": ["automation"], "liked_at": "2026-11-01T09:00:00Z",
  "kind": "liked"}]
```

Takeout's `Liked videos.csv` (`Video Id,Time Added`) works as `path` too,
but carries ids only — no titles.
