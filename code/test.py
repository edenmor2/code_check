from enum import Enum
import os
import re
from urllib.parse import urlparse
import html2text
import markdown
from curl_cffi import requests


class OutputFormat(Enum):
    MD = "md"
    RAW_HTML = "raw_html"
    MD_HTML = "md_html"


class WebToMarkdownConverter:
    """Fetches a webpage and converts/saves it as Markdown, raw HTML, or Markdown-rendered HTML."""

    def __init__(self, impersonate: str = "chrome", timeout: int = 10, output_dir: str = os.path.join("markdown", "out")):
        self.impersonate = impersonate
        self.timeout = timeout
        self.output_dir = output_dir
        self.converter = html2text.HTML2Text()
        self.converter.ignore_links = False
        self.converter.ignore_images = False
        self.converter.body_width = 0

    def convert(self, url: str, output_format: OutputFormat = OutputFormat.MD) -> str:
        """
        Downloads the webpage, saves it with a format-specific filename, and returns the content.

        :param url: Target webpage URL.
        :param output_format: OutputFormat enum (MD, RAW_HTML, or MD_HTML). Defaults to OutputFormat.MD.
        """
        response = requests.get(url, impersonate=self.impersonate, timeout=self.timeout)
        response.raise_for_status()
        raw_html = response.text

        # Extract the last segment from the URL path (handles trailing slashes and removes file extensions)
        parsed = urlparse(url)
        last_segment = os.path.basename(parsed.path.rstrip("/")) or parsed.netloc
        base_name = os.path.splitext(last_segment)[0]
        filename = re.sub(r'[\\/*?:"<>|]', "", base_name).strip() or "output"

        # Process content and set distinct filename suffix/extension to prevent overwriting
        if output_format == OutputFormat.RAW_HTML:
            output_content = raw_html
            full_filename = f"{filename}_orig.html"
        else:
            self.converter.baseurl = url
            md_text = self.converter.handle(raw_html)

            if output_format == OutputFormat.MD_HTML:
                output_content = markdown.markdown(md_text)
                full_filename = f"{filename}_md.html"
            elif output_format == OutputFormat.MD:
                output_content = md_text
                full_filename = f"{filename}.md"
            else:
                raise ValueError(f"Unsupported format: {output_format}")

        # Save to disk
        os.makedirs(self.output_dir, exist_ok=True)
        file_path = os.path.join(self.output_dir, full_filename)
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(output_content)

        return output_content


if __name__ == "__main__":
    target_url = ""
    scraper = WebToMarkdownConverter()

    if target_url:
        # Saves as <page>.md
        md_text = scraper.convert(target_url, output_format=OutputFormat.MD)

        # Saves as <page>_orig.html
        raw_html = scraper.convert(target_url, output_format=OutputFormat.RAW_HTML)

        # Saves as <page>_md.html
        md_html = scraper.convert(target_url, output_format=OutputFormat.MD_HTML)
