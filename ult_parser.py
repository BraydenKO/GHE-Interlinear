#!/usr/bin/env python3
"""Extract ULT USFM3 Hebrew-English alignments and attach them to CATSS JSON."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from translation_text import apply_translation_policy


# USFM poetry and paragraph markers may share the verse line (for example,
# ``\q1 \v 2`` throughout Genesis 49).  The verse marker is still the
# authoritative boundary even when it is not the first marker on the line.
VERSE_MARKER_RE = re.compile(r"(?:^|\n)[^\n]*?\\v\s+(\d+)\s+")
EVENT_RE = re.compile(
    r"\\zaln-s\s+\|(?P<attrs>.*?)\\\*"
    r"|(?P<end>\\zaln-e\\\*)"
    r"|\\w\s+(?P<word>[^|\\]+)\|.*?\\w\*",
    re.DOTALL,
)
ATTRIBUTE_RE = re.compile(r'(x-[\w-]+)="([^"]*)"')


def _hebrew_key(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if "\u05d0" <= char <= "\u05ea")


def _chapter_text(usfm: str, chapter: int) -> str:
    marker = re.search(rf"(?:^|\n)\\c\s+{chapter}\s*(?:\n|$)", usfm)
    if not marker:
        raise ValueError(f"ULT chapter {chapter} not found")
    following = re.search(r"(?:^|\n)\\c\s+\d+\s*(?:\n|$)", usfm[marker.end() :])
    end = marker.end() + following.start() if following else len(usfm)
    return usfm[marker.end() : end]


def parse_ult_alignments(path: Path, chapter: int) -> dict[int, list[dict]]:
    """Return source-linked English groups for every requested ULT verse."""
    chapter_text = _chapter_text(path.read_text(encoding="utf-8-sig"), chapter)
    markers = list(VERSE_MARKER_RE.finditer(chapter_text))
    verses: dict[int, list[dict]] = {}
    for position, marker in enumerate(markers):
        verse_number = int(marker.group(1))
        end = markers[position + 1].start() if position + 1 < len(markers) else len(chapter_text)
        verse_text = chapter_text[marker.end() : end]
        stack: list[dict] = []
        groups: list[dict] = []
        for event in EVENT_RE.finditer(verse_text):
            if event.group("attrs") is not None:
                attrs = dict(ATTRIBUTE_RE.findall(event.group("attrs")))
                stack.append({
                    "content": attrs.get("x-content", ""),
                    "occurrence": int(attrs.get("x-occurrence", "1")),
                    "strong": attrs.get("x-strong"),
                    "lemma": attrs.get("x-lemma"),
                    "morph": attrs.get("x-morph"),
                })
            elif event.group("end") is not None:
                if stack:
                    stack.pop()
            else:
                word = event.group("word").strip()
                if not word or not stack:
                    continue
                sources = tuple(
                    (item["content"], item["occurrence"], item["strong"], item["lemma"], item["morph"])
                    for item in stack
                )
                if groups and groups[-1]["_source_key"] == sources:
                    groups[-1]["english"] += f" {word}"
                else:
                    groups.append({
                        "english": word,
                        "sources": [dict(item) for item in stack],
                        "_source_key": sources,
                    })
        for group in groups:
            group.pop("_source_key", None)
        normalized_counts: dict[str, int] = {}
        normalized_occurrences: dict[tuple, int] = {}
        for group in groups:
            for source in group["sources"]:
                key = _hebrew_key(source["content"])
                signature = (source["content"], source.get("strong"), source["occurrence"])
                if signature not in normalized_occurrences:
                    normalized_counts[key] = normalized_counts.get(key, 0) + 1
                    normalized_occurrences[signature] = normalized_counts[key]
                source["normalized_occurrence"] = normalized_occurrences[signature]
        verses[verse_number] = groups
    return verses


def _source_target(source: dict, chunks: list[dict]) -> int | None:
    key = _hebrew_key(source["content"])
    if not key:
        return None
    match_keys = {key}
    # In the Pentateuch the feminine pronoun may be written consonantally
    # הוא but read hî. Some sources retain that spelling while CATSS displays
    # היא. Only admit the alternative when ULT explicitly marks it feminine.
    if key == "הוא" and "3fs" in (source.get("morph") or ""):
        match_keys.add("היא")
    # Retain duplicate indexes when a CATSS chunk contains the same word twice;
    # ULT occurrence numbers distinguish those two token occurrences.
    exact_candidates = [
        index for index, chunk in enumerate(chunks)
        for word in (chunk.get("hebrew") or "").split()
        if _hebrew_key(word) in match_keys
    ]
    candidates = exact_candidates or [
        index for index, chunk in enumerate(chunks)
        if any(candidate in _hebrew_key(chunk.get("hebrew") or "") for candidate in match_keys)
    ]
    occurrence = source.get("normalized_occurrence", source.get("occurrence", 1))
    return candidates[occurrence - 1] if occurrence <= len(candidates) else None


def _phrase_targets(sources: list[dict], chunks: list[dict]) -> list[int] | None:
    """Find one unambiguous consecutive CATSS occurrence of a ULT source phrase."""
    source_keys = [_hebrew_key(source["content"]) for source in sources]
    if len(source_keys) < 2 or not all(source_keys):
        return None
    tokens = [
        (_hebrew_key(word), chunk_index)
        for chunk_index, chunk in enumerate(chunks)
        for word in (chunk.get("hebrew") or "").split()
    ]
    matches = []
    for start in range(len(tokens) - len(source_keys) + 1):
        if [key for key, _ in tokens[start : start + len(source_keys)]] == source_keys:
            matches.append(sorted({index for _, index in tokens[start : start + len(source_keys)]}))
    return matches[0] if len(matches) == 1 else None


def _compact_phrase_targets(sources: list[dict], chunks: list[dict]) -> list[int] | None:
    """Match a phrase even when ULT and CATSS divide Hebrew prefixes differently."""
    wanted = "".join(_hebrew_key(source["content"]) for source in sources)
    if not wanted:
        return None
    tokens = [
        (_hebrew_key(word), chunk_index)
        for chunk_index, chunk in enumerate(chunks)
        for word in (chunk.get("hebrew") or "").split()
    ]
    matches = []
    for start in range(len(tokens)):
        combined = ""
        for end in range(start, len(tokens)):
            combined += tokens[end][0]
            if combined == wanted:
                matches.append(sorted({index for _, index in tokens[start:end + 1]}))
                break
            if len(combined) >= len(wanted):
                break
    return matches[0] if len(matches) == 1 else None


def attach_ult(document: dict, ult_path: Path, chapter: int, version: str) -> dict:
    """Attach confidently matched ULT groups; retain unresolved groups per verse."""
    alignments = parse_ult_alignments(ult_path, chapter)
    # CATSS follows the Hebrew chapter division here: its Gen 32:1 is Gen
    # 31:55 in common English versification, while CATSS 32:2-33 correspond
    # to ULT 32:1-32.
    if document["verses"][0].get("book") in {"Gen", "Genesis"} and chapter == 32:
        previous = parse_ult_alignments(ult_path, 31)
        shifted = {1: previous.get(55, [])}
        shifted.update({verse + 1: groups for verse, groups in alignments.items()})
        alignments = shifted
    if document["verses"][0].get("book") in {"Exod", "Exodus"}:
        if chapter == 7:
            following = parse_ult_alignments(ult_path, 8)
            alignments.update({verse + 25: following.get(verse, []) for verse in range(1, 5)})
        elif chapter == 8:
            alignments = {
                verse: alignments.get(verse + 4, [])
                for verse in range(1, 29)
            }
        elif chapter == 21:
            following = parse_ult_alignments(ult_path, 22)
            alignments[37] = following.get(1, [])
        elif chapter == 22:
            alignments = {
                verse: alignments.get(verse + 1, [])
                for verse in range(1, 31)
            }
    if document["verses"][0].get("book") in {"Lev", "Leviticus"}:
        # CATSS uses the traditional Hebrew division at the Leviticus 5/6
        # boundary. CATSS 5:20-26 are ULT 6:1-7, while CATSS 6:1-23
        # correspond to ULT 6:8-30.
        if chapter == 5:
            following = parse_ult_alignments(ult_path, 6)
            alignments.update({
                verse + 19: following.get(verse, [])
                for verse in range(1, 8)
            })
        elif chapter == 6:
            alignments = {
                verse: alignments.get(verse + 7, [])
                for verse in range(1, 24)
            }
    if document["verses"][0].get("book") in {"Num", "Numbers"}:
        if chapter == 17:
            previous = parse_ult_alignments(ult_path, 16)
            alignments = {
                **{
                    verse: previous.get(verse + 35, [])
                    for verse in range(1, 16)
                },
                **{
                    verse + 15: groups
                    for verse, groups in alignments.items()
                },
            }
        elif chapter in {25, 26}:
            # English ULT 26:1 is divided between CATSS 25:19 and 26:1.
            source_groups = parse_ult_alignments(ult_path, 26).get(1, [])
            target_verse = next((
                verse for verse in document["verses"]
                if verse["verse"] == (19 if chapter == 25 else 1)
            ), None)
            if target_verse is not None:
                matching_groups = [
                    group for group in source_groups
                    if (
                        _phrase_targets(group["sources"], target_verse["chunks"])
                        or all(
                            _source_target(source, target_verse["chunks"]) is not None
                            for source in group["sources"]
                        )
                    )
                ]
                if chapter == 25:
                    alignments[19] = matching_groups
                else:
                    alignments[1] = matching_groups
        elif chapter == 30:
            previous = parse_ult_alignments(ult_path, 29)
            alignments = {
                1: previous.get(40, []),
                **{
                    verse + 1: groups
                    for verse, groups in alignments.items()
                },
            }
    if document["verses"][0].get("book") in {"Deut", "Deuteronomy"}:
        if chapter == 4:
            # CATSS omits the 4:25 header and prints its text at the start of
            # the 4:26 block.
            alignments[26] = alignments.get(25, []) + alignments.get(26, [])
        elif chapter == 13:
            previous = parse_ult_alignments(ult_path, 12)
            alignments = {
                1: previous.get(32, []),
                **{
                    verse + 1: groups
                    for verse, groups in alignments.items()
                },
            }
        elif chapter == 23:
            previous = parse_ult_alignments(ult_path, 22)
            alignments = {
                1: previous.get(30, []),
                **{
                    verse + 1: groups
                    for verse, groups in alignments.items()
                },
            }
        elif chapter == 28:
            # CATSS has no 28:64 header: the material represented by English
            # 28:64 and 28:65 is combined under CATSS 28:65. Its 28:69 is the
            # verse conventionally numbered 29:1 in English editions.
            following = parse_ult_alignments(ult_path, 29)
            alignments[65] = alignments.get(64, []) + alignments.get(65, [])
            alignments[69] = following.get(1, [])
        elif chapter == 29:
            alignments = {
                verse: alignments.get(verse + 1, [])
                for verse in range(1, 29)
            }
    stats = {"groups": 0, "matched": 0, "unresolved": 0, "multi_chunk": 0}
    for verse in document["verses"]:
        groups = alignments.get(verse["verse"], [])
        unresolved = []
        for group in groups:
            stats["groups"] += 1
            phrase_targets = (
                _phrase_targets(group["sources"], verse["chunks"])
                or _compact_phrase_targets(group["sources"], verse["chunks"])
            )
            targets = set(phrase_targets) if phrase_targets else {
                target for source in group["sources"]
                if (target := _source_target(source, verse["chunks"])) is not None
            }
            unit = {
                "english": apply_translation_policy(group["english"]),
                "hebrew_sources": [source["content"] for source in group["sources"]],
                "strong": [source["strong"] for source in group["sources"] if source.get("strong")],
                "source": "ult-v" + version,
            }
            if len(targets) == 1:
                target_chunk = verse["chunks"][targets.pop()]
                existing = next((
                    item for item in target_chunk.get("hebrew_english", [])
                    if item["hebrew_sources"] == unit["hebrew_sources"]
                ), None)
                if existing:
                    existing["english"] += " " + unit["english"]
                else:
                    target_chunk.setdefault("hebrew_english", []).append(unit)
                stats["matched"] += 1
            elif len(targets) > 1:
                unit["target_chunks"] = sorted(targets)
                first_target = min(targets)
                verse["chunks"][first_target].setdefault("hebrew_english", []).append(unit)
                for covered_target in sorted(targets)[1:]:
                    verse["chunks"][covered_target]["hebrew_english_covered_by"] = first_target
                stats["matched"] += 1
                stats["multi_chunk"] += 1
            else:
                if len(targets) > 1:
                    unit["target_chunks"] = sorted(targets)
                    stats["multi_chunk"] += 1
                unresolved.append(unit)
                stats["unresolved"] += 1
        if unresolved:
            verse["unresolved_hebrew_english"] = unresolved

    document.setdefault("sources", []).append(
        {
            "id": "ult-v" + version,
            "title": "Literal Text",
            "creator": "unfoldingWord",
            "version": version,
            "url": "https://www.unfoldingword.org/ult",
            "license": "CC BY-SA 4.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
            "attribution": "The original work by unfoldingWord is available from unfoldingword.org/ult.",
            "changes": "Hebrew-English alignment groups were extracted from USFM3 and matched to CATSS Hebrew chunks; display formatting and data structure were changed.",
        }
    )
    document["hebrew_english_import"] = stats
    return document
