"""Sensor platform for the Sure integration."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SureDataUpdateCoordinator


BUDGET_SENSORS: tuple[tuple[str, str, str], ...] = (
    ("budgeted_spending_cents", "Budget Spending Target", "budgeted_spending"),
    ("actual_spending_cents", "Budget Actual Spending", "actual_spending"),
    ("available_to_spend_cents", "Budget Available to Spend", "available_to_spend"),
    ("expected_income_cents", "Budget Expected Income", "expected_income"),
    ("actual_income_cents", "Budget Actual Income", "actual_income"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Sure sensors from a config entry."""
    coordinator: SureDataUpdateCoordinator = (
        getattr(entry, "runtime_data", None) or hass.data[DOMAIN][entry.entry_id]
    )

    known_ids: set[str] = set()
    known_category_ids: set[str] = set()
    budget_added = False

    @callback
    def _sync_entities() -> None:
        nonlocal budget_added
        new_entities: list[SensorEntity] = []

        accounts = coordinator.data.get("accounts", {})
        new_ids = set(accounts) - known_ids
        if new_ids:
            known_ids.update(new_ids)
            new_entities.extend(
                SureSensor(coordinator, entry, acc_id) for acc_id in new_ids
            )

        if not budget_added and coordinator.data.get("budget"):
            budget_added = True
            new_entities.extend(
                SureBudgetSensor(coordinator, entry, field, label, key)
                for field, label, key in BUDGET_SENSORS
            )

        budget_categories = coordinator.data.get("budget_categories", {})
        new_cat_ids = set(budget_categories) - known_category_ids
        if new_cat_ids:
            known_category_ids.update(new_cat_ids)
            new_entities.extend(
                SureBudgetCategorySensor(coordinator, entry, cat_id)
                for cat_id in new_cat_ids
            )

        if new_entities:
            async_add_entities(new_entities)

    _sync_entities()
    entry.async_on_unload(coordinator.async_add_listener(_sync_entities))


class SureSensor(CoordinatorEntity[SureDataUpdateCoordinator], SensorEntity):
    """Sensor representing a Sure account balance."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_suggested_display_precision = 2

    def __init__(
        self,
        coordinator: SureDataUpdateCoordinator,
        entry: ConfigEntry,
        account_id: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.account_id = account_id
        self._attr_unique_id = f"sure_{account_id}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Sure Finances Display",
            configuration_url=coordinator.client.url,
        )

    @property
    def _account(self) -> dict[str, Any]:
        """Return the account dictionary."""
        return self.coordinator.data.get("accounts", {}).get(self.account_id, {})

    @property
    def name(self) -> str:
        """Return the account name."""
        return self._account.get("name", "Account")

    @property
    def native_value(self) -> float | None:
        """Return account balance from balance_cents."""
        cents = self._account.get("balance_cents")
        return round(cents / 100.0, 2) if cents is not None else None

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the currency."""
        return self._account.get("currency")

    @property
    def available(self) -> bool:
        """Return True if account is available in coordinator data."""
        return super().available and self.account_id in self.coordinator.data.get(
            "accounts", {}
        )


class SureBudgetSensor(CoordinatorEntity[SureDataUpdateCoordinator], SensorEntity):
    """Sensor representing a current-month Sure budget metric."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_suggested_display_precision = 2

    def __init__(
        self,
        coordinator: SureDataUpdateCoordinator,
        entry: ConfigEntry,
        field: str,
        label: str,
        key: str,
    ) -> None:
        """Initialize the budget sensor."""
        super().__init__(coordinator)
        self._field = field
        self._attr_name = label
        self._attr_unique_id = f"sure_budget_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Sure Finances Display",
            configuration_url=coordinator.client.url,
        )

    @property
    def _budget(self) -> dict[str, Any]:
        """Return the current budget dictionary."""
        return self.coordinator.data.get("budget") or {}

    @property
    def native_value(self) -> float | None:
        """Return budget value converted from cents."""
        cents = self._budget.get(self._field)
        return round(cents / 100.0, 2) if cents is not None else None

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the currency."""
        return self._budget.get("currency")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose budget period metadata as attributes."""
        budget = self._budget
        attrs: dict[str, Any] = {
            "month": budget.get("name"),
            "start_date": budget.get("start_date"),
            "end_date": budget.get("end_date"),
        }
        if self._field == "actual_spending_cents":
            budgeted = budget.get("budgeted_spending_cents")
            actual = budget.get("actual_spending_cents")
            if budgeted and budgeted > 0 and actual is not None:
                attrs["percent_spent"] = round((actual / budgeted) * 100.0, 1)
        return attrs

    @property
    def available(self) -> bool:
        """Return True if current budget data is present."""
        return super().available and bool(self.coordinator.data.get("budget"))


class SureBudgetCategorySensor(CoordinatorEntity[SureDataUpdateCoordinator], SensorEntity):
    """Sensor representing actual monthly spending for a budgeted category."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_suggested_display_precision = 2

    def __init__(
        self,
        coordinator: SureDataUpdateCoordinator,
        entry: ConfigEntry,
        category_id: str,
    ) -> None:
        """Initialize the budget category sensor."""
        super().__init__(coordinator)
        self._category_id = category_id
        self._attr_unique_id = f"sure_budget_category_{category_id}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Sure Finances Display",
            configuration_url=coordinator.client.url,
        )

    @property
    def _bc(self) -> dict[str, Any]:
        """Return the budget category dictionary."""
        return self.coordinator.data.get("budget_categories", {}).get(
            self._category_id, {}
        )

    @property
    def name(self) -> str:
        """Return the category sensor name."""
        cat_name = self._bc.get("category", {}).get("name", "Category")
        return f"Budget {cat_name}"

    @property
    def native_value(self) -> float | None:
        """Return actual spending for the category in major currency units."""
        cents = self._bc.get("actual_spending_cents")
        return round(cents / 100.0, 2) if cents is not None else None

    @property
    def native_unit_of_measurement(self) -> str | None:
        """Return the currency."""
        return self._bc.get("currency")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose budgeted, available, and percent_spent for wall-panel bars."""
        bc = self._bc
        budget = self.coordinator.data.get("budget") or {}
        budgeted_cents = bc.get("budgeted_spending_cents")
        actual_cents = bc.get("actual_spending_cents")
        available_cents = bc.get("available_to_spend_cents")
        rolled_cents = bc.get("rolled_over_amount_cents")

        attrs: dict[str, Any] = {
            "category": bc.get("category", {}).get("name"),
            "month": budget.get("name"),
            "color": bc.get("category", {}).get("color"),
            "budgeted": round(budgeted_cents / 100.0, 2) if budgeted_cents is not None else None,
            "available": round(available_cents / 100.0, 2) if available_cents is not None else None,
            "rolled_over": round(rolled_cents / 100.0, 2) if rolled_cents is not None else None,
        }
        if budgeted_cents and budgeted_cents > 0 and actual_cents is not None:
            attrs["percent_spent"] = round((actual_cents / budgeted_cents) * 100.0, 1)
        return attrs

    @property
    def available(self) -> bool:
        """Return True if category budget data is present."""
        return super().available and self._category_id in self.coordinator.data.get(
            "budget_categories", {}
        )
