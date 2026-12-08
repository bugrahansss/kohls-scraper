"""Read a Kohl's category, then pull full details for the top-rated products.

Usage:
    export SCRAPEDO_TOKEN=your_token
    python category_to_details.py "Gender:Mens+Product:Jeans" 5
"""

import csv
import sys

from kohls_scraper import DETAIL_FIELDS, PRODUCT_FIELDS, KohlsScraper, ScrapeError


def write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main(category: str, n: int = 5) -> None:
    scraper = KohlsScraper()  # reads SCRAPEDO_TOKEN
    products = scraper.category(category, max_requests=1)  # first 120 products
    write("kohls-category.csv", PRODUCT_FIELDS, products)
    print(f"Saved {len(products)} products to kohls-category.csv")
    rated = sorted(products, key=lambda p: (p["review_count"] or 0), reverse=True)
    details = []
    for item in rated[:n]:
        try:
            details.append(scraper.product(item["url"]))
        except (ScrapeError, ValueError) as exc:
            print(f"skip {item['id']}: {exc}")
    write("kohls-details.csv", DETAIL_FIELDS, details)
    print(f"Saved details for {len(details)} products to kohls-details.csv")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "Gender:Mens+Product:Jeans", int(sys.argv[2]) if len(sys.argv) > 2 else 5)
