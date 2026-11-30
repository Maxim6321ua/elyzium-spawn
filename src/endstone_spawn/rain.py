"""Local rain around the spawn zone.

Players inside the spawn zone or within `radius` blocks of it see rain; everyone else
sees the real world weather. When the world itself is raining, nothing is touched and
everyone sees the real rain.

Rain is shown per player with LevelEventPacket (id 25):
    event id  : signed varint (zigzag)   3001 = START_RAINING, 3003 = STOP_RAINING
    position  : 3 x float32 little-endian
    data      : signed varint (zigzag)   rain intensity, 65535 = full
The proxy (WaterdogPE) decodes this packet, so the zigzag encoding must be exact:
an unsigned varint here once made the proxy read id -1501 and drop the player.
"""

import struct

from endstone import Player
from endstone.command import CommandSenderWrapper
from endstone.event import (
    EventPriority,
    PlayerQuitEvent,
    ThunderChangeEvent,
    WeatherChangeEvent,
    event_handler,
)

LEVEL_EVENT_PACKET = 25
START_RAINING = 3001
STOP_RAINING = 3003
FULL_RAIN = 65535


def _varint(value: int) -> bytes:
    out = bytearray()
    value &= 0xFFFFFFFF
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _zigzag(value: int) -> int:
    return ((value << 1) ^ (value >> 31)) & 0xFFFFFFFF


def level_event(event_id: int, x: float, y: float, z: float, data: int) -> bytes:
    return _varint(_zigzag(event_id)) + struct.pack("<fff", x, y, z) + _varint(_zigzag(data))


class LocalRain:
    def __init__(self, plugin, radius: int) -> None:
        self.plugin = plugin
        self.radius = max(0, int(radius))
        self.world_raining = False
        self.shown: dict[str, str] = {}  # player key -> dimension name the rain was sent in
        self._ticks = 0
        # Re-send to players near spawn every N ticks of tick() (1 s each): a client that was still
        # switching servers (lobby -> Elysium) drops the first packet, and one player saw no rain.
        self.refresh_every = 10
        # Re-read the real weather every N ticks: the change event alone missed a storm once, and
        # a STOP sent to a player leaving spawn then killed the real rain but left the thunder.
        self.query_every = 30

    # ---------- weather state ----------

    def query_world_weather(self, log: bool = True) -> None:
        """Read the real weather once at startup (`weather query`)."""
        replies: list[str] = []

        def grab(message) -> None:
            text = getattr(message, "text", None)
            replies.append(str(text if text is not None else message))
            for param in getattr(message, "params", None) or []:
                replies.append(str(param))

        try:
            sender = CommandSenderWrapper(self.plugin.server.command_sender, on_message=grab, on_error=grab)
            self.plugin.server.dispatch_command(sender, "weather query")
        except Exception:
            self.plugin.logger.exception("Не вдалося дізнатися погоду світу")
            return
        joined = " ".join(replies).lower()
        if not joined.strip():
            return
        raining = "rain" in joined or "thunder" in joined
        if not log:
            if raining != self.world_raining:
                self.world_raining = raining
                self.shown.clear()
            return
        self.world_raining = raining
        self.plugin.logger.info(
            f"Локальний дощ біля спавну: радіус {self.radius}, у світі зараз "
            f"{'дощ' if self.world_raining else 'ясно'} ({joined.strip()[:60]})"
        )

    @event_handler(priority=EventPriority.MONITOR)
    def on_thunder(self, event: ThunderChangeEvent) -> None:
        if event.is_cancelled or not bool(event.to_thunder_state):
            return
        # A thunderstorm always brings rain: never send STOP to anyone while it lasts.
        def apply() -> None:
            self.world_raining = True
            self.shown.clear()

        self.plugin.server.scheduler.run_task(self.plugin, apply, delay=10)

    @event_handler(priority=EventPriority.MONITOR)
    def on_weather(self, event: WeatherChangeEvent) -> None:
        if event.is_cancelled:
            return
        state = bool(event.to_weather_state)

        def apply() -> None:
            # The server has broadcast its own start/stop to everybody by now.
            self.world_raining = state
            self.shown.clear()

        self.plugin.server.scheduler.run_task(self.plugin, apply, delay=10)

    @event_handler
    def on_quit(self, event: PlayerQuitEvent) -> None:
        self.shown.pop(self._key(event.player), None)

    # ---------- per-player rain ----------

    def tick(self) -> None:
        self._ticks += 1
        if self._ticks % self.query_every == 0:
            self.query_world_weather(log=False)
        if self.world_raining:
            return
        if self._ticks % self.refresh_every == 0:
            self.shown.clear()  # next lines re-send START to everyone still near spawn
        region = self.plugin.region
        for player in list(self.plugin.server.online_players):
            key = self._key(player)
            try:
                loc = player.location
                dimension = loc.dimension.name
            except Exception:
                continue
            near = region is not None and self._near(region, dimension, loc.x, loc.z)
            sent_in = self.shown.get(key)
            if near and sent_in != dimension:
                if self._send(player, START_RAINING, FULL_RAIN, loc):
                    self.shown[key] = dimension
            elif not near and sent_in is not None:
                if sent_in == dimension:
                    self._send(player, STOP_RAINING, 0, loc)
                # Changed dimension: the client already dropped the rain there.
                self.shown.pop(key, None)

    def stop_all(self) -> None:
        if self.world_raining:
            self.shown.clear()
            return
        for player in list(self.plugin.server.online_players):
            if self._key(player) in self.shown:
                try:
                    self._send(player, STOP_RAINING, 0, player.location)
                except Exception:
                    pass
        self.shown.clear()

    def _near(self, region, dimension: str, x: float, z: float) -> bool:
        if dimension != region.dimension:
            return False
        dx = max(region.min_x - x, 0.0, x - (region.max_x + 1))
        dz = max(region.min_z - z, 0.0, z - (region.max_z + 1))
        return dx * dx + dz * dz <= self.radius * self.radius

    def _send(self, player: Player, event_id: int, data: int, loc) -> bool:
        try:
            player.send_packet(LEVEL_EVENT_PACKET, level_event(event_id, loc.x, loc.y, loc.z, data))
            return True
        except Exception:
            self.plugin.logger.exception("Не вдалося надіслати дощ гравцю")
            return False

    @staticmethod
    def _key(player: Player) -> str:
        try:
            return str(player.unique_id)
        except Exception:
            return player.name
