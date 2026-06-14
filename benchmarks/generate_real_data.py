"""Generate realistic NDJSON test data from Wikipedia API."""

import json
import os
import sys

try:
    import urllib.parse
except ImportError:
    print("lxml is required. Install with: pip install lxml", file=sys.stderr)
    sys.exit(1)


WIKI_API = "https://en.wikipedia.org/w/api.php"

USER_AGENT = "rustjsonnorm/0.2.5 (benchmarking)"


def fetch_article(title: str) -> dict | None:
    """Fetch a Wikipedia article and return structured JSON."""
    import urllib.request

  # Fetch page content as HTML via API
    params = {
        "action": "parse",
        "page": title,
        "format": "json",
        "prop": "text|categories|links|reference|sectionids",
    }
    query = "&".join(f"{k}={urllib.parse.quote(str(v), safe='')}" for k, v in params.items())
    url = f"{WIKI_API}?{query}"

    try:
        req = urllib.request.Request(url)
        req.add_header("User-Agent", USER_AGENT)
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
    except Exception as e:
        print(f"Error fetching '{title}': {e}", file=sys.stderr)
        return None

    if "error" in data:
        # Check if article exists
        if data["error"].get("code") == "missing":
            return None
        print(f"API error for '{title}': {data['error']}", file=sys.stderr)
        return None

    parse = data.get("parse", {})

    # Extract plain text from HTML content
    wikitext = parse.get("text", {}).get("*", "")
    if not wikitext:
        return None

    try:
        doc = lxml.html.fromstring(wikitext)
        # Strip templates, refs, infoboxes — keep body paragraphs
        for tag_name in ("sup", "ref", "div.infobox", "div.navbox", "table",
                         "div.thumb", "div.tracking-cat", "ul.references"):
            for el in doc.iter():
                if (el.tag == "sup" or el.tag == "ref" or
                    el.get("class") and ("infobox" in el.get("class", ""))):
                    el.tail = ""
                    el.clear()

        text = lxml.html.tostring(doc, method="text", encoding="unicode").strip()
    except Exception:
        text = wikitext[:500]  # fallback if parsing fails

    categories = []
    raw_cats = parse.get("categories") or []
    for cat in raw_cats:
        # API returns list of dicts with '*' key for the actual category name
        if isinstance(cat, dict):
            cat_name = cat.get("*", "") or cat.get("title", "")
            if cat_name and not cat_name.startswith(":"):
                categories.append(cat_name)

    links = []
    raw_links = parse.get("links") or {}
    if isinstance(raw_links, dict):
        for link_info in raw_links.values():
            if isinstance(link_info, dict):
                link_title = link_info.get("title", "")
                if link_title and not link_title.startswith(":") and not link_title.startswith("Help:"):
                    links.append(link_title)

    refs = []
    raw_refs = parse.get("reference") or {}
    for ref in (raw_refs.values() if isinstance(raw_refs, dict) else raw_refs):
        content = lxml.html.fromstring(ref).text_content() if ref else ""
        refs.append(content.strip())

   # Extract section titles by parsing == heading == patterns in wikitext
    import re
    raw_sections = parse.get("sectionids") or {}
    if isinstance(raw_sections, dict) and raw_sections:
        section_titles = list(raw_sections.values())
    else:
        # Fallback: extract headings from wikitext using regex
        matches = re.findall(r"^(={2,6})\s+(.+?)\s+\1$", wikitext, re.MULTILINE)
        section_titles = [m[1].strip() for m in matches]

    return {
        "title": parse.get("title", ""),
        "pageid": title,  # metadata
        "text_preview": text[:500],
        "text_length": len(text),
        "categories": categories,
        "external_links_count": len(links),
        "references_sample": refs[:10] if refs else [],
 "sections": section_titles if section_titles else [],
    }


def generate_ndjson(output_path: str, titles: list[str], num_articles: int = 50):
    """Generate NDJSON file mixing Wikipedia articles and Hacker News data."""
    with open(output_path, "w", encoding="utf-8") as f:
        import time

        # --- Part 1: Wikipedia articles (slower, rate-limited) ---
        if not titles:
            titles = [
                # History & Politics
                "World War II", "French Revolution", "Roman Empire", "Cold War",
                "Byzantine Empire", "Mongol Empire", "Ottoman Empire",
                # Science & Technology
                "Quantum mechanics", "DNA", "Black hole", "Gravitational waves",
                "Internet", "Smartphone", "Artificial intelligence", "CRISPR",
                # Geography & Nature
                "Amazon rainforest", "Great Barrier Reef", "Sahara desert",
                "Antarctica", "Mount Everest", "Pacific Ocean",
                # Culture & Arts
                "Shakespeare", "The Beatles", "Mona Lisa", "Hollywood",
                "Jazz music", "Impressionism", "Video game",
                # People
                "Albert Einstein", "Marie Curie", "Leonardo da Vinci",
                "Nelson Mandela", "Cleopatra", "Genghis Khan",
                # Food & Lifestyle
                "Chocolate", "Pizza", "Coffee", "Sushi",
                "Yoga", "Football (soccer)", "Olympic Games",
            ]

        count = 0
        for i, title in enumerate(titles[:min(num_articles // 2, len(titles))]):
            article = fetch_article(title)
            if article:
                line = json.dumps(article, ensure_ascii=False, default=str)
                f.write(line + "\n")
                f.flush()
                count += 1
                print(f"[{count}/{len(titles)}] Saved: {article['title']}", file=sys.stderr)
           # Wikipedia rate-limit is aggressive (~3-5 req/min per IP)
            if i < len(titles) - 1:
                time.sleep(2)

        print(f"Generated {count} wikipedia articles -> {output_path}", file=sys.stderr)

        # --- Part 2: Hacker News stories + comments (fast, no rate limit) ---
        hn_count = _append_hackernews(output_path, num_articles - count * 2)
        print(f"Appended {hn_count} hacker news records -> {output_path}", file=sys.stderr)

    print(f"Total: {count} wikipedia + {hn_count} hn records -> {output_path}", file=sys.stderr)


if __name__ == "__main__":
    output_path_arg = sys.argv[1] if len(sys.argv) > 1 else None
    num_articles_arg = int(sys.argv[2]) if len(sys.argv) > 2 else None

    generate_ndjson(
        output_path_arg or os.path.join(os.path.dirname(__file__), "test_data", "wikipedia_real.ndjson"),
        titles=[],
        num_articles=num_articles_arg or 50,
    )
