"""Build the fictional fixture pages in the same Astro island format Kohl's uses.

Run once: python tests/make_fixtures.py. All names, prices and IDs are made up.
"""

import html
import json
from pathlib import Path

OUT = Path(__file__).parent / "fixtures"


def enc(value):
    if isinstance(value, list):
        return [1, [enc(v) for v in value]]
    if isinstance(value, dict):
        return [0, {k: enc(v) for k, v in value.items()}]
    return [0, value]


def island(component, props):
    data = html.escape(json.dumps({k: enc(v) for k, v in props.items()}), quote=True)
    return (f'<astro-island uid="x" component-url="/_astro/{component}.AbC123.js" '
            f'props="{data}" ssr client="load"></astro-island>\n')


def price(reg, sale=None, label=None, reg_max=None):
    return [{"regularPrice": {"minPrice": reg, "maxPrice": reg_max},
             "salePrice": {"minPrice": sale, "maxPrice": None} if sale else {"minPrice": None, "maxPrice": None},
             "priceLabel": label}]


def tile(wid, title, reg, sale=None, label=None, rating=None, count=None, colors=(), sponsored=False,
         best=False, reg_max=None):
    return {
        "webID": wid, "productTitle": title,
        "image": {"url": f"https://media.example.com/{wid}_Blue?wid=180&hei=180"},
        "prices": price(reg, sale, label, reg_max),
        "rating": {"avgRating": rating, "count": count},
        "availableColr": list(colors),
        "valueAddedIcons": ["best_seller"] if best else [],
        "seoURL": f"/product/prd-{wid}/example-{wid}.jsp",
        "prodType": None if sponsored else "product",
        "sponsoredData": {"impressionTracker": "https://example.com/beacon"} if sponsored else None,
        "isAvailableforShip": True, "isAvailableforPickUp": not sponsored,
    }


def catalog():
    products = [
        tile("1000001", "Men's Examplewear Straight Jeans", 59.99, 41.99, "sale", 4.4, 812,
             ["Dark Wash", "Light Wash", "Black"], best=True),
        tile("1000002", "Men's Sample Co. Khaki Pants", 39.99, sponsored=True, rating=4.6, count=15),
        tile("1000003", "Men's Examplewear Relaxed Jeans", 54.99, 29.99, "sale+regular", 4.1, 97, ["Rinse"],
             reg_max=64.99),
        tile("1000004", "Men's Demo Denim Slim Jeans", 49.99, rating=None, count=0, colors=["Indigo", "Grey"]),
    ]
    dims = [
        {"name": "Brand", "dimensionValues": [
            {"name": "Examplewear", "productCount": 2, "ID": "Gender:Mens+Brand:Examplewear+Product:Jeans"},
            {"name": "Demo Denim", "productCount": 1, "ID": "Gender:Mens+Brand:Demo%20Denim+Product:Jeans"}]},
        {"name": "Product", "dimensionValues": [{"name": "Jeans", "productCount": 0, "ID": "Gender:Mens"}]},
        {"name": "Price", "dimensionValues": [
            {"name": "$25 to $50", "productCount": 2, "ID": "Gender:Mens+Product:Jeans+Price:%2425%20to%20%2450"},
            {"name": "$50 to $100", "productCount": 1, "ID": "Gender:Mens+Product:Jeans+Price:%2450%20to%20%24100"}]},
    ]
    data = {"h1tag": "Men's Jeans", "productCount": 3, "limit": 120, "totalPages": 1,
            "pageCategories": "root > Category > Jeans > Gender > Mens",
            "pageURL": "/catalog/mens-jeans.jsp?CN=Gender:Mens+Product:Jeans",
            "products": products, "dimensions": dims}
    return ("<!DOCTYPE html><html><head><title>Men's Jeans | Example</title></head><body>\n"
            + island("BrowseHeading", {"h1tag": "Men's Jeans", "productCount": 3})
            + island("index", {"catalogData": data, "channel": "desktop"})
            + "</body></html>\n")


def product():
    skus = []
    for color in ("Dark Wash", "Black"):
        for size in ("30X32", "32X32", "34X32", "36X30"):
            skus.append({"skuCode": f"{color[:2]}{size}", "color": color, "size": size,
                         "availability": "Out of Stock" if size == "36X30" else "In Stock"})
    p = {
        "webID": "1000001", "productTitle": "Men&#39;s Examplewear Straight Jeans", "productStatus": "In Stock",
        "productURL": "https://www.kohls.com/product/prd-1000001/example-1000001.jsp", "brand": "Examplewear",
        "avgRating": "4.4", "ratingCount": 812, "recommendedPercentage": 91, "bestSeller": True,
        "topRated": False, "isNew": False,
        "description": {"shortDescription": "Classic straight jeans in stretch denim.<br><br><ul><li>5-pocket</li>"
                                            "<li>Zip fly</li></ul><script>track()</script>"},
        "price": {"regularPrice": {"minPrice": 59.99, "maxPrice": None},
                  "salePrice": {"minPrice": 41.99, "maxPrice": None},
                  "lowestApplicablePrice": {"minPrice": 35.69, "maxPrice": None},
                  "kohlsCash": {"kcEarned": {"min": 10, "max": None}}},
        "images": [{"url": "https://media.example.com/1000001_Dark_Wash?wid=180"}],
        "breadcrumbs": [{"name": "Mens"}, {"name": "Clothing"}, {"name": "Jeans"}],
        "returnPolicy": "Free in-store returns for 90 days",
        "SKUS": skus,
    }
    return ("<!DOCTYPE html><html><head><title>Example product</title></head><body>\n"
            + island("ProductDetails", {"product": p, "serverSelectedColor": "Dark Wash"})
            + "</body></html>\n")


BLOCKED = ('<HTML><HEAD>\n<TITLE>Access Denied</TITLE>\n</HEAD><BODY>\n<H1>Access Denied</H1>\n'
           "You don't have permission to access this page on this server.<P>\n"
           "Reference&#32;&#35;18&#46;example</BODY>\n</HTML>\n")

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    (OUT / "catalog_page.html").write_text(catalog(), encoding="utf-8")
    (OUT / "product_page.html").write_text(product(), encoding="utf-8")
    (OUT / "blocked_page.html").write_text(BLOCKED, encoding="utf-8")
    print("fixtures written")
