"""HTTP client for one Byte City server (Test Runner or Evaluator).

Maps the city's errors to exceptions the engine can act on (API reference §8):
- `BankUnavailable` (503): the request did not happen, safe to retry.
- `BankTimeout` (504): it may or may not have happened; never resend blindly (plan R4).
- `CityRequestError`: any other 4xx, with the city's fixed `error` code.
"""

import asyncio
from typing import Any

import httpx

from app.city.limiter import LimiterRegistry
from app.config import CitySource, get_settings
from app.log import get_logger

log = get_logger(__name__)

_RATE_LIMIT_RETRIES = 5


class CityError(Exception):
    def __init__(self, status: int, error: str, message: str = "", body: dict | None = None):
        super().__init__(f"{status} {error}: {message}")
        self.status = status
        self.error = error
        self.message = message
        self.body = body or {}


class BankUnavailable(CityError):
    """503: the bank is down and the request did not happen."""


class BankTimeout(CityError):
    """504: the bank did not answer; the request may or may not have worked."""


class CityRequestError(CityError):
    """Any other error answer from the city."""


class CityClient:
    def __init__(self, source: CitySource, limiters: LimiterRegistry, timeout: float) -> None:
        self.source = source
        self._limiters = limiters
        self._http = httpx.AsyncClient(
            base_url=source.url,
            headers={"Authorization": f"Bearer {source.key}"},
            timeout=timeout,
            follow_redirects=False,
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def request(
        self,
        method: str,
        path: str,
        *,
        run_id: str | None = None,
        json: dict | None = None,
        params: dict | None = None,
        idempotency_key: str | None = None,
    ) -> Any:
        """Send one request under the run's rate limit. `path` starts with `/v1/`."""
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else None
        limiter = self._limiters.for_key(f"{self.source.source_id}:{run_id or '-'}")
        for attempt in range(_RATE_LIMIT_RETRIES + 1):
            await limiter.acquire()
            try:
                response = await self._http.request(
                    method, path, json=json, params=params, headers=headers
                )
            except httpx.TimeoutException as exc:
                raise BankTimeout(504, "NETWORK_TIMEOUT", str(exc)) from exc
            except httpx.TransportError as exc:
                raise BankUnavailable(503, "NETWORK_ERROR", str(exc)) from exc
            if response.status_code == 429 and attempt < _RATE_LIMIT_RETRIES:
                await asyncio.sleep(0.5 * (attempt + 1))
                continue
            return self._parse(response)
        raise AssertionError("unreachable")

    async def get(self, path: str, *, run_id: str | None = None, params: dict | None = None) -> Any:
        return await self.request("GET", path, run_id=run_id, params=params)

    async def post(
        self,
        path: str,
        body: dict,
        *,
        run_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> Any:
        return await self.request(
            "POST", path, run_id=run_id, json=body, idempotency_key=idempotency_key
        )

    async def get_bytes(self, path: str, *, run_id: str | None = None) -> bytes:
        """Download a file. Only city paths are allowed, never a full URL (risk S9)."""
        if not path.startswith("/v1/") or "://" in path:
            raise ValueError(f"Refusing to fetch a path outside the city API: {path!r}")
        await self._limiters.for_key(f"{self.source.source_id}:{run_id or '-'}").acquire()
        response = await self._http.get(path)
        if response.status_code >= 400:
            self._parse(response)
        return response.content

    @staticmethod
    def _parse(response: httpx.Response) -> Any:
        if response.status_code < 300:
            return response.json() if response.content else {}
        try:
            body = response.json()
        except ValueError:
            body = {"error": "UNKNOWN", "message": response.text[:200]}
        error = body.get("error", "UNKNOWN")
        message = body.get("message", "")
        if response.status_code == 503:
            raise BankUnavailable(503, error, message, body)
        if response.status_code == 504:
            raise BankTimeout(504, error, message, body)
        raise CityRequestError(response.status_code, error, message, body)


class CityClients:
    """One client per configured source, shared by the whole process."""

    def __init__(self) -> None:
        settings = get_settings()
        self._limiters = LimiterRegistry(settings.city_requests_per_second)
        self._clients = {
            source.source_id: CityClient(source, self._limiters, settings.city_timeout_seconds)
            for source in settings.city_sources()
        }

    def for_source(self, source_id: str) -> CityClient:
        return self._clients[source_id]

    async def close(self) -> None:
        for client in self._clients.values():
            await client.close()
