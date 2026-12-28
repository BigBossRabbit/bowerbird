![Bowerbird banner](assets/bowerbird-banner.svg)

# Bowerbird

**Bowerbird — harvest what you liked on YouTube.**
Turns your **YouTube liked videos** (and any saved playlist list) into
reusable, ready-to-load Hermes skills — locally, with no Google account
connection, no OAuth client and no paid API.

**Bowerbird** is a standalone plugin: it takes saved-item **data** (a Google Takeout playlist CSV (`Liked videos.csv`), YouTube Activity JSON, a `saved_items.json` array, or inline items collected by the agent's own browser tool),
maps each item into a skill identity, categorizes it into 15 domains, runs a
two-track assessment, and generates ready-to-load skills.

```
liked videos in → map → categorize → two-track assess → generate →
bowerbird_review → skill_view("bowerbird:<name>")
```

---

## What it does

| Tool | What it does |
|---|---|
| `bowerbird_import` | **The pipeline** (the one way in): takes the saved items as DATA — inline `items` or a `path` to a Takeout CSV / Activity JSON / saved_items JSON file — and maps, categorizes, assesses and generates skills, incrementally (a persistent seen-ledger). |
| `bowerbird_status` | Read-only: last run, ledger counts, generated/registered skills, assessment + LLM-enrichment state, pending review items. |
| `bowerbird_review` | Read-only, item by item: the title/caption text, category, both assessment tracks, the generated skill. Everything LLM-shaped lands here for the human — never silently in the ledger. |

### Getting your liked videos out of YouTube (no API key)

1. Go to [takeout.google.com](https://takeout.google.com) → **Deselect all**
   → tick **YouTube and YouTube Music** → *All YouTube data included* is not
   needed: keep **playlists** (that folder holds `Liked videos.csv`).
2. Format **CSV**, create the export and download the archive.
3. Unzip it and point the plugin at
   `Takeout/YouTube and YouTube Music/playlists/Liked videos.csv`
   (`Video Id,Time Added` — ids and timestamps; no titles).
4. For titles, save the **Activity → JSON** export instead (entries carry
   `title`, `titleUrl`, `subtitles`), or collect items inline with Hermes's
   own browser tool and pass them as `items`.

A Takeout CSV is ids + timestamps only. The skill's identity and category
are then derived from those ids; feed the Activity JSON or inline items
(titles, channels) when you want real names and topics.

### The settings (Desktop → Plugins → bowerbird)

| Setting | Default | Meaning |
|---|---|---|
| `import_dir` | `""` | **Owner-selected directory for all file imports.** A `path` passed to bowerbird_import must resolve inside it with symlinks followed (plus Hermes' file-read protections); a call with neither `path` nor `items` reads `saved_items.json` when present, else the source's default filename (`Liked videos.csv` / `watch-history.json`; `saved_posts.json`; `user_data_tiktok.json`). Requires Hermes >= 1.1.0 (file-read protection). Empty = file imports refused; inline `items` still work. |
| `enrich` | `llm` | `llm` = map/categorize/assess run through the host LLM (`ctx.llm` — your active provider and model, **host-owned credentials, zero keys in this plugin**) with the deterministic rules engine as the bit-for-bit fallback; `rules` = zero LLM calls. |
| `llm_max_items` | `50` | Per-run cap on items sent for LLM enrichment (a token-spend guard). `0` disables. |
| `generate_limit` | `5` | Max skills per category per run. `0` = assess-only. A call may lower it, never raise it. |
| `register_generated_skills` | `false` | Register generated skills (`bowerbird:<name>`, loaded with `skill_view`). Off by default — review first, then turn it on; the reviewed skills register at the next plugin load. |

The settings are **the user's**: a tool call cannot change them
(`runtime.setting()` reads the plugin config only). Per call, the entire
argument surface is `path` / `items` (data), `generate_limit` (may only
lower the setting) and `dry_run` on the import tool; read-only filters on
review.

### Review, then register

`register_generated_skills` defaults to **false**: a run writes the skill
files, lists every one in `bowerbird_review` with its source item, and
stops there. Turn the setting on and the reviewed skills register at the
next plugin load — namespaced (`bowerbird:<name>`), loadable with
`skill_view` — and every skill generated while the setting stays on
registers at the end of its run. The CURRENT setting is the only gate on
the reload scan: while it is off, a reload registers NOTHING; switch it
back on and every reviewed skill in the registry registers again.

### The LLM layer (`ctx.llm`), and when there is no LLM

The rules engine (regex mapping, weighted-keyword categorizing, a two-track
assessor, Jinja2 generation) always runs. `ctx.llm` is an optional
**enrichment layer** over it: map (curated skill identity), categorize (the
LLM classifies what the keyword engine left `uncategorized`; a confident
disagreement is recorded as `llm_override` in `bowerbird_review`, never
applied), assess (keyword hits are the floor; LLM-derived Track-B hits land
in review only). Generate is never LLM. Zero override arguments are ever
passed; `task=` is only this plugin's own registered auxiliary task
(`bowerbird_enricher`). Every failure maps to the rules fallback — never a failure,
never a hang.

---

## What this plugin does on your machine (R13 disclosures)

> **In one sentence: the plugin takes saved-item data and never talks to
> YouTube.**
>
> - **Network calls:** **none of its own.** No HTTP client in this plugin
>   opens a socket — not to YouTube, not to Google, not to any other site.
>   No telemetry, no usage reporting. The only network traffic it can cause
>   is the **optional LLM enrichment** (`enrich: llm`, the default), sent
>   through the **Hermes host** (`ctx.llm`) to your active provider and
>   model with host-owned credentials — the plugin never sees or stores a
>   key. Per stage, in batches of 10, up to `llm_max_items` items
>   (default 50):
>
>   - **map** — each item's `{id, text}`, where text is the item's mapped
>     description (title + description + channel context, capped at 600
>     characters). This is the only stage a dry run runs.
>   - **categorize** — `{id, name, description (400-char cap), topics}`.
>   - **assess** — `{id, name, description (400-char cap), topics}`.
>
>   What the text contains depends on your input: a `saved_items.json`
>   carries title + channel + description + tags; the YouTube Activity JSON
>   carries the video title + channel; the Takeout `Liked videos.csv` and a
>   plain URL list carry only the video id (those exports hold no titles).
>   Set `enrich: rules` for zero LLM calls.
>
>   **Dry runs** (`dry_run: true`) load, diff and run the map stage only,
>   then stop. Retained under `plugin-data/bowerbird/`:
>
>   - `saved_items.json` — the full normalized import (title/caption,
>     author and link for every item), written when the input loads;
>   - `mapped_items.json` — the mapped copy of that import, written by the
>     map stage;
>   - `new_items.json` — the new items, with any applied map overrides;
>   - `run_state.json` — the run summary (counts only).
>
>   The seen-ledger, the review rows, the registry and the skill files are
>   untouched — no generation, no registration, no ledger update.
> - **Reads outside the plugin's own data:** one file **inside the
>   owner-selected `import_dir`** — a `path` you pass must resolve inside
>   that directory (relative paths resolve inside it; symlinks are followed
>   and the resolved location is checked), and a call with no path/items
>   reads `<import_dir>/saved_items.json`. Hermes' own file-read
>   protections (`ctx.policy.check_read`: credential stores, `.env`, ...)
>   apply on top; a refusal is a clean `import_invalid` error before any
>   byte is read. With `import_dir` empty, file imports are refused and
>   inline `items` need no folder. Plus its own `plugin-data/bowerbird/` store.
>   **No browser profile, no cookies/keychain, no `auth.json`, no `.env`,
>   no Google credentials.**
> - **Shell commands / processes:** none. No subprocess, no browser launch.
> - **Background processes:** none of the plugin's own. A run happens inside
>   a bounded tool call. The bundled Automation Blueprint
>   (`bowerbird:import`, a ready-made cron job you must explicitly
>   schedule) runs the same pipeline non-interactively from the `import_dir`
>   file.
> - **Stored credentials:** none.
> - **Data + writes:** everything lives in
>   `<hermes home>/plugin-data/bowerbird/` (survives updates, follows the
>   active profile): the imported item set, the seen-ledger, generated
>   skills, assessment output. Nothing is uploaded anywhere (except the
>   optional LLM enrichment above).
> - **Skill bodies** are rendered from other people's video titles and
>   descriptions — that is why registration is opt-in.

---

## Part 2 — run the engine without Hermes (optional)

The same engine runs from the repo as plain scripts with a `--data-dir`:

```bash
# 1. put a normalized saved_items.json in a data dir
python3 scripts/map_items_to_repos.py --data-dir ./data
python3 scripts/categorize_repos.py ./data/new_items.json ./data/categorized_items.json
python3 scripts/assess_repos.py ./data/new_items.json ./data/opportunities.json
python3 scripts/generate_skills.py ./data/categorized_items.json ./generated_skills \
    --template plugin_skill.md.j2
python3 scripts/ledger.py report ./data/ledger.json
```

The plugin layer is the same code wired to the host: host-owned data dir,
host-owned LLM, handler-time `register_skill`, and the review store.

## Tests

```bash
pip install -r requirements.txt
python3 tests/test_plugin_surface.py
python3 tests/test_llm_fallback.py
python3 tests/test_settings.py
python3 tests/test_paths.py
python3 tests/test_youtube_export_import.py
python3 tests/test_ledger.py
python3 tests/test_grep_gate.py
python3 tests/test_harvest_driver.py   # needs a hermes checkout (HAVE_HERMES)
python3 tests/test_skills_out.py       # needs a hermes checkout (HAVE_HERMES)
bash tests/run_smoke.sh
```

## License

MIT — see [LICENSE](LICENSE).
