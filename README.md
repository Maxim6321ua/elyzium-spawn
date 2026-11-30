# Spawn — Elyzium

Spawn zone: selection wand, no mob damage and no PvP inside, local rain.

> 🇺🇦 Спавн-зона: ванд для виділення, захист від мобів і PvP, локальний дощ

Part of the **Elyzium Network** plugin set by Timoxa Craft Studio (Minecraft Bedrock, [Endstone](https://github.com/EndstoneMC/endstone)).

## Features
- see description above

## Install
1. Download `endstone_spawn-1.0.0-py3-none-any.whl` from the latest **Release** of this repo.
2. Put the `.whl` file into the `plugins/` folder of your Endstone server.
3. Restart the server. The config appears in `plugins/spawn/config.toml` (the plugin data folder) on first start.

Requirements: Endstone 0.11+, Bedrock Dedicated Server 1.26.60+, Python 3.10+.

### Works with
- none

## Commands
- `/spawn`
- `/spawn wand`
- `/spawn save`
- `/spawn clear`
- `/spawnwand`
- `/fixitems`
- `/itemid`

## Permissions
| Permission | Description | Default |
|---|---|---|
| — | — | — |

## Languages
Texts are lang keys `ely.*`: Ukrainian for players whose game is in Ukrainian, English for everyone else. Server-side texts come from the bundled `lang.json`; forms and chat texts sent as translatable keys need the **Elyzium Texts** resource pack (repo `elyzium-i18n`, or the `elyzium-leaderboards-pack` RP).


## Build from source
```bash
pip install build
python -m build --wheel
```
The wheel is written to `dist/`.

---
Private repository of Timoxa Craft Studio. Version 1.0.0.
