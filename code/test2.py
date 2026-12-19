import json
import re
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit


def encode_url(raw_url: str) -> str:
    """Safely URL-encodes spaces and special characters while preserving URL structure."""
    clean_url = raw_url.strip()
    parts = urlsplit(clean_url)
    encoded_path = quote(parts.path, safe="/%")
    encoded_query = quote(parts.query, safe="=&%")
    return urlunsplit((parts.scheme, parts.netloc, encoded_path, encoded_query, parts.fragment))


def parse_markdown_to_json(md_text: str) -> dict:
    # 1. Extract model name from the heading (e.g., "## Emma S. Photosets" -> "Emma S.")
    model_match = re.search(r"##\s+(.+?)\s+(?:Photosets|Videos)", md_text)
    model_name = model_match.group(1).strip() if model_match else ""

    # 2. Extract all items (both photosets and videos)
    item_pattern = re.compile(
        r"\[\s*!\[(photoset|video)\]\(([^\)]+)\)\s+"
        r"([A-Za-z]{3}\s+\d{2},\s+\d{4})\s+"
        r"(?:(\d+)\s+photos\s+)?"
        r"(.+?)\s*\]\(<([^>]+)>\)"
    )

    photosets = []
    videos = []

    for match in item_pattern.finditer(md_text):
        item_type, preview_img, date, photo_count, title, url = match.groups()

        if item_type == "photoset":
            photosets.append({
                "title": title.strip(),
                "date": date.strip(),
                "photo_count": int(photo_count) if photo_count else 0,
                "preview_image": encode_url(preview_img),
                "url": encode_url(url),
            })
        elif item_type == "video":
            videos.append({
                "title": title.strip(),
                "date": date.strip(),
                "preview_image": encode_url(preview_img),
                "url": encode_url(url),
            })

    # 3. Calculate totals
    total_photosets = len(photosets)
    total_videosets = len(videos)
    total_photos = sum(item["photo_count"] for item in photosets)
    total_videos = len(videos)

    result = {
        "model": model_name,
        "total_photosets": total_photosets,
        "total_videosets": total_videosets,
        "total_photos": total_photos,
        "total_videos": total_videos,
        "photosets": photosets,
    }

    if videos:
        result["videos"] = videos

    return result


def convert_md_file_to_json(md_file_path: str) -> Path:
    md_path = Path(md_file_path)

    if not md_path.exists():
        raise FileNotFoundError(f"File not found: {md_path}")

    # Read the Markdown file content
    md_text = md_path.read_text(encoding="utf-8")

    # Convert to JSON structure
    parsed_data = parse_markdown_to_json(md_text)

    # Create output path in the same directory with the same name and .json extension
    json_path = md_path.with_suffix(".json")

    # Save the JSON file
    json_path.write_text(
        json.dumps(parsed_data, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(f"File saved successfully: {json_path}")
    return json_path


if __name__ == "__main__":
    file_path = r"C:\Users\user\Desktop\code\src\output_clean.md"
    convert_md_file_to_json(file_path)
