"""DataUpdateCoordinator for Sure integration."""
from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import SureAuthError, SureClient, SureConnectionError, SureError

_LOGGER = logging.getLogger(__name__)


class SureDataUpdateCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinates polling for Sure accounts and the current monthly budget."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: SureClient,
        scan_interval_minutes: int = 15,
    ) -> None:
        """Initialize the coordinator."""
        self.client = client
        super().__init__(
            hass,
            _LOGGER,
            name="Sure Finances Display",
            update_interval=timedelta(minutes=scan_interval_minutes),
        )

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch accounts, current budget, and budgeted categories from client."""
        try:
            accounts = await self.client.get_accounts()
            budget = await self.client.get_current_budget()
            budget_categories = (
                await self.client.get_budget_categories(budget["id"])
                if budget and budget.get("id")
                else []
            )
        except SureAuthError as err:
            raise ConfigEntryAuthFailed(err) from err
        except (SureConnectionError, SureError) as err:
            raise UpdateFailed(err) from err

        accounts_by_id = {acc["id"]: acc for acc in accounts if acc.get("id")}
        categories_by_id = {
            bc["category"]["id"]: bc
            for bc in budget_categories
            if bc.get("category", {}).get("id")
        }

        return {
            "accounts": accounts_by_id,
            "budget": budget,
            "budget_categories": categories_by_id,
        }
