"""Fetch Kohl's pages through the Scrape.do API.

Kohl's sits behind Akamai bot protection: a plain ``requests`` call gets HTTP 403.
Through Scrape.do the full server-rendered page comes back (HTTP 200, 10 credits,
3 to 5 seconds), no browser rendering needed.

Kohl's robots.txt disallows the ``WS=`` pagination parameter and the search
pages, so a catalog page is read once (up to 120 products) and larger categories
are covered by splitting them into facet values (price bands, brands, sizes),
each of which fits on one page.
"""

from __future__ import annotations

import os
import time
from typing import Dict, Iterator, List, Optional, Sequence

import requests

from .parser import BASE, catalog_url, parse_catalog, parse_product, product_url

API_URL = "https://api.scrape.do/"
TOKEN_ENV = "SCRAPEDO_TOKEN"
DEFAULT_SPLIT: Sequence[str] = ()  # empty: any facet


class ScrapeError(RuntimeError):
    """Raised when a page cannot be fetched."""

    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


class KohlsScraper:
    """Catalog and product pages from Kohl's.

    >>> scraper = KohlsScraper(token="YOUR_SCRAPEDO_TOKEN")
    >>> jeans = scraper.category("https://www.kohls.com/catalog/mens-jeans-bottoms-clothing.jsp?CN=Gender:Mens+Product:Jeans+Category:Bottoms+Department:Clothing")
    """

    def __init__(
        self,
        token: Optional[str] = None,
        delay: float = 1.0,
        timeout: float = 120.0,
        retries: int = 2,
        session: Optional[requests.Session] = None,
    ):
        self.token = token or os.environ.get(TOKEN_ENV, "")
        if not self.token:
            raise ValueError(f"A Scrape.do API token is required. Pass token=... or set {TOKEN_ENV}.")
        self.delay = max(0.0, delay)
        self.timeout = timeout
        self.retries = max(0, retries)
        self.session = session or requests.Session()
        self.requests = 0
        self._last = 0.0

    def fetch(self, url: str) -> str:
        """Return the HTML of ``url``. Anything but a 200 is an error."""
        params = {"token": self.token, "url": url}
        last_error: Optional[ScrapeError] = None
        for attempt in range(self.retries + 1):
            wait = self.delay - (time.monotonic() - self._last)
            if self._last and wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            self.requests += 1
            try:
                response = self.session.get(API_URL, params=params, timeout=self.timeout)
            except requests.RequestException as exc:
                last_error = ScrapeError(f"Request failed: {exc}")
            else:
                if response.status_code == 200 and response.content:
                    # The API sends no charset, so requests would guess Latin-1;
                    # Kohl's pages are UTF-8.
                    return response.content.decode("utf-8", errors="replace")
                last_error = ScrapeError(f"Request failed with status {response.status_code}", response.status_code)
                if 400 <= response.status_code < 500 and response.status_code != 429:
                    break
            if attempt < self.retries:
                time.sleep(2 * (attempt + 1))
        assert last_error is not None
        raise last_error

    def catalog_page(self, url_or_cn: str) -> Dict:
        """One catalog page: up to 120 products, the total count and the facets."""
        return parse_catalog(self.fetch(catalog_url(url_or_cn)))

    def iter_category(
        self,
        url_or_cn: str,
        max_products: int = 0,
        split_by: Sequence[str] = DEFAULT_SPLIT,
        max_requests: int = 50,
        include_sponsored: bool = False,
    ) -> Iterator[dict]:
        """Every product of a category, each once.

        The first page holds up to 120 products. When the category has more,
        it is split by the facet that covers it in the fewest pages (for
        example "Size Range": Regular and Big & Tall), and any value still over
        120 products is split again by another facet, until every product has
        been seen, ``max_products`` is reached or ``max_requests`` pages have
        been read. ``split_by`` limits the facets that may be used. Sponsored
        tiles are skipped unless ``include_sponsored``.
        """
        seen = set()
        budget = {"left": max(1, max_requests)}
        state = {"count": 0}

        def take(page: Dict) -> Iterator[dict]:
            for row in page["products"]:
                if row["sponsored"] and not include_sponsored:
                    continue
                if row["id"] in seen:
                    continue
                seen.add(row["id"])
                state["count"] += 1
                yield row

        def full() -> bool:
            return bool(max_products) and state["count"] >= max_products

        def read(cn_or_url: str) -> Optional[Dict]:
            if budget["left"] <= 0:
                return None
            budget["left"] -= 1
            return self.catalog_page(cn_or_url)

        first = read(url_or_cn)
        assert first is not None
        total = first["product_count"]
        for row in take(first):
            yield row
            if full():
                return

        def covered() -> bool:
            return len(seen) >= total

        def pick(page: Dict, used: Sequence[str]) -> Optional[str]:
            """The facet that covers the page in the fewest requests."""
            size = page["page_size"] or 120
            best, best_cost = None, None
            for dim, values in page["facets"].items():
                if dim in used or (split_by and dim not in split_by):
                    continue
                counts = [v["count"] for v in values]
                if sum(counts) < page["product_count"]:
                    continue
                cost = len(counts) + 10 * sum(1 for c in counts if c > size)
                if best_cost is None or cost < best_cost:
                    best, best_cost = dim, cost
            if best is None:  # no facet covers everything: take the widest one
                options = [(sum(v["count"] for v in vals), dim) for dim, vals in page["facets"].items()
                           if dim not in used and (not split_by or dim in split_by)]
                best = max(options)[1] if options else None
            return best

        def split(page: Dict, used: List[str]) -> Iterator[dict]:
            dim = pick(page, used)
            if dim is None:
                return
            size = page["page_size"] or 120
            for facet in sorted(page["facets"][dim], key=lambda v: v["count"]):
                if covered() or full() or budget["left"] <= 0:
                    return
                sub = read(facet["cn"])
                if sub is None:
                    return
                yield from take(sub)
                if sub["product_count"] > size:
                    yield from split(sub, used + [dim])

        if total > len(first["products"]):
            for row in split(first, []):
                yield row
                if full():
                    return

    def category(self, url_or_cn: str, max_products: int = 0, **options) -> List[dict]:
        return list(self.iter_category(url_or_cn, max_products, **options))

    def product(self, id_or_url) -> dict:
        """Prices, rating, colours, sizes, stock and description of one product."""
        url = product_url(id_or_url)
        return parse_product(self.fetch(url), url)
