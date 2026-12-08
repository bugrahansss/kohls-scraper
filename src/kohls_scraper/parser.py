"""Parse Kohl's catalog and product pages.

Kohl's renders its pages with Astro. Every interactive piece of the page is an
``<astro-island>`` element whose ``props`` attribute holds the data as
HTML-escaped JSON, with each value wrapped as ``[type, value]`` (0 = plain value
or object, 1 = array). The catalog grid lives in the island whose props carry
``catalogData``; the product page in the island whose props carry ``product``.
"""

from __future__ import annotations

import html as htmllib
import json
import re
from typing import Any, Dict, Iterator, List, Optional, Tuple
from urllib.parse import parse_qsl, quote, urlencode, urlparse, urlunparse

BASE = "https://www.kohls.com"

PRODUCT_FIELDS = [
    "id", "title", "regular_price_min", "regular_price_max", "sale_price_min", "sale_price_max",
    "price_label", "percent_off", "rating", "review_count", "colors", "color_count", "best_seller",
    "sponsored", "ship_available", "pickup_available", "url", "image_url",
]

DETAIL_FIELDS = [
    "id", "title", "brand", "status", "regular_price_min", "regular_price_max", "sale_price_min",
    "sale_price_max", "lowest_price", "percent_off", "kohls_cash_earned", "rating", "review_count",
    "recommended_percent", "best_seller", "top_rated", "is_new", "colors", "sizes", "sku_count",
    "skus_in_stock", "category_path", "description", "return_policy", "image_url", "url",
]

# Query parameters Kohl's robots.txt disallows on catalog URLs (pagination, sort,
# search and tracking). The scraper never sends them.
BLOCKED_PARAMS = {"WS", "S", "BL", "searchTerm", "sortfilter"}


def _revive(value: Any) -> Any:
    if isinstance(value, list) and len(value) == 2 and isinstance(value[0], int):
        kind, inner = value
        if kind == 0:
            return {k: _revive(v) for k, v in inner.items()} if isinstance(inner, dict) else inner
        if kind == 1:
            return [_revive(v) for v in inner]
        return inner
    if isinstance(value, dict):
        return {k: _revive(v) for k, v in value.items()}
    return value


def islands(page: str) -> Iterator[Tuple[str, Any]]:
    """Yield (component name, decoded props) for every astro-island on the page."""
    for match in re.finditer(r"<astro-island\b([^>]*)>", page):
        attrs = match.group(1)
        props = re.search(r'\sprops="([^"]*)"', attrs)
        if not props:
            continue
        comp = re.search(r'component-url="[^"]*/([A-Za-z0-9_]+)\.[^"]*"', attrs)
        try:
            data = _revive(json.loads(htmllib.unescape(props.group(1))))
        except ValueError:
            continue
        yield (comp.group(1) if comp else ""), data


def _find(page: str, key: str) -> Optional[dict]:
    for _, props in islands(page):
        if isinstance(props, dict) and isinstance(props.get(key), dict):
            return props[key]
    return None


def _text(fragment: Optional[str]) -> str:
    if not fragment:
        return ""
    fragment = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", fragment)
    fragment = re.sub(r"(?i)<br\s*/?>|</li>|</p>", "\n", fragment)
    fragment = htmllib.unescape(re.sub(r"<[^>]+>", " ", fragment))
    lines = [re.sub(r"[ \t\xa0]+", " ", line).strip() for line in fragment.split("\n")]
    return "\n".join(line for line in lines if line)


def _money(value: Any) -> Optional[float]:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        digits = re.sub(r"[^\d.]", "", value)
        return float(digits) if digits else None
    return None


def _range(block: Optional[dict]) -> Tuple[Optional[float], Optional[float]]:
    block = block or {}
    low, high = _money(block.get("minPrice")), _money(block.get("maxPrice"))
    return low, (high if high is not None else low)


def _percent_off(regular: Optional[float], sale: Optional[float]) -> Optional[int]:
    if regular and sale and sale < regular:
        return round((regular - sale) / regular * 100)
    return None


def absolute(url: str) -> str:
    return url if url.startswith("http") else BASE + url


def catalog_url(url_or_cn: str) -> str:
    """A catalog page URL with only the parameters robots.txt allows.

    Accepts a full catalog URL or a bare ``CN`` value such as
    ``Gender:Mens+Product:Jeans``.
    """
    value = url_or_cn.strip()
    if not value.startswith("http") and not value.startswith("/"):
        return f"{BASE}/catalog.jsp?CN={quote(value, safe=':+%')}"
    parts = urlparse(absolute(value))
    if "/search" in parts.path:
        raise ValueError("Kohl's robots.txt disallows search pages; use a /catalog/ URL instead.")
    if not parts.path.startswith("/catalog"):
        raise ValueError(f"Not a Kohl's catalog URL: {url_or_cn}")
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in BLOCKED_PARAMS]
    return urlunparse(parts._replace(scheme="https", netloc="www.kohls.com",
                                     query=urlencode(query, safe=":+%'"), fragment=""))


def product_url(id_or_url: str) -> str:
    value = str(id_or_url).strip()
    if value.startswith("http") or value.startswith("/"):
        return absolute(value).split("#")[0]
    if not value.isdigit():
        raise ValueError(f"Not a Kohl's product id or URL: {id_or_url}")
    return f"{BASE}/product/prd-{value}/product.jsp"


def parse_catalog(page: str) -> Dict[str, Any]:
    """Products, total count and facet values of a catalog page."""
    data = _find(page, "catalogData")
    if data is None:
        raise ValueError("No catalog data on the page (blocked, or not a catalog page).")
    products = [_product_row(p) for p in data.get("products") or []]
    facets: Dict[str, List[dict]] = {}
    for dim in data.get("dimensions") or []:
        values = []
        for v in dim.get("dimensionValues") or []:
            cn = v.get("ID") or ""
            # Values that remove a filter already applied come with count 0.
            if v.get("productCount"):
                values.append({"value": v.get("name"), "count": v.get("productCount"), "cn": cn})
        if values:
            facets[dim.get("name") or dim.get("label") or ""] = values
    return {
        "title": data.get("h1tag") or "",
        "product_count": data.get("productCount") or 0,
        "page_size": data.get("limit") or len(products),
        "total_pages": data.get("totalPages") or 1,
        "category_path": data.get("pageCategories") or "",
        "url": absolute(data.get("pageURL") or ""),
        "products": products,
        "facets": facets,
    }


def _product_row(p: dict) -> Dict[str, Any]:
    price = (p.get("prices") or [{}])[0] or {}
    reg_lo, reg_hi = _range(price.get("regularPrice"))
    sale_lo, sale_hi = _range(price.get("salePrice"))
    rating = p.get("rating") or {}
    colors = [c for c in (p.get("availableColr") or []) if c]
    icons = p.get("valueAddedIcons") or []
    url = absolute(p.get("seoURL") or f"/product/prd-{p.get('webID')}/product.jsp")
    return {
        "id": str(p.get("webID") or ""),
        "title": htmllib.unescape(p.get("productTitle") or ""),
        "regular_price_min": reg_lo,
        "regular_price_max": reg_hi,
        "sale_price_min": sale_lo,
        "sale_price_max": sale_hi,
        "price_label": price.get("priceLabel") or "",
        "percent_off": _percent_off(reg_lo, sale_lo),
        "rating": rating.get("avgRating"),
        "review_count": rating.get("count"),
        "colors": " | ".join(colors),
        "color_count": len(colors),
        "best_seller": "best_seller" in icons,
        "sponsored": bool(p.get("sponsoredData")),
        "ship_available": bool(p.get("isAvailableforShip")),
        "pickup_available": bool(p.get("isAvailableforPickUp")),
        "url": url,
        "image_url": ((p.get("image") or {}).get("url") or "").split("?")[0],
    }


def _size_key(size: str):
    return (0, float(size)) if re.fullmatch(r"\d+(\.\d+)?", size) else (1, size)


def parse_product(page: str, url: str = "") -> Dict[str, Any]:
    """Price, rating, colours, sizes, stock and description of a product page."""
    p = _find(page, "product")
    if p is None or not p.get("webID"):
        raise ValueError("No product data on the page (blocked, or not a product page).")
    price = p.get("price") or {}
    reg_lo, reg_hi = _range(price.get("regularPrice"))
    sale_lo, sale_hi = _range(price.get("salePrice"))
    lowest, _ = _range(price.get("lowestApplicablePrice"))
    skus = p.get("SKUS") or []
    colors, sizes = [], []
    for sku in skus:
        if sku.get("color") and sku["color"] not in colors:
            colors.append(sku["color"])
        if sku.get("size") and sku["size"] not in sizes:
            sizes.append(sku["size"])
    in_stock = sum(1 for s in skus if (s.get("availability") or "").lower() == "in stock")
    desc = p.get("description") or {}
    description = _text(desc.get("shortDescription") if isinstance(desc, dict) else desc)
    crumbs = [b.get("name") for b in p.get("breadcrumbs") or [] if b.get("name")]
    kc = ((price.get("kohlsCash") or {}).get("kcEarned") or {}).get("min")
    rating = p.get("avgRating")
    images = p.get("images") or [{}]
    return {
        "id": str(p.get("webID")),
        "title": htmllib.unescape(p.get("productTitle") or ""),
        "brand": p.get("brand") or "",
        "status": p.get("productStatus") or "",
        "regular_price_min": reg_lo,
        "regular_price_max": reg_hi,
        "sale_price_min": sale_lo,
        "sale_price_max": sale_hi,
        "lowest_price": lowest,
        "percent_off": _percent_off(reg_lo, lowest or sale_lo),
        "kohls_cash_earned": kc,
        "rating": float(rating) if rating not in (None, "") else None,
        "review_count": p.get("ratingCount"),
        "recommended_percent": p.get("recommendedPercentage"),
        "best_seller": bool(p.get("bestSeller")),
        "top_rated": bool(p.get("topRated")),
        "is_new": bool(p.get("isNew")),
        "colors": " | ".join(colors),
        "sizes": " | ".join(sorted(sizes, key=_size_key)),
        "sku_count": len(skus),
        "skus_in_stock": in_stock,
        "category_path": " > ".join(crumbs),
        "description": description,
        "return_policy": p.get("returnPolicy") or "",
        "image_url": ((images[0] or {}).get("url") or "").split("?")[0],
        "url": p.get("productURL") or url,
    }
