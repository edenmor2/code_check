from concurrent.futures import ThreadPoolExecutor, as_completed
import time
from urllib.parse import urldefrag, urljoin, urlparse

from curl_cffi import requests as cffi_requests
from lxml import html as lxml_html
from trafilatura.spider import extract_links

from .base_crawler import BaseCrawler, _normalize

_SKIP_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.gif', '.webp', '.mp4', '.pdf', '.zip')


class SiteCrawler(BaseCrawler):
    """Crawls all internal pages by following links, starting from target_url."""

    def __init__(self, target_url: str, output_file: str | None = None, max_workers: int = 8):
        super().__init__(target_url, output_file)
        self._max_workers = max_workers
        self._visited:    set[str] = set()
        self._discovered: set[str] = {self._target_url}

    def run(self) -> list[str]:
        to_visit = {self._target_url}
        start = time.time()
        print(f"Starting crawl from {self._target_url}...")

        with ThreadPoolExecutor(max_workers=self._max_workers) as executor:
            while to_visit:
                batch = list(to_visit)[:50]
                to_visit -= set(batch)

                for url, links in self._process_batch(executor, batch):
                    self._visited.add(url)
                    new = links - self._discovered
                    self._discovered |= new
                    to_visit |= new

                elapsed = round(time.time() - start, 1)
                print(f"[{elapsed}s] Crawled: {len(self._visited)} | Queued: {len(to_visit)} | Total: {len(self._discovered)}")

        results = sorted(self._discovered)
        self._save(results)
        print(f"\nDone in {round(time.time() - start, 1)}s - {len(results)} URLs collected.")
        return results

    def _process_batch(self, executor, batch: list[str]):
        futures = {executor.submit(self._fetch_links, url): url for url in batch}
        for future in as_completed(futures):
            yield future.result()

    def _fetch_links(self, url: str) -> tuple[str, set[str]]:
        html = self._fetch(url)
        return (url, self._extract_links(html, url)) if html else (url, set())

    def _fetch(self, url: str) -> str | None:
        for _ in range(2):
            try:
                resp = cffi_requests.get(url, impersonate="chrome", timeout=12)
                if resp.status_code == 200:
                    return resp.text
                if resp.status_code in (403, 404, 410):
                    return None
            except Exception:
                time.sleep(0.5)
        return None

    def _extract_links(self, html: str, base_url: str) -> set[str]:
        links: set[str] = set()
        raw = set(extract_links(pagecontent=html, url=base_url, external_bool=False) or [])
        try:
            for href in lxml_html.fromstring(html).xpath("//a/@href"):
                raw.add(urljoin(base_url, href.strip()))
        except Exception:
            pass

        for url in raw:
            url, _ = urldefrag(url)
            parsed = urlparse(url)
            if (parsed.scheme in ("http", "https")
                    and parsed.netloc.replace("www.", "") == self._domain
                    and not url.lower().endswith(_SKIP_EXTENSIONS)):
                links.add(_normalize(url))

        return links
