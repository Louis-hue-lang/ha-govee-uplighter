"""Interrupteurs : Synchro des lampes (toutes les entrées) et Dégradé du H6076."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import set_sync, sync_on
from .const import SIGNAL_SYNC
from .entity import UplighterEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    hub = entry.runtime_data
    entities: list[SwitchEntity] = [SyncSwitch(hub)]
    if hub.family == "segments":
        entities.append(GradientSwitch(hub))
    async_add_entities(entities)


class SyncSwitch(UplighterEntity, SwitchEntity, RestoreEntity):
    """Synchro des lampes : un réglage commun, montré sur chaque lampe ; activé, chaque commande de
    marche, luminosité et teinte principale est recopiée sur les autres lampes de l'intégration."""

    _attr_assumed_state = False

    def __init__(self, hub) -> None:
        super().__init__(hub, "sync")

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last is not None and last.state == "on" and not sync_on(self.hass):
            set_sync(self.hass, True)
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_SYNC, self.async_write_ha_state))

    @property
    def is_on(self) -> bool:
        return sync_on(self.hass)

    async def async_turn_on(self, **kwargs: Any) -> None:
        set_sync(self.hass, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        set_sync(self.hass, False)


class GradientSwitch(UplighterEntity, SwitchEntity):
    """Fondu continu entre les couleurs des segments ; l'état est repris par la lumière (attribut gradient)."""

    def __init__(self, hub) -> None:
        super().__init__(hub, "gradient")

    @property
    def is_on(self) -> bool:
        return self.hub.model.gradient

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.hub.queue("gradient", True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.hub.queue("gradient", False)
