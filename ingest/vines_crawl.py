"""Polite crawler for Vine's Expository Dictionary on studybible.info.

Caches each page's raw HTML under data/raw/vines/ (one file per headword) so that
re-runs never re-fetch. Respects a fixed delay between requests.

    python -m ingest.vines_crawl [--delay 1.0] [--limit N]
"""
from __future__ import annotations

import argparse
import hashlib
import re
import time
import urllib.parse
from pathlib import Path

import httpx

BASE = "https://studybible.info"
INDEX_URL = f"{BASE}/vines/"
RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw" / "vines"
UA = "AncientWordResearch/0.1 (private research prototype; contact via project owner)"


def cache_path(href: str) -> Path:
    name = urllib.parse.unquote(href.rsplit("/vines/", 1)[1])
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", name)[:80]
    digest = hashlib.sha1(href.encode()).hexdigest()[:8]
    return RAW_DIR / f"{safe}__{digest}.html"


def index_links(client: httpx.Client) -> list[str]:
    html = client.get(INDEX_URL).text
    (RAW_DIR / "_index.html").write_text(html, encoding="utf-8")
    links = re.findall(r'href="(/vines/[^"]+)"', html)
    return [l for l in dict.fromkeys(links) if l != "/vines/"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--delay", type=float, default=1.0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--reverse", action="store_true", help="crawl from the end (for a second worker)")
    args = ap.parse_args()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with httpx.Client(headers={"User-Agent": UA}, timeout=30, follow_redirects=True) as client:
        links = index_links(client)
        if args.limit:
            links = links[: args.limit]
        if args.reverse:
            links = links[::-1]
        fetched = skipped = failed = 0
        for i, href in enumerate(links):
            out = cache_path(href)
            if out.exists() and out.stat().st_size > 0:
                skipped += 1
                continue
            url = BASE + href
            for attempt in range(3):
                try:
                    r = client.get(url)
                    if r.status_code == 200:
                        out.write_text(f"<!-- source-url: {url} -->\n" + r.text, encoding="utf-8")
                        fetched += 1
                        break
                    time.sleep(5 * (attempt + 1))
                except httpx.HTTPError:
                    time.sleep(5 * (attempt + 1))
            else:
                failed += 1
                print(f"FAILED {url}", flush=True)
            if i % 100 == 0:
                print(f"{i}/{len(links)} fetched={fetched} skipped={skipped} failed={failed}", flush=True)
            time.sleep(args.delay)
        print(f"DONE total={len(links)} fetched={fetched} skipped={skipped} failed={failed}", flush=True)


if __name__ == "__main__":
    main()
