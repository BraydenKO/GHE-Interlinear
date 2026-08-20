#!/usr/bin/env python3
"""Attach occurrence-addressable UXLC pointing to generated passage JSON."""

from __future__ import annotations

import argparse
import json
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path


UXLC_SOURCE = {
    "id": "uxlc-2.5",
    "title": "Unicode/XML Leningrad Codex (UXLC 2.5)",
    "url": "https://www.tanach.us/",
    "attribution": "Unicode/XML Leningrad Codex: UXLC 2.5 (27.6), Tanach.us Inc., 1 Apr 2026.",
}

BOOK_XML = {
    "genesis": "Genesis.xml",
    "exodus": "Exodus.xml",
    "leviticus": "Leviticus.xml",
    "numbers": "Numbers.xml",
    "deuteronomy": "Deuteronomy.xml",
}


def consonants(text: str) -> str:
    """Return Hebrew letters only, ignoring points, accents, punctuation and CGJ."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(character for character in decomposed if "\u05d0" <= character <= "\u05ea")


def display_word(text: str) -> str:
    """Keep letters and combining marks, but omit maqaf/sof-pasuq punctuation."""
    return "".join(
        character for character in text.strip()
        if "\u05d0" <= character <= "\u05ea"
        or unicodedata.category(character) in {"Mn", "Mc"}
    )


def read_book(path: Path) -> dict[tuple[int, int], list[dict]]:
    root = ET.parse(path).getroot()
    verses: dict[tuple[int, int], list[dict]] = {}
    for chapter in root.findall(".//c"):
        chapter_number = int(chapter.attrib["n"])
        for verse in chapter.findall("./v"):
            counts: Counter[str] = Counter()
            words = []
            # q/k are UXLC textual words too; iterating descendant w elements
            # preserves their document order without importing note markup.
            for element in verse.iter("w"):
                pointed = display_word("".join(element.itertext()))
                key = consonants(pointed)
                if not key:
                    continue
                counts[key] += 1
                words.append({
                    "consonantal": key,
                    "occurrence": counts[key],
                    "pointed": pointed,
                })
            verses[(chapter_number, int(verse.attrib["n"]))] = words
    return verses


def attach_pointing(document: dict, uxlc_verses: dict[tuple[int, int], list[dict]]) -> list[str]:
    warnings = []
    sources = document.setdefault("sources", [])
    if not any(source.get("id") == UXLC_SOURCE["id"] for source in sources):
        sources.append(UXLC_SOURCE.copy())

    for verse in document.get("verses", []):
        reference = (int(verse["chapter"]), int(verse["verse"]))
        words = uxlc_verses.get(reference, [])
        verse["hebrew_pointed_words"] = words
        lookup = {(word["consonantal"], word["occurrence"]): index for index, word in enumerate(words)}
        catss_counts: Counter[str] = Counter()
        for chunk in verse.get("chunks", []):
            indices = []
            for raw_word in (chunk.get("hebrew") or "").split():
                key = consonants(raw_word)
                if not key:
                    continue
                catss_counts[key] += 1
                index = lookup.get((key, catss_counts[key]))
                if index is not None:
                    indices.append(index)
                else:
                    warnings.append(
                        f'{verse.get("book", "?")} {reference[0]}:{reference[1]}: '
                        f'no UXLC match for {key} occurrence {catss_counts[key]}'
                    )
            if indices:
                chunk["hebrew_pointed_word_indices"] = indices
            else:
                chunk.pop("hebrew_pointed_word_indices", None)
    return warnings


def enrich_file(json_path: Path, xml_path: Path) -> list[str]:
    document = json.loads(json_path.read_text(encoding="utf-8"))
    warnings = attach_pointing(document, read_book(xml_path))
    json_path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return warnings


def main() -> None:
    parser = argparse.ArgumentParser(description="Add UXLC niqqud and cantillation to passage JSON.")
    parser.add_argument("xml", type=Path, help="UXLC book XML")
    parser.add_argument("json", type=Path, nargs="+", help="generated chapter JSON files")
    args = parser.parse_args()
    verses = read_book(args.xml)
    for path in args.json:
        document = json.loads(path.read_text(encoding="utf-8"))
        warnings = attach_pointing(document, verses)
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for warning in warnings:
            # Windows consoles commonly default to cp1252; keep diagnostics
            # printable without changing the UTF-8 data written above.
            print(warning.encode("ascii", "backslashreplace").decode("ascii"))


if __name__ == "__main__":
    main()
