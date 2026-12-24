"""HTTP access shared by the providers."""

from typing import Any

import httpx

from app.data.providers.base import ProviderError


def create_http_client() -> httpx.Client:
    # retries repeats only failed connections, never requests that reached the server.
    return httpx.Client(timeout=20, transport=httpx.HTTPTransport(retries=2))


def get_json(
    client: httpx.Client, url: str, *, headers: dict[str, str] | None = None
) -> dict[str, Any] | None:
    """Download a JSON object. Return None when it does not exist (HTTP 404)."""
    try:
        response = client.get(url, headers=headers)
    except httpx.HTTPError as error:
        raise ProviderError(f"Could not reach {url} ({type(error).__name__})") from error

    if response.status_code == 404:
        return None
    if response.status_code in (400, 401, 403):
        raise ProviderError(
            f"{url} refused the request (HTTP {response.status_code}). "
            "Check the API key and what your plan includes."
        )
    if response.status_code == 429:
        raise ProviderError(f"{url} received too many requests. Wait a minute and try again.")
    if response.status_code != 200:
        raise ProviderError(f"{url} answered with HTTP {response.status_code}")

    try:
        data = response.json()
    except ValueError as error:
        raise ProviderError(f"{url} did not return valid JSON") from error
    if not isinstance(data, dict):
        raise ProviderError(f"{url} returned an unexpected JSON structure")
    return data
