from abc import ABC, abstractmethod
import json
from pathlib import Path
from urllib.parse import urlparse

_OUT_DIR = Path("out")


def _normalize(url: str) -> str:
  """Canonicalize a URL: enforce https, strip www, remove trailing slash."""
  parsed = urlparse(url)
  netloc = parsed.netloc.replace("www.", "")
  path = parsed.path.rstrip("/") or "/"
  return parsed._replace(scheme="https", netloc=netloc, path=path).geturl()


class BaseCrawler(ABC):
  """Shared base for all crawlers — handles init, output path, and save."""

  def __init__(self, target_url: str, output_file: str | None = None):
    self._target_url = _normalize(target_url)
    self._domain = urlparse(self._target_url).netloc
    _OUT_DIR.mkdir(exist_ok=True)
    self._output_file = _OUT_DIR / (output_file or f"{self._domain}.json")

  @abstractmethod
  def run(self) -> list[str]:
    """Run the crawler and return a sorted list of discovered URLs."""

  def _save(self, urls: list[str]) -> None:
    with open(self._output_file, "w", encoding="utf-8") as f:
      json.dump(urls, f, indent=2, ensure_ascii=False)
