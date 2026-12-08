"""Command line entry point.

    kohls-scraper category "https://www.kohls.com/catalog/mens-jeans-bottoms-clothing.jsp?CN=..." -f csv -o jeans.csv
    kohls-scraper product 5178 [ID or URL ...]
    kohls-scraper product -i jeans.csv --limit 10 -f csv -o jeans-details.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from typing import List, Optional

from . import __version__
from .client import DEFAULT_SPLIT, TOKEN_ENV, KohlsScraper, ScrapeError
from .parser import DETAIL_FIELDS, PRODUCT_FIELDS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="kohls-scraper", description="Scrape Kohl's catalog and product pages into JSON or CSV.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    c = sub.add_parser("category", help="Every product of a catalog URL")
    c.add_argument("url", help="A kohls.com/catalog/... URL, or a CN value like Gender:Mens+Product:Jeans")
    c.add_argument("--max-products", type=int, default=0, help="Stop after this many products (0 = all)")
    c.add_argument("--max-requests", type=int, default=50, help="Most catalog pages to read (10 credits each)")
    c.add_argument("--split-by", default="",
                   help="Comma-separated facets allowed for covering categories over 120 products (default: any)")
    c.add_argument("--first-page-only", action="store_true", help="Read only the first 120 products")
    c.add_argument("--include-sponsored", action="store_true", help="Keep sponsored tiles")

    p = sub.add_parser("product", help="Details for product IDs or URLs")
    p.add_argument("ids", nargs="*")
    p.add_argument("-i", "--input", help="CSV with a 'url' or 'id' column, or a text file with one per line")
    p.add_argument("--limit", type=int, default=0)

    for s in (c, p):
        s.add_argument("-t", "--token", help=f"Scrape.do API token (default: ${TOKEN_ENV})")
        s.add_argument("--delay", type=float, default=1.0, help="Seconds between requests")
        s.add_argument("-f", "--format", choices=("json", "csv"), default="json")
        s.add_argument("-o", "--output", help="Write to this file instead of stdout")
    return parser


def _read_ids(args) -> List[str]:
    ids = list(args.ids)
    if args.input:
        with open(args.input, encoding="utf-8", newline="") as handle:
            if args.input.endswith(".csv"):
                for row in csv.DictReader(handle):
                    ids.append(row.get("url") or row.get("id") or "")
            else:
                ids.extend(line.strip() for line in handle if line.strip() and not line.startswith("#"))
    ids = [i for i in ids if i]
    return ids[: args.limit] if args.limit else ids


def _write(rows, fields, fmt, stream) -> None:
    if fmt == "csv":
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    else:
        json.dump(rows, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        scraper = KohlsScraper(token=args.token, delay=args.delay)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    failures = 0
    if args.command == "category":
        fields = PRODUCT_FIELDS
        split = tuple(s.strip() for s in args.split_by.split(",") if s.strip())
        try:
            rows = scraper.category(args.url, args.max_products, split_by=split,
                                    max_requests=1 if args.first_page_only else args.max_requests,
                                    include_sponsored=args.include_sponsored)
        except (ScrapeError, ValueError) as exc:
            print(f"fail: {exc}", file=sys.stderr)
            return 1
    else:
        fields = DETAIL_FIELDS
        rows = []
        for item in _read_ids(args):
            try:
                rows.append(scraper.product(item))
            except (ScrapeError, ValueError) as exc:
                failures += 1
                print(f"fail  {item}: {exc}", file=sys.stderr)
    print(f"{len(rows)} products, {scraper.requests} requests", file=sys.stderr)
    if args.output:
        with open(args.output, "w", encoding="utf-8", newline="") as handle:
            _write(rows, fields, args.format, handle)
    else:
        _write(rows, fields, args.format, sys.stdout)
    return 1 if failures and not rows else 0


if __name__ == "__main__":
    sys.exit(main())
