# kohls-scraper

[![PyPI](https://img.shields.io/pypi/v/kohls-scraper)](https://pypi.org/project/kohls-scraper/)
[![Python](https://img.shields.io/pypi/pyversions/kohls-scraper)](https://pypi.org/project/kohls-scraper/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A Python scraper for [Kohl's](https://www.kohls.com) product data. Two jobs:

- **Categories:** every product of a catalog URL with regular and sale price, percent off, rating and review count, colours, best-seller and sponsored flags, ship and pickup availability.
- **Product pages:** brand, stock status, regular, sale and lowest applicable price, Kohl's Cash earned, recommended %, every colour and size, SKU count and SKUs in stock, category path, description and return policy.

Output as Python dicts, JSON or CSV.

```bash
pip install kohls-scraper
```

## Why a plain request fails

Kohl's sits behind Akamai bot protection:

| Request | Status | Body |
| --- | --- | --- |
| `requests`, Chrome user agent | 403 | Akamai "Access Denied" page |
| Through Scrape.do | 200 | the full server-rendered page, about 4 seconds |

Pages are fetched through the [Scrape.do](https://scrape.do/?utm_source=github&utm_medium=readme&utm_campaign=kohls-scraper) API: 10 credits per page, no browser rendering needed. You need a Scrape.do API token; the free plan includes 1,000 credits a month.

## Where the data is

Kohl's pages are built with Astro. Each interactive part of the page is an `<astro-island>` element whose `props` attribute holds its data as HTML-escaped JSON, every value wrapped as `[type, value]` (0 = value or object, 1 = array). The catalog grid's island carries `catalogData` (up to 120 products, the total count and the filter facets); the product page's island carries `product` (prices, every SKU with colour, size and availability). The scraper decodes those instead of reading the HTML around them.

## Categories over 120 products

A catalog page shows up to 120 products. Kohl's robots.txt disallows the `WS=` pagination parameter (and `S=` sorting and the search pages), so the scraper never pages. When a category has more than 120 products, it splits it by the facet that covers it in the fewest pages (for example Size Range: Regular and Big & Tall), and splits any value still over 120 by another facet, until every product has been seen. Men's Jeans (270 products) took 41 pages that way; `--first-page-only` reads just the first 120.

## Quick start

```python
from kohls_scraper import KohlsScraper

scraper = KohlsScraper(token="YOUR_SCRAPEDO_TOKEN")  # or set SCRAPEDO_TOKEN

jeans = scraper.category(
    "https://www.kohls.com/catalog/mens-jeans-bottoms-clothing.jsp"
    "?CN=Gender:Mens+Product:Jeans+Category:Bottoms+Department:Clothing"
)
for item in jeans[:3]:
    print(item["title"], item["regular_price_min"], item["sale_price_min"], item["rating"])

details = scraper.product(jeans[0]["id"])
print(details["brand"], details["sizes"], details["skus_in_stock"], "/", details["sku_count"])
```

### Command line

```bash
export SCRAPEDO_TOKEN=your_token

kohls-scraper category "https://www.kohls.com/catalog/mens-jeans-bottoms-clothing.jsp?CN=Gender:Mens+Product:Jeans+Category:Bottoms+Department:Clothing" -f csv -o jeans.csv
kohls-scraper category "Gender:Mens+Product:Jeans" --first-page-only -f csv -o top-120.csv
kohls-scraper product -i jeans.csv --limit 10 -f csv -o jeans-details.csv
```

`category` takes a catalog URL or a bare `CN` value. `product` reads the `url` (or `id`) column of the category CSV, so the commands chain.

### Output

Category row (from the fictional test page in [`tests/fixtures`](tests/fixtures/catalog_page.html)):

```json
{
  "id": "1000001",
  "title": "Men's Examplewear Straight Jeans",
  "regular_price_min": 59.99,
  "regular_price_max": 59.99,
  "sale_price_min": 41.99,
  "sale_price_max": 41.99,
  "price_label": "sale",
  "percent_off": 30,
  "rating": 4.4,
  "review_count": 812,
  "colors": "Dark Wash | Light Wash | Black",
  "color_count": 3,
  "best_seller": true,
  "sponsored": false,
  "ship_available": true,
  "pickup_available": true,
  "url": "https://www.kohls.com/product/prd-1000001/example-1000001.jsp",
  "image_url": "https://media.example.com/1000001_Blue"
}
```

Product page (fictional):

```json
{
  "id": "1000001",
  "title": "Men's Examplewear Straight Jeans",
  "brand": "Examplewear",
  "status": "In Stock",
  "regular_price_min": 59.99,
  "regular_price_max": 59.99,
  "sale_price_min": 41.99,
  "sale_price_max": 41.99,
  "lowest_price": 35.69,
  "percent_off": 41,
  "kohls_cash_earned": 10,
  "rating": 4.4,
  "review_count": 812,
  "recommended_percent": 91,
  "best_seller": true,
  "top_rated": false,
  "is_new": false,
  "colors": "Dark Wash | Black",
  "sizes": "30X32 | 32X32 | 34X32 | 36X30",
  "sku_count": 8,
  "skus_in_stock": 6,
  "category_path": "Mens > Clothing > Jeans",
  "description": "Classic straight jeans in stretch denim.\n5-pocket\nZip fly",
  "return_policy": "Free in-store returns for 90 days",
  "image_url": "https://media.example.com/1000001_Dark_Wash",
  "url": "https://www.kohls.com/product/prd-1000001/example-1000001.jsp"
}
```

`sponsored` marks paid tiles mixed into the grid; `category()` skips them unless `include_sponsored=True`. `lowest_price` is the price after the best applicable offer, so `percent_off` on a product page can be larger than on its tile.

## Using it responsibly

The scraper only requests pages robots.txt allows: catalog and product pages, without `WS=`, `S=`, `BL=` or search parameters, one request per second by default. Read Kohl's terms of use before any commercial or large-scale use, and keep volumes modest. This is not legal advice.

## Run it at scale with Scrape.do

Every catalog or product page is one Scrape.do call: no proxy pool, no Akamai to work around. 1,000 free credits cover about 100 pages, up to 12,000 products from first pages. [Get 1000 free credits and start scraping with Scrape.do](https://dashboard.scrape.do/sign-up?utm_source=github&utm_medium=readme&utm_campaign=kohls-scraper).

Also: [Apify actor](https://apify.com/scrapedo/kohls-scraper) (no code) · [Hugging Face Space](https://huggingface.co/spaces/bugrahans/kohls-scraper) (demo).

## License

MIT
