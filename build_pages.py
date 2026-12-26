#!/usr/bin/env python3
"""Generate crawlable GitHub Pages HTML, sitemap, and passage index."""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
from pathlib import Path
from urllib.parse import quote


DEFAULT_SITE_URL = "https://braydenko.github.io/GHE-Interlinear/"
BOOK_NAMES = {
    "genesis": "Genesis",
    "exodus": "Exodus",
    "leviticus": "Leviticus",
    "numbers": "Numbers",
    "deuteronomy": "Deuteronomy",
}


def clean_text(value: object) -> str:
    return " ".join(str(value or "").split())


def chapter_files(data_root: Path) -> list[tuple[str, Path]]:
    files: list[tuple[str, Path]] = []
    for book in BOOK_NAMES:
        directory = data_root / book
        files.extend((book, path) for path in sorted(directory.glob("*.json"), key=lambda item: int(item.stem)))
    return files


def verse_plain_text(verse: dict) -> str:
    greek = " ".join(clean_text(chunk.get("greek")) for chunk in verse["chunks"] if chunk.get("greek"))
    hebrew = " ".join(clean_text(chunk.get("hebrew")) for chunk in verse["chunks"] if chunk.get("hebrew"))
    return clean_text(f"{greek} {hebrew}")


def english_text(chunk: dict, key: str) -> str:
    return " ".join(clean_text(unit.get("english")) for unit in chunk.get(key, []) if unit.get("english"))


def static_verse_markup(book: str, verse: dict, site_url: str) -> str:
    number = int(verse["verse"])
    chapter = int(verse["chapter"])
    label = f"{BOOK_NAMES[book]} {chapter}:{number}"
    chunks: list[str] = []
    for chunk in verse["chunks"]:
        greek = clean_text(chunk.get("greek")) or "—"
        hebrew = clean_text(chunk.get("hebrew")) or "—"
        greek_english = english_text(chunk, "greek_english")
        hebrew_english = english_text(chunk, "hebrew_english")
        alignment = "" if chunk.get("alignment") == "both" else " unmatched"
        chunks.append(
            f'<div class="chunk{alignment}">'
            f'<div class="greek" lang="grc"><span class="language-text">{html.escape(greek)}</span></div>'
            + (f'<div class="seo-english" lang="en">{html.escape(greek_english)}</div>' if greek_english else "")
            + f'<div class="hebrew" lang="he" dir="rtl"><span class="language-text">{html.escape(hebrew)}</span></div>'
            + (f'<div class="seo-english" lang="en">{html.escape(hebrew_english)}</div>' if hebrew_english else "")
            + "</div>"
        )
    href = f'{site_url}{quote(book)}/{chapter}/{number}/'
    return (
        f'<article class="verse seo-static-verse" id="verse-{number}">'
        f'<div class="verse-rail"><a class="verse-number" href="{href}" aria-label="{label}">{number}</a></div>'
        f'<div class="chunks">{"".join(chunks)}</div></article>'
    )


def passage_nav(previous_url: str | None, parent_url: str, next_url: str | None) -> str:
    previous = f'<a rel="prev" href="{previous_url}">← Previous</a>' if previous_url else '<span aria-hidden="true"></span>'
    following = f'<a rel="next" href="{next_url}">Next →</a>' if next_url else '<span aria-hidden="true"></span>'
    return f'<nav class="seo-passage-nav" aria-label="Passage navigation">{previous}<a href="{parent_url}">Chapter</a>{following}</nav>'


def render_page(
    template: str,
    *,
    book: str,
    chapter: int,
    verse: int | None,
    verses: list[dict],
    canonical: str,
    base_depth: int,
    previous_url: str | None,
    next_url: str | None,
    site_url: str,
) -> str:
    book_name = BOOK_NAMES[book]
    reference = f"{book_name} {chapter}" + (f":{verse}" if verse is not None else "")
    title = f"{reference} Greek–Hebrew Interlinear | GHE Interlinear"
    description = f"Compare the Septuagint Greek and Masoretic Hebrew of {reference} with aligned English glosses and CATSS notes."
    base = "../" * base_depth
    selected = [item for item in verses if verse is None or int(item["verse"]) == verse]
    body = "".join(static_verse_markup(book, item, site_url) for item in selected)
    parent_url = f"{site_url}{book}/{chapter}/"
    nav = passage_nav(previous_url, parent_url, next_url)
    body = nav + body + nav

    breadcrumb_items = [
        {"@type": "ListItem", "position": 1, "name": "GHE Interlinear", "item": site_url},
        {"@type": "ListItem", "position": 2, "name": book_name, "item": f"{site_url}passages.html#{book}"},
        {"@type": "ListItem", "position": 3, "name": f"{book_name} {chapter}", "item": parent_url},
    ]
    if verse is not None:
        breadcrumb_items.append({"@type": "ListItem", "position": 4, "name": reference, "item": canonical})
    structured = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebPage", "name": title, "description": description, "url": canonical, "isPartOf": {"@type": "WebSite", "name": "GHE Interlinear", "url": site_url}},
            {"@type": "BreadcrumbList", "itemListElement": breadcrumb_items},
        ],
    }

    # Keep the book directory and worked example on the landing page.
    page = re.sub(r'(<section class="hero"[^>]*>).*?(</section>)',
                  r'\1\n        <p class="hero-copy">Explore the Septuagint and Masoretic Text through their aligned phrases, including additions and omissions preserved by CATSS.</p>\n      \2', template, count=1, flags=re.S)
    page = page.replace('<meta charset="UTF-8" />', f'<meta charset="UTF-8" />\n    <base href="{base}" />')
    page = re.sub(r'<meta name="description" content="[^"]*" />', f'<meta name="description" content="{html.escape(description, quote=True)}" />', page, count=1)
    page = page.replace('<meta name="app-root" content="./" />', f'<meta name="app-root" content="./" />\n    <meta name="passage-book" content="{book}" />\n    <meta name="passage-chapter" content="{chapter}" />' + (f'\n    <meta name="passage-verse" content="{verse}" />' if verse is not None else ""))
    page = re.sub(r'<link rel="canonical" href="[^"]*" />', f'<link rel="canonical" href="{canonical}" />', page, count=1)
    page = re.sub(r'<title>.*?</title>', f'<title>{html.escape(title)}</title>', page, count=1)
    page = page.replace('</head>', f'    <script type="application/ld+json">{json.dumps(structured, ensure_ascii=False, separators=(",", ":"))}</script>\n  </head>', 1)
    page = re.sub(r'<h2 id="passage-title">.*?</h2>', f'<h2 id="passage-title">{html.escape(reference)}</h2>', page, count=1)
    page = re.sub(r'<div id="status" class="status" role="status">.*?</div>', '<div id="status" class="status" role="status"></div>', page, count=1)
    page = re.sub(r'<div id="verses" class="verses" aria-live="polite"></div>', f'<div id="verses" class="verses display-greek-hebrew" aria-live="polite">{body}</div>', page, count=1)
    return page


def index_page(chapters: list[tuple[str, int, list[dict]]], site_url: str) -> str:
    def alignment_percentage(verses: list[dict]) -> int:
        cells = [
            chunk
            for verse in verses
            for chunk in verse["chunks"]
            if chunk.get("greek") or chunk.get("hebrew")
        ]
        aligned = sum(bool(chunk.get("greek") and chunk.get("hebrew")) for chunk in cells)
        return round(100 * aligned / len(cells)) if cells else 0

    sections: list[str] = []
    for book, book_name in BOOK_NAMES.items():
        rows = [(chapter, verses) for current, chapter, verses in chapters if current == book]
        links = "".join(
            f'<li><a data-verses="{",".join(str(v["verse"]) for v in verses)}" href="{book}/{chapter}/">{book_name} {chapter}</a>'
            f'<span class="passage-stats"><b>{len(verses)} verses</b><b>{alignment_percentage(verses)}% Alignment</b></span></li>'
            for chapter, verses in rows
        )
        sections.append(f'<section class="guide-section" id="{book}"><h2>{book_name}</h2><ul class="passage-grid">{links}</ul></section>')
    return f'''<!doctype html>
<html lang="en"><head><meta charset="UTF-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" />
<meta name="description" content="Browse every indexed Pentateuch chapter in the GHE Greek–Hebrew Interlinear." /><meta name="robots" content="index,follow" />
<link rel="canonical" href="{site_url}passages.html" /><title>Browse the Pentateuch | GHE Interlinear</title>
<link rel="preconnect" href="https://fonts.googleapis.com" /><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans:wght@400;600&amp;display=swap" rel="stylesheet" /><link rel="stylesheet" href="styles.css" /></head>
<body><header class="site-header"><a class="brand" href="./"><span class="brand-mark">G·H</span><span><strong>GHE Interlinear</strong><small>Septuagint · Masoretic Text</small></span></a>
<nav class="header-links"><a class="source-badge" href="notes.html">Notes guide</a></nav></header>
<main class="guide-main"><section class="guide-intro"><p class="guide-eyebrow">Passage index</p><h1>Browse the Pentateuch</h1><p class="guide-lede">Browse by chapter or enter a chapter or verse reference.</p>
<form id="reference-search" hidden><label for="reference">Passage reference</label>
<input id="reference" required placeholder="Genesis 1:3" /><button type="submit">Open passage</button>
<p id="reference-error" role="status"></p></form><script src="reference-search.js" defer></script></section>{''.join(sections)}</main>
<footer><span>GHE Interlinear</span><p>Greek–Hebrew alignment data prepared from the CATSS Parallel Aligned Text.</p></footer></body></html>'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-url", default=DEFAULT_SITE_URL, help="Absolute public URL ending in /")
    parser.add_argument("--output-root", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    site_url = args.site_url.rstrip("/") + "/"
    project_root = Path(__file__).resolve().parent
    output_root = args.output_root.resolve()
    template = (project_root / "index.html").read_text(encoding="utf-8")
    chapters: list[tuple[str, int, list[dict]]] = []
    for book, path in chapter_files(project_root / "data"):
        document = json.loads(path.read_text(encoding="utf-8"))
        chapters.append((book, int(path.stem), document["verses"]))

    chapter_refs = [(book, chapter) for book, chapter, _ in chapters]
    verse_refs = [(book, chapter, int(verse["verse"])) for book, chapter, verses in chapters for verse in verses]
    chapter_position = {reference: index for index, reference in enumerate(chapter_refs)}
    verse_position = {reference: index for index, reference in enumerate(verse_refs)}

    for book in BOOK_NAMES:
        target = output_root / book
        if target.exists():
            shutil.rmtree(target)

    sitemap_urls: dict[str, list[str]] = {
        "core": [site_url, f"{site_url}passages.html", f"{site_url}notes.html", f"{site_url}genesis-1-1-guide.html"],
        **{book: [] for book in BOOK_NAMES},
    }
    for book, chapter, verses in chapters:
        chapter_index = chapter_position[(book, chapter)]
        previous_chapter = chapter_refs[chapter_index - 1] if chapter_index else None
        next_chapter = chapter_refs[chapter_index + 1] if chapter_index + 1 < len(chapter_refs) else None
        chapter_url = f"{site_url}{book}/{chapter}/"
        chapter_dir = output_root / book / str(chapter)
        chapter_dir.mkdir(parents=True, exist_ok=True)
        previous_url = f"{site_url}{previous_chapter[0]}/{previous_chapter[1]}/" if previous_chapter else None
        next_url = f"{site_url}{next_chapter[0]}/{next_chapter[1]}/" if next_chapter else None
        (chapter_dir / "index.html").write_text(render_page(template, book=book, chapter=chapter, verse=None, verses=verses, canonical=chapter_url, base_depth=2, previous_url=previous_url, next_url=next_url, site_url=site_url), encoding="utf-8")
        sitemap_urls[book].append(chapter_url)

        for verse in verses:
            number = int(verse["verse"])
            verse_index = verse_position[(book, chapter, number)]
            previous_verse = verse_refs[verse_index - 1] if verse_index else None
            next_verse = verse_refs[verse_index + 1] if verse_index + 1 < len(verse_refs) else None
            verse_url = f"{site_url}{book}/{chapter}/{number}/"
            verse_dir = chapter_dir / str(number)
            verse_dir.mkdir(exist_ok=True)
            previous_url = f"{site_url}{previous_verse[0]}/{previous_verse[1]}/{previous_verse[2]}/" if previous_verse else None
            next_url = f"{site_url}{next_verse[0]}/{next_verse[1]}/{next_verse[2]}/" if next_verse else None
            (verse_dir / "index.html").write_text(render_page(template, book=book, chapter=chapter, verse=number, verses=verses, canonical=verse_url, base_depth=3, previous_url=previous_url, next_url=next_url, site_url=site_url), encoding="utf-8")
            sitemap_urls[book].append(verse_url)

    (output_root / "passages.html").write_text(index_page(chapters, site_url), encoding="utf-8")
    urls = [url for group in sitemap_urls.values() for url in group]
    urlset = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(
        f"  <url><loc>{html.escape(url)}</loc></url>\n" for url in urls
    ) + "</urlset>\n"
    (output_root / "sitemap.xml").write_text(urlset, encoding="utf-8")
    (output_root / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {site_url}sitemap.xml\n", encoding="utf-8")
    (output_root / ".nojekyll").touch()
    total_urls = sum(len(urls) for urls in sitemap_urls.values())
    print(f"Generated {len(chapters)} chapter pages and {len(verse_refs)} verse pages ({total_urls} URLs in sitemap.xml).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
