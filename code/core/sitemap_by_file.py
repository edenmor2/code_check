from __future__ import annotations

import time
import gzip
from urllib.parse import urljoin, urlparse

from curl_cffi import requests as cffi_requests
from lxml import etree

from .base_crawler import BaseCrawler, _normalize

_SITEMAP_PATHS = [
    "/sitemap.xml",
    "/sitemap_index.xml",
    "/sitemap-index.xml",
    "/wp-sitemap.xml",
    "/news-sitemap.xml",
    "/page-sitemap.xml",
    "/post-sitemap.xml",
]


class SitemapCrawler(BaseCrawler):
    """Discovers URLs by parsing the site's sitemap.xml (no link-following).

    Supports:
    - Sitemap index files (nested sitemaps)
    - Gzip-compressed sitemaps (.xml.gz)
    - Multiple root sitemaps discovered via robots.txt
    - Fallback to common sitemap paths when robots.txt has none
    """

    def __init__(self, target_url: str, output_file: str | None = None, timeout: int = 15):
        super().__init__(target_url, output_file)
        self._timeout = timeout
        self._fetched: set[str] = set()

    def run(self) -> list[str]:
        print(f"Fetching sitemap from {self._target_url}...")

        roots = self._discover_roots()
        if not roots:
            print("No sitemap found.")
            self._save([])
            return []

        urls: set[str] = set()
        for root in roots:
            self._parse_sitemap(root, urls)

        results = sorted(
            _normalize(u) for u in urls
            if self._is_internal(u)
        )

        print(f"Found {len(results)} URLs in sitemap.")
        self._save(results)
        return results

    def _discover_roots(self) -> list[str]:
        roots: list[str] = []

        robots_url = urljoin(self._target_url, "/robots.txt")
        body = self._fetch_text(robots_url)
        if body:
            for line in body.splitlines():
                line = line.strip()
                if line.lower().startswith("sitemap:"):
                    sm_url = line.split(":", 1)[1].strip()
                    if sm_url not in roots:
                        roots.append(sm_url)

        if not roots:
            for path in _SITEMAP_PATHS:
                url = urljoin(self._target_url, path)
                if self._head_ok(url):
                    roots.append(url)

        return roots

    def _parse_sitemap(self, url: str, urls: set[str]) -> None:
        if url in self._fetched:
            return
        self._fetched.add(url)

        content = self._fetch_bytes(url)
        if not content:
            return

        if url.endswith(".gz") or content[:2] == b"\x1f\x8b":
            try:
                content = gzip.decompress(content)
            except Exception:
                pass

        try:
            root = etree.fromstring(content)
        except Exception as e:
            print(f"  [warn] Could not parse {url}: {e}")
            return

        tag = etree.QName(root.tag).localname if root.tag.startswith("{") else root.tag

        if tag == "sitemapindex":
            for loc in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc"):
                child_url = (loc.text or "").strip()
                if child_url:
                    self._parse_sitemap(child_url, urls)
                    time.sleep(0.1)
        else:
            for loc in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc"):
                u = (loc.text or "").strip()
                if u:
                    urls.add(u)

    def _fetch_text(self, url: str) -> str | None:
        raw = self._fetch_bytes(url)
        return raw.decode("utf-8", errors="replace") if raw else None

    def _fetch_bytes(self, url: str) -> bytes | None:
        for attempt in range(3):
            try:
                resp = cffi_requests.get(
                    url,
                    impersonate="chrome",
                    timeout=self._timeout,
                    allow_redirects=True,
                )
                if resp.status_code == 200:
                    return resp.content
                if resp.status_code in (403, 404, 410):
                    return None
            except Exception as e:
                if attempt == 2:
                    print(f"  [warn] fetch failed for {url}: {e}")
                time.sleep(0.5 * (attempt + 1))
        return None

    def _head_ok(self, url: str) -> bool:
        try:
            resp = cffi_requests.head(
                url,
                impersonate="chrome",
                timeout=self._timeout,
                allow_redirects=True,
            )
            return resp.status_code == 200
        except Exception:
            return False

    def _is_internal(self, url: str) -> bool:
        netloc = urlparse(url).netloc.replace("www.", "")
        return netloc == self._domain or netloc == ""
