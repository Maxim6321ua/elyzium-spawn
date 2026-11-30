"""Спавн-зона: виділення вандом, захист від мобів і PvP."""

import json
import time
from dataclasses import dataclass
from pathlib import Path

from endstone import Player
from endstone.actor import Item, Mob
from endstone.command import Command, CommandSender
from endstone.event import (
    ActorDamageEvent,
    ActorSpawnEvent,
    BlockBreakEvent,
    EventPriority,
    PlayerInteractEvent,
    PlayerJoinEvent,
    PlayerQuitEvent,
    event_handler,
)
from endstone.inventory import ItemStack
from endstone.plugin import Plugin

from .rain import LocalRain
from .i18n import T, tr  # noqa: F401

__all__ = ["SpawnPlugin"]

PREFIX = "§8[§6Спавн§8]§r "
USE = "spawn.use"
ADMIN = "spawn.admin"

WAND_TYPE = "minecraft:blaze_rod"
WAND_NAME = "§6Спавн-ванд"

DEFAULT_KEEP = [
    "minecraft:npc",
    "minecraft:villager",
    "minecraft:villager_v2",
    "minecraft:wandering_trader",
    "minecraft:cow",
    "minecraft:pig",
    "minecraft:sheep",
    "minecraft:chicken",
    "minecraft:rabbit",
    "minecraft:horse",
    "minecraft:donkey",
    "minecraft:mule",
    "minecraft:wolf",
    "minecraft:cat",
    "minecraft:ocelot",
    "minecraft:parrot",
    "minecraft:fox",
    "minecraft:bee",
    "minecraft:turtle",
    "minecraft:axolotl",
    "minecraft:frog",
    "minecraft:goat",
    "minecraft:camel",
    "minecraft:panda",
    "minecraft:llama",
    "minecraft:iron_golem",
    "minecraft:snow_golem",
]


def _pid(player: Player) -> str:
    return player.xuid or str(player.unique_id)


def _type_id(actor) -> str:
    try:
        kind = actor.type
        raw = getattr(kind, "id", None)
        text = str(raw if raw is not None else kind)
    except Exception:
        return ""
    text = text.strip().lower()
    if text and ":" not in text:
        text = "minecraft:" + text
    return text


def _source_actors(source) -> list:
    found = []
    for attr in ("actor", "damaging_actor"):
        try:
            candidate = getattr(source, attr)
        except Exception:
            continue
        if candidate is None:
            continue
        if all(candidate is not item for item in found):
            found.append(candidate)
    return found


def _item_name(stack) -> str:
    """Ідентифікатор предмета з NBT (працює навіть для предметів, чий пак видалено)."""
    try:
        nbt = stack.nbt
        if nbt is not None:
            data = nbt.to_dict()
            name = data.get("Name") or data.get("name")
            if hasattr(name, "value"):
                name = name.value
            if name:
                return str(name).strip().lower()
    except Exception:
        pass
    try:
        kind = stack.type
        raw = getattr(kind, "id", None)
        return str(raw if raw is not None else kind).strip().lower()
    except Exception:
        return ""


def _type_id_text(text: str) -> str:
    kind = text.strip().lower()
    if kind and ":" not in kind:
        kind = "minecraft:" + kind
    return kind


@dataclass(frozen=True)
class Region:
    dimension: str
    min_x: int
    min_y: int
    min_z: int
    max_x: int
    max_y: int
    max_z: int

    def contains(self, dimension: str, x: float, y: float, z: float, ignore_height: bool = True) -> bool:
        if dimension != self.dimension:
            return False
        if not (self.min_x <= x < self.max_x + 1 and self.min_z <= z < self.max_z + 1):
            return False
        if ignore_height:
            return True
        return self.min_y <= y < self.max_y + 1

    @property
    def size(self) -> tuple[int, int, int]:
        return (
            self.max_x - self.min_x + 1,
            self.max_y - self.min_y + 1,
            self.max_z - self.min_z + 1,
        )

    def to_dict(self) -> dict:
        return {
            "dimension": self.dimension,
            "min": [self.min_x, self.min_y, self.min_z],
            "max": [self.max_x, self.max_y, self.max_z],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Region | None":
        try:
            low = [int(v) for v in data["min"]]
            high = [int(v) for v in data["max"]]
            dimension = str(data["dimension"])
        except (KeyError, TypeError, ValueError):
            return None
        if len(low) != 3 or len(high) != 3:
            return None
        return cls(
            dimension,
            min(low[0], high[0]),
            min(low[1], high[1]),
            min(low[2], high[2]),
            max(low[0], high[0]),
            max(low[1], high[1]),
            max(low[2], high[2]),
        )


class SpawnPlugin(Plugin):
    prefix = "Spawn"
    api_version = "0.11"

    commands = {
        "spawn": {
            "description": "ely.cmd.spawnzone",
            "usages": ["/spawn", "/spawn wand", "/spawn save", "/spawn clear"],
            "permissions": [USE],
        },
        "spawnwand": {
            "description": "ely.cmd.spawnwand",
            "usages": ["/spawnwand"],
            "permissions": [USE],
        },
        "fixitems": {
            "description": "ely.cmd.fixitems",
            "usages": ["/fixitems"],
            "permissions": [USE],
        },
        "itemid": {
            "description": "ely.cmd.itemid",
            "usages": ["/itemid"],
            "permissions": [USE],
        },
    }

    permissions = {
        USE: {"description": "Інформація про спавн-зону", "default": True},
        ADMIN: {"description": "Виділення і зміна спавн-зони", "default": False},
    }

    def on_enable(self) -> None:
        self.save_default_config()
        config = self.config or {}
        self.ignore_height = bool(config.get("ignore_height", True))
        self.mob_sweep = max(1, int(config.get("mob_sweep_seconds", 2)))
        self.keep_mobs = {
            _type_id_text(str(item)) for item in (config.get("keep_mobs") or DEFAULT_KEEP)
        }

        self._file = Path(self.data_folder) / "spawn.json"
        self.region = self._load()
        self._select: dict[str, dict] = {}
        self._last_click: dict[str, tuple[tuple, float]] = {}
        self._last_note: dict[str, float] = {}

        self.register_events(self)
        self.get_command("spawn").executor = self
        self.get_command("spawnwand").executor = self
        self.get_command("fixitems").executor = self
        self.get_command("itemid").executor = self
        self.server.scheduler.run_task(self, self._sweep_mobs, delay=20, period=self.mob_sweep * 20)
        self.rain = None
        if bool(config.get("local_rain", True)):
            self.rain = LocalRain(self, int(config.get("rain_radius", 48)))
            self.register_events(self.rain)
            self.server.scheduler.run_task(self, self.rain.query_world_weather, delay=40)
            self.server.scheduler.run_task(self, self.rain.tick, delay=60, period=20)
        if self.region is None:
            self.logger.info("Спавн-зона ще не виділена: /spawnwand")
        else:
            width, height, depth = self.region.size
            self.logger.info(
                f"Спавн-зона: {self.region.dimension} {width}×{height}×{depth}, "
                f"захист по всій висоті: {self.ignore_height}"
            )

    def on_disable(self) -> None:
        if getattr(self, "rain", None) is not None:
            self.rain.stop_all()
        self.server.scheduler.cancel_tasks(self)

    # ---------- commands ----------

    def on_command(self, sender: CommandSender, command: Command, args: list[str]) -> bool:
        if command.name == "spawnwand":
            return self._give_wand(sender)
        if command.name == "fixitems":
            return self._fix_items(sender)
        if command.name == "itemid":
            return self._item_id(sender)
        action = args[0].lower() if args else ""
        if action in {"wand", "save", "clear"} and not self._is_admin(sender):
            sender.send_message(PREFIX + tr(sender, 'ely.spawn.__init__.on_command.1'))
            return True
        if action == "wand":
            return self._give_wand(sender)
        if action == "save":
            if not isinstance(sender, Player):
                sender.send_message(PREFIX + tr(sender, 'ely.spawn.__init__.give_wand.2'))
                return True
            self._save(sender)
            return True
        if action == "clear":
            self.region = None
            self._write()
            sender.send_message(PREFIX + tr(sender, 'ely.spawn.__init__.on_command.2'))
            return True
        self._info(sender)
        return True

    def _give_wand(self, sender: CommandSender) -> bool:
        if not self._is_admin(sender):
            sender.send_message(PREFIX + tr(sender, 'ely.spawn.__init__.on_command.1'))
            return True
        if not isinstance(sender, Player):
            sender.send_message(PREFIX + tr(sender, 'ely.spawn.__init__.give_wand.2'))
            return True
        sender.inventory.add_item(self._wand_item())
        sender.send_message(
            PREFIX + tr(sender, 'ely.spawn.__init__.give_wand.1')
        )
        return True

    def _info(self, sender: CommandSender) -> None:
        region = self.region
        if region is None:
            sender.send_message(
                PREFIX + tr(sender, 'ely.spawn.__init__.info.6')
            )
            return
        width, height, depth = region.size
        sender.send_message(PREFIX + tr(sender, 'ely.spawn.__init__.info.5'))
        sender.send_message(tr(sender, 'ely.spawn.__init__.info.1', region.dimension))
        sender.send_message(
            tr(sender, 'ely.spawn.__init__.info.2', region.min_x, region.min_y, region.min_z, region.max_x, region.max_y, region.max_z)
        )
        sender.send_message(
            tr(sender, 'ely.spawn.__init__.info.3', width, height, depth, 'так' if self.ignore_height else 'ні')
        )
        sender.send_message(tr(sender, 'ely.spawn.__init__.info.4'))

    def _is_admin(self, sender: CommandSender) -> bool:
        if not isinstance(sender, Player):
            return True
        try:
            if sender.is_op:
                return True
        except Exception:
            pass
        try:
            return bool(sender.has_permission(ADMIN))
        except Exception:
            return False

    # ---------- wand ----------

    def _wand_item(self) -> ItemStack:
        item = ItemStack(WAND_TYPE)
        meta = item.item_meta
        meta.display_name = WAND_NAME
        meta.lore = [
            "§7ЛКМ по блоку — точка 1",
            "§7ПКМ по блоку — точка 2",
            "§7Потім /spawn save",
        ]
        item.set_item_meta(meta)
        return item

    def _is_wand(self, item) -> bool:
        if item is None:
            return False
        try:
            if item.type.id != WAND_TYPE:
                return False
            meta = item.item_meta
            return meta.has_display_name and meta.display_name == WAND_NAME
        except Exception:
            return False

    def _selection(self, player: Player) -> dict:
        return self._select.setdefault(_pid(player), {"pos1": None, "pos2": None})

    @event_handler
    def on_interact(self, event: PlayerInteractEvent) -> None:
        player = event.player
        if not self._is_admin(player):
            return
        if not event.has_item or not self._is_wand(event.item):
            return
        event.cancel()
        if not event.has_block:
            return
        action = event.action
        left = action == PlayerInteractEvent.Action.LEFT_CLICK_BLOCK
        right = action == PlayerInteractEvent.Action.RIGHT_CLICK_BLOCK
        if left or right:
            self._click(player, event.block, first=left)

    @event_handler
    def on_break(self, event: BlockBreakEvent) -> None:
        player = event.player
        if not self._is_admin(player):
            return
        try:
            holding = self._is_wand(player.inventory.item_in_main_hand)
        except Exception:
            holding = False
        if not holding:
            return
        event.cancel()
        self._click(player, event.block, first=True)

    def _click(self, player: Player, block, first: bool) -> None:
        key = _pid(player)
        position = (block.dimension.name, block.x, block.y, block.z)
        now = time.monotonic()
        last = self._last_click.get(key)
        mark = (position, first)
        if last is not None and last[0] == mark and now - last[1] < 0.5:
            return
        self._last_click[key] = (mark, now)
        selection = self._selection(player)
        if first:
            selection["pos1"] = position
            player.send_message(tr(player, 'ely.spawn.__init__.click.1', PREFIX, block.x, block.y, block.z))
        else:
            selection["pos2"] = position
            player.send_message(tr(player, 'ely.spawn.__init__.click.2', PREFIX, block.x, block.y, block.z))
        if selection["pos1"] and selection["pos2"]:
            player.send_message(tr(player, 'ely.spawn.__init__.click.3', PREFIX))

    def _save(self, player: Player) -> None:
        selection = self._select.get(_pid(player))
        if not selection or not selection["pos1"] or not selection["pos2"]:
            player.send_message(PREFIX + tr(player, 'ely.spawn.__init__.save.2'))
            return
        d1, x1, y1, z1 = selection["pos1"]
        d2, x2, y2, z2 = selection["pos2"]
        if d1 != d2:
            player.send_message(PREFIX + tr(player, 'ely.spawn.__init__.save.3'))
            return
        self.region = Region(
            d1,
            min(x1, x2),
            min(y1, y2),
            min(z1, z2),
            max(x1, x2),
            max(y1, y2),
            max(z1, z2),
        )
        self._write()
        self._select.pop(_pid(player), None)
        width, height, depth = self.region.size
        player.send_message(
            tr(player, 'ely.spawn.__init__.save.1', PREFIX, width, height, depth, d1)
        )

    def _load(self) -> Region | None:
        try:
            data = json.loads(self._file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return Region.from_dict(data) if isinstance(data, dict) else None

    def _write(self) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        if self.region is None:
            try:
                self._file.unlink()
            except OSError:
                pass
            return
        tmp = self._file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.region.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self._file)

    # ---------- protection ----------

    def _inside(self, dimension: str, x: float, y: float, z: float) -> bool:
        region = self.region
        return region is not None and region.contains(dimension, x, y, z, self.ignore_height)

    @event_handler(priority=EventPriority.HIGH)
    def on_damage(self, event: ActorDamageEvent) -> None:
        if self.region is None:
            return
        victim = event.actor
        if not isinstance(victim, Player):
            return
        location = victim.location
        if not self._inside(location.dimension.name, location.x, location.y, location.z):
            return
        for source in _source_actors(event.damage_source):
            if isinstance(source, Player) or isinstance(source, Mob):
                event.cancel()
                key = _pid(victim)
                now = time.monotonic()
                if now - self._last_note.get(key, 0.0) > 10:
                    self._last_note[key] = now
                    self.logger.info(
                        f"Скасовано урон у спавні: {victim.name} <- {_type_id(source)}"
                    )
                return

    @event_handler
    def on_spawn(self, event: ActorSpawnEvent) -> None:
        if self.region is None:
            return
        actor = event.actor
        if isinstance(actor, Player) or not isinstance(actor, Mob):
            return
        if _type_id(actor) in self.keep_mobs:
            return
        location = actor.location
        if self._inside(location.dimension.name, location.x, location.y, location.z):
            event.cancel()

    def _sweep_mobs(self) -> None:
        region = self.region
        if region is None:
            return
        try:
            dimension = self.server.level.get_dimension(region.dimension)
        except Exception:
            return
        try:
            actors = list(dimension.actors)
        except Exception:
            return
        removed = 0
        for actor in actors:
            if isinstance(actor, Player) or not isinstance(actor, Mob):
                continue
            if _type_id(actor) in self.keep_mobs:
                continue
            try:
                location = actor.location
            except Exception:
                continue
            if not self._inside(location.dimension.name, location.x, location.y, location.z):
                continue
            try:
                actor.remove()
                removed += 1
            except Exception:
                continue
        if removed:
            self.logger.info(f"Прибрано мобів у спавні: {removed}")

    # ---------- items ----------

    def _fix_items(self, sender: CommandSender) -> bool:
        if not self._is_admin(sender):
            sender.send_message(PREFIX + tr(sender, 'ely.spawn.__init__.on_command.1'))
            return True
        if not isinstance(sender, Player):
            sender.send_message(PREFIX + tr(sender, 'ely.spawn.__init__.give_wand.2'))
            return True
        removed = self._clean_items(sender)
        try:
            removed += self._clean_ground(radius=64, center=sender.location)
        except Exception:
            pass
        if removed:
            sender.send_message(
                PREFIX + tr(sender, 'ely.spawn.__init__.fix_items.1', removed)
            )
        else:
            sender.send_message(PREFIX + tr(sender, 'ely.spawn.__init__.fix_items.2'))
        return True

    def _item_id(self, sender: CommandSender) -> bool:
        if not isinstance(sender, Player):
            sender.send_message(PREFIX + tr(sender, 'ely.spawn.__init__.give_wand.2'))
            return True
        try:
            stack = sender.inventory.item_in_main_hand
        except Exception:
            stack = None
        if stack is None:
            sender.send_message(PREFIX + tr(sender, 'ely.spawn.__init__.item_id.2'))
            return True
        nbt_name = _item_name(stack)
        try:
            type_id = str(stack.type.id)
        except Exception:
            type_id = "?"
        sender.send_message(
            PREFIX + tr(sender, 'ely.spawn.__init__.item_id.1', nbt_name, type_id, int(stack.amount))
        )
        return True

    def _clean_items(self, player: Player) -> int:
        removed = 0
        inventories = []
        try:
            inventories.append(player.inventory)
        except Exception:
            pass
        try:
            inventories.append(player.ender_chest)
        except Exception:
            pass
        for inventory in inventories:
            try:
                size = inventory.size
            except Exception:
                continue
            for slot in range(size):
                try:
                    stack = inventory.get_item(slot)
                except Exception:
                    continue
                if stack is None:
                    continue
                if _item_name(stack).startswith("oreville_wb:"):
                    try:
                        inventory.set_item(slot, None)
                        removed += 1
                    except Exception:
                        continue
        return removed

    def _clean_ground(self, dimension=None, radius: int | None = None, center=None) -> int:
        removed = 0
        try:
            dimensions = [dimension] if dimension is not None else list(self.server.level.dimensions)
        except Exception:
            return 0
        for dim in dimensions:
            try:
                actors = list(dim.actors)
            except Exception:
                continue
            for actor in actors:
                if not isinstance(actor, Item):
                    continue
                try:
                    stack = actor.item_stack
                except Exception:
                    continue
                if stack is None:
                    continue
                if not _item_name(stack).startswith("oreville_wb:"):
                    continue
                if radius is not None and center is not None:
                    try:
                        location = actor.location
                        if location.dimension.name != center.dimension.name:
                            continue
                        dx = location.x - center.x
                        dz = location.z - center.z
                        if dx * dx + dz * dz > radius * radius:
                            continue
                    except Exception:
                        continue
                try:
                    actor.remove()
                    removed += 1
                except Exception:
                    continue
        return removed

    @event_handler
    def on_join(self, event: PlayerJoinEvent) -> None:
        removed = self._clean_items(event.player)
        try:
            inventory = event.player.inventory
            total = sum(1 for slot in range(inventory.size) if inventory.get_item(slot) is not None)
        except Exception:
            total = -1
        location = event.player.location
        inside = self._inside(location.dimension.name, location.x, location.y, location.z)
        try:
            uuid = str(event.player.unique_id)
        except Exception:
            uuid = "?"
        self.logger.info(
            f"{event.player.name}: uuid={uuid}, інвентар {total}, прибрано WB: {removed}, "
            f"у спавні: {inside} ({location.x:.0f} {location.y:.0f} {location.z:.0f})"
        )
        if removed:
            event.player.send_message(
                PREFIX + f"§eПрибрано {removed} зламаних предметів World Builder (вони показувались як теракота)."
            )
        name = event.player.name
        self.server.scheduler.run_task(self, lambda: self._inv_later(name), delay=100)

    def _inv_later(self, name: str) -> None:
        for player in self.server.online_players:
            if player.name != name:
                continue
            try:
                inventory = player.inventory
                total = sum(1 for slot in range(inventory.size) if inventory.get_item(slot) is not None)
                held = inventory.item_in_main_hand
                held_name = _item_name(held) if held is not None else "-"
            except Exception as exc:
                self.logger.warning(f"{name}: не вдалося прочитати інвентар: {exc}")
                return
            self.logger.info(f"{name}: через 5с інвентар {total}, у руці {held_name}")
            return

    @event_handler
    def on_quit(self, event: PlayerQuitEvent) -> None:
        key = _pid(event.player)
        self._select.pop(key, None)
        self._last_click.pop(key, None)
        self._last_note.pop(key, None)
