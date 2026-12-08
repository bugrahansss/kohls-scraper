"""Scrape Kohl's product listings (prices, ratings, colours) and product pages with Python."""

from .client import KohlsScraper, ScrapeError
from .parser import DETAIL_FIELDS, PRODUCT_FIELDS, catalog_url, islands, parse_catalog, parse_product, product_url

__version__ = "0.1.0"

__all__ = [
    "KohlsScraper",
    "ScrapeError",
    "DETAIL_FIELDS",
    "PRODUCT_FIELDS",
    "catalog_url",
    "islands",
    "parse_catalog",
    "parse_product",
    "product_url",
]
