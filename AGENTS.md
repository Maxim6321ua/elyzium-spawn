# AGENTS.md — elyzium-spawn

## Purpose
Spawn zone: selection wand, no mob damage and no PvP inside, local rain. Endstone plugin `spawn` (package `endstone_spawn`), entry point in `pyproject.toml`.
Live copy runs on Elysium (`/opt/endstone/endstone-spawn`, editable install) — this repo is the source of truth after 2026-11-30.

## Structure
- `src/endstone_spawn/__init__.py` — plugin class, commands, events
- `src/endstone_spawn/config.toml` — default config (copied to the data folder on first start)
- `src/endstone_spawn/i18n.py` — `T()` client-side lang keys, `tr(player, …)` server-side by `player.locale` (bundled `lang.json`, Elyzium uses `/opt/endstone/i18n/lang.json`)

## Rules
- All player texts are lang keys `ely.*` (source: repo `elyzium-i18n`, `strings/*.toml`). No hard-coded Ukrainian strings.
- No emoji / Unicode icons in game strings; form buttons: main text `§2`, subtitle `§6`, Back/Close `§8`.
- Endstone `usages`: never repeat a literal word in several lines (duplicate enum → "Syntax error").
- Never commit server data (db, player files, tokens).

## Build and release
`python -m build --wheel` → `dist/*.whl` → GitHub Release asset. Server deploy: backup to `/opt/backup/`, copy sources, restart `endstone.service`, check the log.
