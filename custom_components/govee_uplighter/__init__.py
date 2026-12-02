"""Govee Uplighter (local) : lampadaires Govee H60B0 (zones, anneau, débit) et H6076 (segments, dégradé),
commandés par le réseau local."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import time

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .const import (
    BATCH_WINDOW,
    CONF_MODEL,
    DEFAULT_MODEL,
    DOMAIN,
    LAMP_PORT,
    MAX_FRAMES,
    MIN_GAP,
    MODELS,
    OFFLINE_AFTER,
    POLL_INTERVAL,
    POWER_RESEND_DELAY,
    STATUS_QUIET,
    SIGNAL_SYNC,
    SIGNAL_UPDATE,
)
from .protocol import SegmentLamp, Uplighter, mirror

_LOGGER = logging.getLogger(__name__)
PLATFORMS = {
    "sections": [Platform.LIGHT, Platform.NUMBER, Platform.SELECT],
    "segments": [Platform.LIGHT, Platform.SWITCH, Platform.SELECT],
}


def sync_master(hass: HomeAssistant) -> str | None:
    """Synchro des lampes : entry_id de la lampe meneuse, ou None (chacune indépendante).
    Un seul réglage pour toute l'intégration, montré par une liste sur chaque lampe."""
    return hass.data.setdefault(DOMAIN, {}).get("master")


@callback
def set_sync_master(hass: HomeAssistant, entry_id: str | None) -> None:
    """Change de meneuse ; les autres lampes reprennent aussitôt son état (marche, luminosité, teinte)."""
    hass.data.setdefault(DOMAIN, {})["master"] = entry_id
    async_dispatcher_send(hass, SIGNAL_SYNC)
    if entry_id is None:
        return
    entries = {e.entry_id: e for e in hass.config_entries.async_loaded_entries(DOMAIN)}
    if entry_id not in entries:
        return
    master = entries[entry_id].runtime_data
    for key, cmd in master.model.snapshot():
        master.forward(key, cmd)


class _Sender(asyncio.DatagramProtocol):
    """La lampe renvoie sa réponse devStatus vers le port d'envoi de ce socket, qui n'est qu'à nous
    (le port 4002 des annonces reste à l'intégration Govee cloud)."""

    def __init__(self, hub: "UplighterHub") -> None:
        self.hub = hub

    def datagram_received(self, data: bytes, addr) -> None:
        try:
            msg = json.loads(data)["msg"]
        except (ValueError, KeyError, TypeError):
            return
        if msg.get("cmd") == "devStatus" and isinstance(msg.get("data"), dict):
            self.hub.on_status(msg["data"])


class UplighterHub:
    """Lampe d'une entrée : état supposé, regroupement des commandes et envoi espacé."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.host: str = entry.data[CONF_HOST]
        self.sku: str = entry.data.get(CONF_MODEL, DEFAULT_MODEL)
        self.family = MODELS[self.sku]
        self.model = SegmentLamp() if self.family == "segments" else Uplighter()
        self._pending: dict = {}
        self._timer: asyncio.TimerHandle | None = None
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._last_command = 0.0
        self._transport: asyncio.DatagramTransport | None = None
        self._resend: asyncio.Task | None = None
        self._poll: asyncio.Task | None = None
        self._seen = time.monotonic()  # disponible au démarrage, jusqu'à OFFLINE_AFTER sans réponse
        self.available = True

    @property
    def signal(self) -> str:
        return SIGNAL_UPDATE.format(self.entry.entry_id)

    async def async_start(self) -> None:
        self._transport, _ = await self.hass.loop.create_datagram_endpoint(
            lambda: _Sender(self), remote_addr=(self.host, LAMP_PORT)
        )
        self._poll = self.entry.async_create_background_task(self.hass, self._async_poll(), "govee_uplighter_poll")

    async def _async_poll(self) -> None:
        """Interroge la lampe ; sans réponse depuis OFFLINE_AFTER, elle est indisponible."""
        msg = json.dumps({"msg": {"cmd": "devStatus", "data": {}}}).encode()
        while True:
            async with self._lock:
                wait = self._last + MIN_GAP - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
                if self._transport is not None:
                    self._transport.sendto(msg)
                    self._last = time.monotonic()
            await asyncio.sleep(POLL_INTERVAL)
            if self.available and time.monotonic() - self._seen > OFFLINE_AFTER:
                _LOGGER.info("%s (%s) ne répond plus : indisponible", self.entry.title, self.host)
                self.available = False
                async_dispatcher_send(self.hass, self.signal)

    @callback
    def on_status(self, data: dict) -> None:
        """Réponse devStatus : la lampe est là ; reprendre son vrai marche / arrêt et sa luminosité
        (changés par son bouton ou l'app), sauf juste après un envoi où la réponse peut être ancienne."""
        self._seen = time.monotonic()
        changed = not self.available
        if changed:
            _LOGGER.info("%s (%s) répond de nouveau", self.entry.title, self.host)
        self.available = True
        if time.monotonic() - self._last_command > STATUS_QUIET and not self._pending:
            changed |= self.model.apply_status(data)
        if changed:
            async_dispatcher_send(self.hass, self.signal)

    def stop(self) -> None:
        if self._timer:
            self._timer.cancel()
        if self._resend is not None:
            self._resend.cancel()
        if self._poll is not None:
            self._poll.cancel()
        if self._transport:
            self._transport.close()

    @callback
    def queue(self, key: str, cmd, mirrored: bool = False) -> None:
        """Ajoute une commande au lot en cours ; le lot part BATCH_WINDOW après la première.

        Lampe meneuse de la Synchro : la commande est aussi traduite pour les autres lampes (sans rebond).
        """
        if isinstance(cmd, dict) and key != "segments":
            cmd = {k: v for k, v in cmd.items() if v is not None}  # ne pas effacer une valeur du même lot
        if key == "segments":
            segs = self._pending.setdefault("segments", {})
            for i, c in cmd.items():
                segs.setdefault(i, {}).update({k: v for k, v in c.items() if v is not None})
        elif isinstance(cmd, dict):
            self._pending.setdefault(key, {}).update(cmd)
        else:
            self._pending[key] = cmd
        if self._timer is None:
            self._timer = self.hass.loop.call_later(BATCH_WINDOW, self._flush)
        if not mirrored and sync_master(self.hass) == self.entry.entry_id:
            self.forward(key, cmd)

    @callback
    def forward(self, key: str, cmd) -> None:
        """Recopie une commande, traduite, sur les autres lampes de l'intégration."""
        for other in self.hass.config_entries.async_loaded_entries(DOMAIN):
            hub = other.runtime_data
            if hub is self:
                continue
            for k, c in mirror(self.family, hub.family, key, cmd):
                hub.queue(k, c, mirrored=True)

    @callback
    def _flush(self) -> None:
        pending, self._pending, self._timer = self._pending, {}, None
        cmds, frames = self.model.apply_all(pending)
        self._last_command = time.monotonic()
        async_dispatcher_send(self.hass, self.signal)
        if cmds or frames:
            self.entry.async_create_background_task(self.hass, self.async_send(frames, cmds), "govee_uplighter_send")
        # Marche / arrêt renvoyé une fois : le Wi-Fi de la lampe en a perdu un (H6076, 2026-12-02),
        # laissant la lampe éteinte alors qu'elle était affichée allumée. Le renvoyer est sans effet.
        power_cmds = [c for c in cmds if c[0] == "turn"]
        power_frames = [f for f in frames if f[:2] == b"\x33\x01"]
        if power_cmds or power_frames:
            # Un nouvel ordre annule le renvoi du précédent : un « éteindre » renvoyé après un
            # « allumer » plus récent éteindrait la lampe
            if self._resend is not None:
                self._resend.cancel()
            self._resend = self.entry.async_create_background_task(
                self.hass, self._async_resend(power_frames, power_cmds), "govee_uplighter_resend"
            )

    async def _async_resend(self, frames: list[bytes], cmds: list[tuple[str, dict]]) -> None:
        await asyncio.sleep(POWER_RESEND_DELAY)
        await self.async_send(frames, cmds)

    async def async_send(self, frames: list[bytes], cmds: list[tuple[str, dict]] | None = None) -> None:
        """Commandes LAN documentées d'abord, puis les trames ptReal, chaque message espacé de MIN_GAP."""
        msgs = [({"msg": {"cmd": c, "data": d}}, f"{c} {d}") for c, d in cmds or []]
        for i in range(0, len(frames), MAX_FRAMES):
            chunk = frames[i : i + MAX_FRAMES]
            msgs.append(({"msg": {"cmd": "ptReal", "data": {"command": [base64.b64encode(f).decode() for f in chunk]}}},
                         " | ".join(f.hex(" ") for f in chunk)))
        for msg, text in msgs:
            async with self._lock:
                wait = self._last + MIN_GAP - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
                if self._transport is None:
                    return
                self._transport.sendto(json.dumps(msg).encode())
                self._last = time.monotonic()
            _LOGGER.debug("-> %s : %s", self.host, text)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hub = UplighterHub(hass, entry)
    await hub.async_start()
    entry.runtime_data = hub
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS[hub.family])
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS[entry.runtime_data.family])
    if ok:
        entry.runtime_data.stop()
    return ok
