import httpx


class CatalogUnavailable(Exception):
    pass


class CatalogClient:
    """Calls the catalog service over HTTP. Short timeout so a slow catalog cannot hang the orders service."""

    def __init__(self, base_url: str, transport: httpx.BaseTransport | None = None) -> None:
        self._client = httpx.Client(base_url=base_url, timeout=3.0, transport=transport)

    def get_product(self, product_id: int) -> dict | None:
        try:
            res = self._client.get(f"/products/{product_id}")
        except httpx.HTTPError as e:
            raise CatalogUnavailable(str(e)) from e
        if res.status_code == 404:
            return None
        if res.status_code != 200:
            raise CatalogUnavailable(f"catalog answered {res.status_code}")
        return res.json()
