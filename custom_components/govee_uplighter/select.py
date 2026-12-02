"""Synchro des lampes : lampe meneuse (les autres suivent sa marche, sa luminosité et sa teinte) ou aucune."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import set_sync_master, sync_master
from .const import DOMAIN, SIGNAL_SYNC, SYNC_OFF
from .entity import UplighterEntity


async def async_setup_entry(hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([SyncSelect(entry.runtime_data)])


class SyncSelect(UplighterEntity, SelectEntity, RestoreEntity):
    """Un seul réglage pour toute l'intégration, montré sur chaque lampe.
    Options : « Désactivée », puis le nom de chaque lampe (sa meneuse)."""

    _attr_assumed_state = False

    @property
    def available(self) -> bool:
        """Toujours disponible : le réglage de Synchro reste lisible quand cette lampe est débranchée
        (c'est justement le cas où les suiveuses doivent réagir)."""
        return True
    _attr_icon = "mdi:sync"

    def __init__(self, hub) -> None:
        super().__init__(hub, "sync")

    def _lamps(self) -> dict[str, str]:
        """Nom de chaque lampe -> entry_id, dans l'ordre de création."""
        return {e.title: e.entry_id for e in self.hass.config_entries.async_entries(DOMAIN)}

    @property
    def options(self) -> list[str]:
        return [SYNC_OFF, *self._lamps()]

    @property
    def current_option(self) -> str:
        master = sync_master(self.hass)
        return next((title for title, eid in self._lamps().items() if eid == master), SYNC_OFF)

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last is not None and sync_master(self.hass) is None and last.state in self._lamps():
            # Au démarrage, retenir la meneuse sans renvoyer d'ordres aux lampes
            self.hass.data.setdefault(DOMAIN, {})["master"] = self._lamps()[last.state]
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_SYNC, self.async_write_ha_state))

    async def async_select_option(self, option: str) -> None:
        set_sync_master(self.hass, self._lamps().get(option))
