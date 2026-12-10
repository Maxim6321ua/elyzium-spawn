# Spawn — Elyzium

**English** · [Українська](README.uk.md)

Spawn zone: selection wand, no mob damage and no PvP inside, local rain.

## Features
- Spawn zone: selection wand, no mob damage and no PvP inside, local rain.

## Installation
1. Open **Releases** on the right and download **`endstone_spawn-1.0.0-py3-none-any.whl`** from the latest release.
2. Copy the `.whl` file into the `plugins/` folder of your [Endstone](https://github.com/EndstoneMC/endstone) server.
3. Restart the server. In the console you should see `Enabling spawn`.

**Requirements:** Endstone 0.11 or newer, Bedrock Dedicated Server 1.26.60+, Python 3.10+.

### Other Elyzium plugins
- No other plugins needed.

## Commands
| Command | What it does | Usage |
|---|---|---|
| `/spawn` | Spawn zone: info, wand selection, saving | `/spawn`<br>`/spawn wand`<br>`/spawn save`<br>`/spawn clear` |
| `/spawnwand` | Give the spawn zone selection wand | `/spawnwand` |
| `/fixitems` | Remove broken items of the deleted World Builder | `/fixitems` |
| `/itemid` | Show the ID of the held item | `/itemid` |

## Permissions
| Permission | Gives | Default |
|---|---|---|
| `spawn.use` | Use spawn commands | everyone |
| `spawn.admin` | Select and change the spawn zone | nobody (grant it) |

Grant permissions with any permission plugin (on Elyzium: [elyzium-ranks](https://github.com/Maxim6321ua/elyzium-ranks), `/rank`).

## Configuration
The default config is `src/endstone_spawn/config.toml`; on first start it is copied to `plugins/spawn/config.toml` in the server folder (edit it there, then restart). Comments in the file are in Ukrainian. Top-level sections/options: `local_rain`, `rain_radius`, `ignore_height`, `mob_sweep_seconds`, `keep_mobs`.

## Languages
Every text is a lang key `ely.*`: players whose game is in Ukrainian see Ukrainian, everyone else sees English. Server-side texts use the `lang.json` bundled in the wheel. Forms and translatable chat messages are translated by the client, so install the **Elyzium Texts** resource pack from [elyzium-i18n](https://github.com/Maxim6321ua/elyzium-i18n) (without it players see raw keys like `ely.arena.title`).

## Building from source
```bash
pip install build
python -m build --wheel   # the wheel appears in dist/
```

---

## 💬 Community

Beta builds, bug reports and voting on new features:

[![Discord](https://discord.com/api/guilds/1461404933600444530/widget.png?style=banner2)](https://discord.gg/xTBa3JYG8n) [![Telegram](https://timoxacraft.com/live/telegram.png)](https://t.me/addonsmaxim)

[![YouTube](https://timoxacraft.com/live/youtube.png)](https://www.youtube.com/@TimoxaCraftStudio) [![TikTok](https://timoxacraft.com/live/tiktok.png)](https://www.tiktok.com/@timoxacraftstudio)

[![Website](https://timoxacraft.com/live/site.png)](https://timoxacraft.com)

Found a bug or have an idea? Leave a comment — updates are driven by your feedback.

Made by **Timoxa Craft Studio (TCS)** · part of the Elyzium Network plugin set.
