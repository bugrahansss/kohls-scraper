"""Offline tests. Fixtures use fictional data only (see tests/make_fixtures.py)."""

from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from kohls_scraper import (
    DETAIL_FIELDS,
    PRODUCT_FIELDS,
    KohlsScraper,
    ScrapeError,
    catalog_url,
    parse_catalog,
    parse_product,
    product_url,
)

FIX = Path(__file__).parent / "fixtures"


def read(name):
    return (FIX / name).read_text(encoding="utf-8")


def test_catalog_page():
    page = parse_catalog(read("catalog_page.html"))
    assert page["title"] == "Men's Jeans" and page["product_count"] == 3 and page["page_size"] == 120
    rows = page["products"]
    assert [r["id"] for r in rows] == ["1000001", "1000002", "1000003", "1000004"]
    assert list(rows[0]) == PRODUCT_FIELDS
    jeans, ad, relaxed, slim = rows
    assert jeans["regular_price_min"] == 59.99 and jeans["sale_price_min"] == 41.99 and jeans["percent_off"] == 30
    assert jeans["best_seller"] and jeans["color_count"] == 3 and jeans["colors"] == "Dark Wash | Light Wash | Black"
    assert jeans["url"] == "https://www.kohls.com/product/prd-1000001/example-1000001.jsp"
    assert jeans["image_url"] == "https://media.example.com/1000001_Blue"
    assert ad["sponsored"] and not jeans["sponsored"]
    assert relaxed["regular_price_max"] == 64.99 and relaxed["price_label"] == "sale+regular"
    assert slim["sale_price_min"] is None and slim["percent_off"] is None and slim["rating"] is None


def test_facets_skip_applied_filters():
    facets = parse_catalog(read("catalog_page.html"))["facets"]
    assert set(facets) == {"Brand", "Price"}  # "Product: Jeans" is already applied (count 0)
    assert facets["Price"][0] == {"value": "$25 to $50", "count": 2,
                                  "cn": "Gender:Mens+Product:Jeans+Price:%2425%20to%20%2450"}


def test_product_page():
    d = parse_product(read("product_page.html"))
    assert list(d) == DETAIL_FIELDS
    assert d["title"] == "Men's Examplewear Straight Jeans" and d["brand"] == "Examplewear"
    assert (d["regular_price_min"], d["sale_price_min"], d["lowest_price"]) == (59.99, 41.99, 35.69)
    assert d["percent_off"] == 41 and d["kohls_cash_earned"] == 10
    assert d["rating"] == 4.4 and d["review_count"] == 812 and d["recommended_percent"] == 91
    assert d["colors"] == "Dark Wash | Black" and d["sizes"] == "30X32 | 32X32 | 34X32 | 36X30"
    assert d["sku_count"] == 8 and d["skus_in_stock"] == 6
    assert d["category_path"] == "Mens > Clothing > Jeans"
    assert d["description"] == "Classic straight jeans in stretch denim.\n5-pocket\nZip fly"


def test_blocked_page_rejected():
    with pytest.raises(ValueError):
        parse_catalog(read("blocked_page.html"))
    with pytest.raises(ValueError):
        parse_product(read("blocked_page.html"))


def test_catalog_url_drops_disallowed_params():
    url = catalog_url("https://www.kohls.com/catalog/mens-jeans.jsp?CN=Gender:Mens+Product:Jeans&BL=y&WS=120&S=4")
    q = parse_qs(urlparse(url).query)
    assert q == {"CN": ["Gender:Mens Product:Jeans"]} and "WS=" not in url and "+Product" in url
    assert catalog_url("Gender:Mens+Brand:Levi%27s") == "https://www.kohls.com/catalog.jsp?CN=Gender:Mens+Brand:Levi%27s"
    with pytest.raises(ValueError):
        catalog_url("https://www.kohls.com/search.jsp?search=jeans")
    assert product_url("5178") == "https://www.kohls.com/product/prd-5178/product.jsp"
    with pytest.raises(ValueError):
        product_url("not-an-id")


class FakeResponse:
    def __init__(self, status, text):
        self.status_code, self.content = status, text.encode("utf-8")


class FakeSession:
    """Serves the fixture catalog for every catalog URL, with sub-pages per facet."""

    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url, params=None, timeout=None):
        target = params["url"]
        self.calls.append(target)
        if "/product/" in target:
            return FakeResponse(200, read("product_page.html"))
        for key, page in self.pages.items():
            if key in target:
                return FakeResponse(200, page)
        return FakeResponse(200, self.pages["first"])


def renumbered(ids, count):
    base = read("catalog_page.html")
    for old, new in zip(["1000001", "1000003", "1000004"], ids):
        base = base.replace(old, new)
    return base.replace('[0, 3]', f'[0, {count}]', 2)


def test_category_splits_by_cheapest_facet():
    first = read("catalog_page.html").replace('[0, 3]', '[0, 5]', 2)  # 5 products, 3 on the page
    pages = {"first": first,
             "Price:%2425": renumbered(["1000001", "2000001", "2000002"], 2),
             "Price:%2450": renumbered(["1000003", "2000003", "1000004"], 1)}
    session = FakeSession(pages)
    rows = KohlsScraper(token="x", delay=0, session=session).category("Gender:Mens+Product:Jeans")
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids)) == 6 and "1000002" not in ids  # each once, sponsored tile skipped
    assert len(session.calls) == 3 and all("Price:" in c for c in session.calls[1:])
    assert all("WS=" not in c for c in session.calls)


def test_category_first_page_only_and_max():
    session = FakeSession({"first": read("catalog_page.html").replace('[0, 3]', '[0, 500]', 2)})
    scraper = KohlsScraper(token="x", delay=0, session=session)
    assert len(scraper.category("Gender:Mens", max_requests=1)) == 3 and len(session.calls) == 1
    assert len(scraper.category("Gender:Mens", max_products=2)) == 2


def test_product_by_id():
    d = KohlsScraper(token="x", delay=0, session=FakeSession({})).product("1000001")
    assert d["id"] == "1000001"


def test_errors():
    class Bad:
        calls = 0

        def get(self, url, params=None, timeout=None):
            Bad.calls += 1
            return FakeResponse(403, read("blocked_page.html"))

    with pytest.raises(ScrapeError) as err:
        KohlsScraper(token="x", delay=0, retries=2, session=Bad()).fetch("https://www.kohls.com/")
    assert err.value.status_code == 403 and Bad.calls == 1


def test_token_required(monkeypatch):
    monkeypatch.delenv("SCRAPEDO_TOKEN", raising=False)
    with pytest.raises(ValueError):
        KohlsScraper()
