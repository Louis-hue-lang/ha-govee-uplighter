"""Dégradé du H6076 : fondu continu entre les couleurs des segments."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import UplighterEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([GradientSwitch(entry.runtime_data)])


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
