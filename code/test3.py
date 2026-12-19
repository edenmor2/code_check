import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from collections import Counter
import html2text

def get_html(url):
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        return response.text
    except Exception as e:
        print(f"שגיאה בהורדת {url}: {e}")
        return None

def get_internal_links(base_url, html, max_links=2):
    """מוצא קישורים פנימיים באתר כדי להשוות ביניהם ולזהות תפריטים ופוטר"""
    soup = BeautifulSoup(html, "html.parser")
    domain = urlparse(base_url).netloc
    links = set()

    for a_tag in soup.find_all("a", href=True):
        full_url = urljoin(base_url, a_tag["href"])
        parsed = urlparse(full_url)
        if parsed.netloc == domain and parsed.path not in ["", "/"] and "#" not in full_url:
            links.add(full_url)
            if len(links) >= max_links:
                break
    return list(links)

def clean_and_convert_to_text(target_url, output_file="clean_output.md"):
    print(f"מוריד את העמוד: {target_url}...")
    main_html = get_html(target_url)
    if not main_html:
        return

    # 1. הורדת עמודי השוואה מאותו אתר לזיהוי חלקים קבועים
    sample_links = get_internal_links(target_url, main_html, max_links=2)
    print(f"מוריד {len(sample_links)} עמודים פנימיים לזיהוי תגיות שחוזרות על עצמן...")
    
    all_htmls = [main_html]
    for link in sample_links:
        page_html = get_html(link)
        if page_html:
            all_htmls.append(page_html)

    soups = [BeautifulSoup(h, "html.parser") for h in all_htmls]
    num_pages = len(soups)
    element_counts = Counter()

    # 2. ספירת תגיות שחוזרות על עצמן באותה צורה ברוב העמודים
    target_tags = ["header", "nav", "footer", "div", "ul", "section", "aside"]
    for soup in soups:
        seen_in_page = set()
        for tag in soup.find_all(target_tags):
            text = tag.get_text(strip=True)
            if text and len(text) > 15:
                seen_in_page.add((tag.name, text))
        for item in seen_in_page:
            element_counts[item] += 1

    # כל אלמנט שמופיע ב-75% או יותר מהעמודים נחשב לתפריט/פוטר קבוע
    common_elements = {
        item for item, count in element_counts.items() 
        if num_pages > 1 and (count / num_pages) >= 0.75
    }

    # 3. ניקוי העמוד המרכזי מהחלקים הקבועים
    target_soup = soups[0]

    for tag in target_soup.find_all(target_tags):
        text = tag.get_text(strip=True)
        if (tag.name, text) in common_elements:
            tag.decompose()

    # ניקוי משלים של תגיות סמנטיות וסקריפטים
    for tag in target_soup(["header", "footer", "nav", "script", "style", "noscript"]):
        tag.decompose()

    # 4. הפיכת קישורים ותמונות יחסיים לכתובות מלאות (URLs) לפני ההמרה
    for a_tag in target_soup.find_all("a", href=True):
        a_tag["href"] = urljoin(target_url, a_tag["href"])
    for img_tag in target_soup.find_all("img", src=True):
        img_tag["src"] = urljoin(target_url, img_tag["src"])

    # 5. המרה מ-HTML לטקסט (Markdown) בעזרת html2text תוך שמירה על לינקים ותמונות
    h = html2text.HTML2Text()
    h.ignore_links = False        # שומר על כל הקישורים בפורמט [טקסט](כתובת)
    h.ignore_images = False       # שומר על כל התמונות בפורמט ![תיאור](כתובת_תמונה)
    h.body_width = 0                # מונע שבירת שורות מלאכותית באמצע משפטים
    h.protect_links = True          # שומר על תקינות כתובות URL מורכבות
 
    clean_markdown_text = h.handle(str(target_soup))

    # 6. שמירה לתוך קובץvvv
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(clean_markdown_text)
    
    print(f"הסתיים בהצלחה! הטקסט עם הקישורים והתמונות נשמר ב: {output_file}")

# --- הרצת הקוד ---
if __name__ == "__main__":
    site_url = ""  # החלף בכתובת האתר הרצוי
    clean_and_convert_to_text(site_url, "output_clean.md")
