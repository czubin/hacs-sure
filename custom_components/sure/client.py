"""API client for Sure."""
from __future__ import annotations

from typing import Any

import aiohttp


class SureError(Exception):
    """Generic Sure API error."""


class SureAuthError(SureError):
    """Authentication failed (invalid API key)."""


class SureConnectionError(SureError):
    """Connection or network error."""


class SureClient:

    def __init__(self, session: aiohttp.ClientSession, url: str, api_key: str) -> None:
        self.session = session
        self.url = url.rstrip("/")
        self.api_key = api_key

    @property
    def _headers(self) -> dict[str, str]:
        return {
            "X-Api-Key": self.api_key,
            "Accept": "application/json",
            "User-Agent": "HomeAssistant-Sure/1.1",
        }

    async def _get_json(self, path: str) -> dict[str, Any]:
        try:
            async with self.session.get(
                f"{self.url}{path}",
                headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp:
                if resp.status in (401, 403):
                    raise SureAuthError("Invalid or unauthorized API key")

                if resp.status != 200:
                    raise SureError(f"HTTP {resp.status}: {await resp.text()}")

                return await resp.json()

        except (aiohttp.ClientError, TimeoutError) as err:
            raise SureConnectionError(err) from err

    async def get_accounts(self) -> list[dict[str, Any]]:
        return (await self._get_json("/api/v1/accounts?per_page=50")).get("accounts", [])

    async def get_current_budget(self) -> dict[str, Any] | None:
        """Fetch the current month's budget summary, or None if unavailable."""
        budgets = (await self._get_json("/api/v1/budgets?per_page=25")).get("budgets", [])
        current = next((b for b in budgets if b.get("current")), None)
        if not current or not current.get("id"):
            return None
        return await self._get_json(f"/api/v1/budgets/{current['id']}")

    async def get_budget_categories(self, budget_id: str) -> list[dict[str, Any]]:
        """Fetch budgeted categories with actual/available amounts for a budget."""
        items = (
            await self._get_json(
                f"/api/v1/budget_categories?budget_id={budget_id}&per_page=100"
            )
        ).get("budget_categories", [])
        detailed: list[dict[str, Any]] = []
        for item in items:
            bc_id = item.get("id")
            if not bc_id or (item.get("budgeted_spending_cents") or 0) <= 0:
                continue
            detailed.append(await self._get_json(f"/api/v1/budget_categories/{bc_id}"))
        return detailed
