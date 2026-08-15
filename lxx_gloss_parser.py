#!/usr/bin/env python3
"""Attach Rahlfs-1935 Greek occurrence glosses to CATSS chunks."""

from __future__ import annotations

import html
import re
import unicodedata
from bisect import bisect_left
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from translation_text import apply_translation_policy


BOOK_CODES = {
    "Gen": "Gen",
    "Genesis": "Gen",
    "Exod": "Exod",
    "Exodus": "Exod",
    "Lev": "Lev",
    "Leviticus": "Lev",
    "Num": "Num",
    "Numbers": "Num",
    "Deut": "Deut",
    "Deuteronomy": "Deut",
}


def _verse_number(reference: str) -> int:
    """Collapse Rahlfs subverses such as 35.12a into their CATSS verse."""
    match = re.match(r"(\d+)", reference.rsplit(".", 1)[1])
    if not match:
        raise ValueError(f"Invalid Rahlfs verse reference: {reference}")
    return int(match.group(1))


def _greek_key(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower().replace("ς", "σ"))
    return "".join(char for char in text if "\u0370" <= char <= "\u03ff")


def _near_greek_key(left: str, right: str) -> bool:
    ratio = SequenceMatcher(None, left, right, autojunk=False).ratio()
    return ratio >= 0.84 or (
        len(left) == len(right)
        and len(left) >= 5
        and sum(a != b for a, b in zip(left, right)) == 1
    ) or (
        min(len(left), len(right)) >= 5
        and (left + "ν" == right or right + "ν" == left)
    )


def _rows(path: Path, columns: int) -> list[list[str]]:
    rows = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        parts = line.split("\t", columns - 1)
        if len(parts) == columns:
            rows.append(parts)
    return rows


def _clean_gloss(value: str) -> str:
    value = re.sub(r"<br\s*/?>", " ", value, flags=re.IGNORECASE)
    value = html.unescape(value)
    value = re.sub(r"(?:\s*;\s*)+", "; ", value).strip(" ;")
    return apply_translation_policy(value)


@lru_cache(maxsize=4)
def parse_rahlfs_surface_glosses(repo: Path) -> dict[str, dict]:
    """Return surface forms whose lexical gloss is unambiguous across the LXX."""
    occurrences = [
        (int(index), int(lexeme), surface)
        for index, lexeme, surface in _rows(repo / "01_wordlist_unicode/text_accented.csv", 3)
    ]
    glosses = {
        int(lexeme): _clean_gloss(gloss)
        for lexeme, gloss in _rows(repo / "12-Marvel.Bible/06-gloss.csv", 2)
    }
    candidates: dict[str, list[dict]] = {}
    for index, lexeme, surface in occurrences:
        gloss = glosses.get(lexeme, "")
        if not gloss:
            continue
        candidates.setdefault(_greek_key(surface), []).append({
            "greek": surface,
            "english": gloss,
            "lexeme_id": lexeme,
            "occurrence_id": index,
            "source": "lxx-rahlfs-1935",
            "match": "unambiguous-surface-form",
        })
    return {
        key: units[0]
        for key, units in candidates.items()
        if len({unit["english"] for unit in units}) == 1
    }


@lru_cache(maxsize=4)
def _rahlfs_tables(repo: Path) -> tuple[list[tuple[int, str]], list[tuple[int, int, str]], dict[int, str]]:
    """Load immutable Rahlfs lookup tables once per parser process."""
    verse_rows = _rows(repo / "08_versification/ossp/versification_original.csv", 2)
    verse_starts = [(int(index), reference) for index, reference in verse_rows]
    occurrences = [
        (int(index), int(lexeme), surface)
        for index, lexeme, surface in _rows(repo / "01_wordlist_unicode/text_accented.csv", 3)
    ]
    glosses = {
        int(lexeme): _clean_gloss(gloss)
        for lexeme, gloss in _rows(repo / "12-Marvel.Bible/06-gloss.csv", 2)
    }
    return verse_starts, occurrences, glosses


def parse_rahlfs_chapter(repo: Path, book: str, chapter: int) -> dict[int, list[dict]]:
    """Read the repository's occurrence, versification, and gloss tables."""
    book_code = BOOK_CODES.get(book)
    if not book_code:
        raise ValueError(f"No Rahlfs book-code mapping configured for {book}")

    verse_starts, occurrences, glosses = _rahlfs_tables(repo.resolve())

    requested = []
    prefix = f"{book_code}.{chapter}."
    for position, (start, reference) in enumerate(verse_starts):
        if not reference.startswith(prefix):
            continue
        end = verse_starts[position + 1][0] if position + 1 < len(verse_starts) else 10**12
        verse = _verse_number(reference)
        requested.append((verse, start, end))

    chapter_words: dict[int, list[dict]] = {}
    occurrence_indexes = [index for index, _, _ in occurrences]
    for verse, start, end in requested:
        left = bisect_left(occurrence_indexes, start)
        right = bisect_left(occurrence_indexes, end)
        chapter_words.setdefault(verse, []).extend([
            {
                "greek": surface,
                "english": glosses.get(lexeme, ""),
                "lexeme_id": lexeme,
                "occurrence_id": index,
                "source": "lxx-rahlfs-1935",
            }
            for index, lexeme, surface in occurrences[left:right]
        ])
    return chapter_words


def attach_rahlfs_glosses(document: dict, repo: Path, chapter: int) -> dict:
    """Attach every Greek occurrence to the CATSS chunk containing that word."""
    first_verse = document["verses"][0]
    book = first_verse["book"]
    source_words = parse_rahlfs_chapter(repo, book, chapter)
    surface_glosses = parse_rahlfs_surface_glosses(repo.resolve())
    referenced_chapters: dict[int, dict[int, list[dict]]] = {}
    stats = {"words": 0, "matched": 0, "unresolved": 0}

    # Verse divisions are not always identical in CATSS and the Rahlfs
    # occurrence tables.  Build a conservative chapter-wide alignment so an
    # exact run of Greek can still receive its occurrence glosses when only
    # the verse boundary moved.  Per-verse matching below remains primary.
    chapter_displayed = [
        (verse["verse"], token)
        for verse in document["verses"]
        for chunk in verse["chunks"]
        for token in (chunk.get("greek") or "").split()
    ]
    chapter_source = [
        word
        for verse_number in sorted(source_words)
        for word in source_words[verse_number]
    ]
    chapter_matcher = SequenceMatcher(
        None,
        [_greek_key(token) for _, token in chapter_displayed],
        [_greek_key(word["greek"]) for word in chapter_source],
        autojunk=False,
    )
    chapter_exact: dict[tuple[int, int], dict] = {}
    chapter_approximate: dict[tuple[int, int], dict] = {}
    seen_in_verse: dict[int, int] = {}
    display_positions: list[tuple[int, int]] = []
    for verse_number, _token in chapter_displayed:
        local_index = seen_in_verse.get(verse_number, 0)
        display_positions.append((verse_number, local_index))
        seen_in_verse[verse_number] = local_index + 1
    for tag, left_start, left_end, right_start, _right_end in chapter_matcher.get_opcodes():
        if tag == "replace" and left_end - left_start == _right_end - right_start:
            for offset in range(left_end - left_start):
                display_key = _greek_key(chapter_displayed[left_start + offset][1])
                source_key = _greek_key(chapter_source[right_start + offset]["greek"])
                if _near_greek_key(display_key, source_key):
                    chapter_approximate[display_positions[left_start + offset]] = chapter_source[right_start + offset]
            continue
        if tag != "equal":
            continue
        for offset in range(left_end - left_start):
            chapter_exact[display_positions[left_start + offset]] = chapter_source[right_start + offset]

    for verse in document["verses"]:
        words = source_words.get(verse["verse"], [])
        displayed = [
            (chunk, token)
            for chunk in verse["chunks"]
            for token in (chunk.get("greek") or "").split()
        ]
        matcher = SequenceMatcher(
            None,
            [_greek_key(token) for _, token in displayed],
            [_greek_key(word["greek"]) for word in words],
            autojunk=False,
        )
        matches: dict[int, int] = {}
        approximate_units: dict[int, dict] = {}
        matched_source: set[int] = set()
        for tag, left_start, left_end, right_start, right_end in matcher.get_opcodes():
            if tag == "replace" and left_end - left_start == right_end - right_start:
                for offset in range(left_end - left_start):
                    display_key = _greek_key(displayed[left_start + offset][1])
                    source_key = _greek_key(words[right_start + offset]["greek"])
                    if _near_greek_key(display_key, source_key):
                        approximate_units[left_start + offset] = words[right_start + offset]
                        matched_source.add(right_start + offset)
                continue
            if tag != "equal":
                continue
            for offset in range(left_end - left_start):
                matches[left_start + offset] = right_start + offset
                matched_source.add(right_start + offset)

        # CATSS explicitly records where displaced Greek is printed in the
        # LXX (for example [37.3] throughout Exod 35–40).  Resolve those
        # chunks against that Rahlfs verse instead of the MT verse address.
        explicit_units: dict[int, dict] = {}
        placement_groups: dict[tuple[int, int], list[int]] = {}
        for display_index, (chunk, _token) in enumerate(displayed):
            for placement in chunk.get("placement_references", []):
                reference = re.search(r"(\d+)\.(\d+)", placement)
                if reference:
                    key = (int(reference.group(1)), int(reference.group(2)))
                    placement_groups.setdefault(key, []).append(display_index)
                    break
                local_reference = re.search(r"\[\[?(\d+)\]?", placement)
                if local_reference:
                    key = (chapter, int(local_reference.group(1)))
                    placement_groups.setdefault(key, []).append(display_index)
                    break
        for (reference_chapter, reference_verse), display_indexes in placement_groups.items():
            if reference_chapter not in referenced_chapters:
                referenced_chapters[reference_chapter] = parse_rahlfs_chapter(
                    repo, book, reference_chapter
                )
            referenced = referenced_chapters[reference_chapter].get(reference_verse, [])
            reference_matcher = SequenceMatcher(
                None,
                [_greek_key(displayed[index][1]) for index in display_indexes],
                [_greek_key(word["greek"]) for word in referenced],
                autojunk=False,
            )
            for tag, left_start, left_end, right_start, _right_end in reference_matcher.get_opcodes():
                if tag != "equal":
                    continue
                for offset in range(left_end - left_start):
                    explicit_units[display_indexes[left_start + offset]] = referenced[right_start + offset]
            for display_index in display_indexes:
                if display_index in explicit_units:
                    continue
                display_key = _greek_key(displayed[display_index][1])
                candidates = [word for word in referenced if _greek_key(word["greek"]) == display_key]
                if not candidates:
                    candidates = [
                        word for word in referenced
                        if _near_greek_key(display_key, _greek_key(word["greek"]))
                    ]
                if candidates and len({word["english"] for word in candidates}) == 1:
                    explicit_units[display_index] = candidates[0]

        display_cursor = 0
        for chunk in verse["chunks"]:
            chunk_words = (chunk.get("greek") or "").split()
            if not chunk_words:
                continue
            units = []
            for displayed_word in chunk_words:
                stats["words"] += 1
                source_index = matches.get(display_cursor)
                if display_cursor in explicit_units:
                    units.append(explicit_units[display_cursor])
                    stats["matched"] += 1
                elif display_cursor in approximate_units:
                    units.append({**approximate_units[display_cursor], "greek": displayed_word, "match": "near-surface-form"})
                    stats["matched"] += 1
                elif source_index is None:
                    chapter_unit = chapter_exact.get((verse["verse"], display_cursor))
                    chapter_near_unit = chapter_approximate.get((verse["verse"], display_cursor))
                    fallback = surface_glosses.get(_greek_key(displayed_word))
                    if chapter_unit:
                        units.append({**chapter_unit, "match": "chapter-sequence"})
                        stats["matched"] += 1
                    elif chapter_near_unit:
                        units.append({**chapter_near_unit, "greek": displayed_word, "match": "chapter-near-surface-form"})
                        stats["matched"] += 1
                    elif fallback:
                        units.append({**fallback, "greek": displayed_word})
                        stats["matched"] += 1
                    else:
                        units.append({
                            "greek": displayed_word,
                            "english": "",
                            "source": "lxx-rahlfs-1935",
                            "unresolved": True,
                        })
                        stats["unresolved"] += 1
                else:
                    units.append(words[source_index])
                    stats["matched"] += 1
                display_cursor += 1
            chunk["greek_english"] = units
        unmatched_source = [word for index, word in enumerate(words) if index not in matched_source]
        if unmatched_source:
            verse["unresolved_greek_english"] = unmatched_source
            stats["unresolved"] += len(unmatched_source)

    document.setdefault("sources", []).append({
        "id": "lxx-rahlfs-1935",
        "title": "LXX-Rahlfs-1935 English Gloss",
        "creator": "Eliran Wong",
        "url": "https://github.com/eliranwong/LXX-Rahlfs-1935",
        "license": "CC BY-NC-SA 4.0",
        "license_url": "https://creativecommons.org/licenses/by-nc-sa/4.0/",
        "attribution": "LXX-Rahlfs-1935, Copyright 2017 Eliran Wong; based on CATSS/CCAT materials.",
        "changes": "English lexical glosses were joined to Rahlfs Greek occurrences and embedded in CATSS phrase chunks; HTML separators were converted to plain text.",
    })
    document["greek_english_import"] = stats
    return document
