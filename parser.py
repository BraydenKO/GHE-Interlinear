#!/usr/bin/env python3
"""Parse CATSS Hebrew/Greek parallel files into lossless JSON chunks.

The parser deliberately does not resolve CATSS's scholarly annotations.  It
keeps the original columns and exposes common annotations as metadata while
providing convenient Unicode display strings.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, TextIO

from ult_parser import attach_ult
from lxx_gloss_parser import attach_rahlfs_glosses
from manual_overrides import apply_manual_overrides


VERSE_RE = re.compile(r"^(.+?)\s+(\d+):(\d+)\s*$")
REFERENCE_RE = re.compile(r"<([^>]+)>")
BRACE_RE = re.compile(r"\{([^}]*)\}")
SQUARE_REFERENCE_RE = re.compile(r"\[\[?[^\]]+\]\]?")

HEBREW_LETTERS = {
    ")": "א", "B": "ב", "G": "ג", "D": "ד", "H": "ה", "W": "ו",
    "Z": "ז", "X": "ח", "+": "ט", "Y": "י", "K": "כ", "L": "ל",
    "M": "מ", "N": "נ", "S": "ס", "(": "ע", "P": "פ", "C": "צ",
    "Q": "ק", "R": "ר", "$": "ש", "&": "ש", "#": "ש", "T": "ת",
}
HEBREW_FINALS = {"כ": "ך", "מ": "ם", "נ": "ן", "פ": "ף", "צ": "ץ"}

GREEK_LETTERS = {
    "A": "α", "B": "β", "G": "γ", "D": "δ", "E": "ε", "Z": "ζ",
    "H": "η", "Q": "θ", "I": "ι", "K": "κ", "L": "λ", "M": "μ",
    "N": "ν", "C": "ξ", "O": "ο", "P": "π", "R": "ρ", "S": "σ",
    "J": "ς", "T": "τ", "U": "υ", "F": "φ", "X": "χ", "Y": "ψ",
    "W": "ω", "V": "ϝ",
}
GREEK_MARKS = {
    ")": "\u0313",  # smooth breathing
    "(": "\u0314",  # rough breathing
    "/": "\u0301",  # acute
    "\\": "\u0300",  # grave
    "=": "\u0342",  # circumflex/perispomeni
    "+": "\u0308",  # diaeresis
    "|": "\u0345",  # iota subscript
}

# Markers whose meaning is documented by CATSS.  Longer strings come first.
KNOWN_MARKERS = (
    "{..d}", "{..r}", "{..p}", "{..~}", "{...}", "---", "--+", "~~~",
    "''", "=%vap", "=%vpa", "=%p+", "=p%-", "=;", "=%p", "=%", "=+",
    "=@", "=:", "=v", "=r", "{d}", "{x}", "{p}", "{s}", "{t}",
    "{v}", "{*}", "{**}", "?", "~", "^^^", "^", "<sp>",
)

CATSS_SOURCE = {
    "id": "catss-parallel",
    "title": "CATSS Parallel Aligned Hebrew-Aramaic and Greek Texts",
    "url": "https://ccat.sas.upenn.edu/gopher/text/religion/biblical/parallel/",
    "attribution": "Prepared by the CATSS project under the direction of Emanuel Tov and Robert A. Kraft; provisional parallel alignment based on the Michigan-Claremont BHS consonantal text and TLG LXX.",
}


@dataclass
class Verse:
    book: str
    chapter: int
    verse: int
    chunks: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "book": self.book,
            "chapter": self.chapter,
            "verse": self.verse,
            "chunks": self.chunks,
        }


def read_catss(path: Path) -> Iterable[str]:
    """Read old CATSS files without assuming that they are UTF-8."""
    data = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(encoding).splitlines()
        except UnicodeDecodeError:
            continue
    raise UnicodeError(f"Could not decode {path}")


def _strip_annotations(value: str, *, side: str) -> str | None:
    value = value.strip()
    if not value or (side == "hebrew" and value.startswith("--+")):
        return None
    if side == "hebrew" and value.startswith("="):
        return None

    # A {!} editorial annotation may carry a lowercase classification suffix
    # (for example {!}aj, {!}nd, {!}p).  The suffix is metadata too, not Hebrew.
    value = re.sub(r"\{!\}(?:[a-z]+)?[+-]?", "", value)
    # Braced material is CATSS editorial notation on either side, never stable
    # running text. It remains available in raw and annotations metadata.
    value = BRACE_RE.sub("", value)
    # Some long annotations open in one alignment row and close in the next.
    # Remove either fragment from display while retaining the untouched raw
    # columns; a stray extra closing brace is likewise editorial punctuation.
    value = re.sub(r"\{[^}]*$", "", value)
    value = re.sub(r"^[^{]*\}", "", value)
    value = value.replace("}", " ")

    # Column a is the MT text.  Everything introduced by an equals marker is
    # column b or annotation, except an equals sign inside Greek beta code.
    if side == "hebrew":
        value = re.split(r"\s+=", value, maxsplit=1)[0]
        value = re.sub(r"(?:^|\s)\.[a-z]+[()+-]*(?=\s|$)", " ", value)
        value = re.sub(r"(?:^|\s)-%[a-z]+(?=\s|$)", " ", value)
        value = re.sub(r"^(?:\^|~~~)\s+", "", value)
        value = re.sub(r"\s+(?:\^|\^\^\^)$", "", value)
        # In Hebrew Beta Code, "+" normally represents tet.  CATSS also uses
        # the complete token "--+" as an alignment control, however, so it
        # must be removed before character conversion (Gen 32:24).
        value = re.sub(r"(?:^|\s)--\+(?=\s|$)", " ", value)
        # A standalone hash or quote/minus token is CATSS alignment/editorial
        # structure, not Hebrew text. Keep these characters when embedded in
        # a Beta Code word, where they can have a transliteration function.
        value = re.sub(r"(?:^|\s)(?:#|''|-{1,3}[+?=]?)(?=\s|$)", " ", value)
        # A handful of wrapped CATSS references leave a numeric closing
        # fragment in the next row (for example ``38.29^>`` or ``35.15>``).
        value = re.sub(r"(?:^|\s)(?:\d+(?:\.\d+)+\^?>?|>)(?=\s|$)", " ", value)
        value = value.replace("^", " ")
    else:
        # CATSS uses one or more carets as alignment/transposition controls.
        # They may occur inside a Greek phrase (Gen 1:2: H( ^ DE\ GH=), so
        # remove all of them from display text.  The raw column still retains
        # the notation and _metadata records it as a marker.
        value = value.replace("^", " ")
        # A CATSS minus marker can follow real Greek in the same alignment
        # cell (Gen 2:14: KAI\ ---); it is structural notation, not text.
        value = re.sub(r"(?:^|\s)---(?:''|(?=\s|$))", " ", value)
        value = re.sub(r"(?:^|\s)(?:---\?|--\+|''|#)(?=\s|$)", " ", value)
        # References such as [46c] and [[51]] tell CATSS where displaced
        # material is printed; they are notes, not words in the LXX text.
        value = SQUARE_REFERENCE_RE.sub(" ", value)

    value = REFERENCE_RE.sub("", value)
    value = value.replace("<sp>", "")
    # A standalone question mark qualifies CATSS's alignment judgment; it is
    # not part of either biblical text.
    value = re.sub(r"(?:^|\s)\?(?=\s|$)", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    if value == "---":
        return None
    return value or None


def hebrew_to_unicode(value: str | None) -> str | None:
    if value is None:
        return None
    result: list[str] = []
    for char in value:
        if char == "/":  # CATSS morphological separator
            continue
        result.append(HEBREW_LETTERS.get(char, char))

    text = "".join(result)
    chars = list(text)
    for index, char in enumerate(chars):
        if char not in HEBREW_FINALS:
            continue
        following = chars[index + 1] if index + 1 < len(chars) else ""
        if not following or following.isspace() or following == "-":
            chars[index] = HEBREW_FINALS[char]
    return "".join(chars)


def greek_to_unicode(value: str | None) -> str | None:
    if value is None:
        return None

    output: list[str] = []
    index = 0
    capital = False
    while index < len(value):
        char = value[index]
        if char == "*":
            capital = True
            index += 1
            continue
        if char in GREEK_LETTERS:
            base = GREEK_LETTERS[char]
            if char == "S":
                rest = value[index + 1 :]
                if not re.match(r"^[)(/\\=+|]*[A-Z]", rest):
                    base = "ς"
            if capital:
                base = base.upper()
                capital = False
            index += 1
            marks: list[str] = []
            while index < len(value) and value[index] in GREEK_MARKS:
                marks.append(GREEK_MARKS[value[index]])
                index += 1
            output.append(unicodedata.normalize("NFC", base + "".join(marks)))
            continue
        output.append(char)
        index += 1
    return "".join(output)


def _metadata(hebrew_raw: str, greek_raw: str) -> dict:
    combined = f"{hebrew_raw} {greek_raw}"
    markers: list[str] = []
    for marker in KNOWN_MARKERS:
        present = marker in combined
        if marker == "=+":
            # ``+`` is also the Hebrew Beta Code letter tet. Thus ``=+HR``
            # is a retroversion such as טהר, not the standalone CATSS =+
            # annotation for a grammatical-number difference.
            present = re.search(r"(?<!\S)=\+(?=\s|$)", combined) is not None
        if (
            present
            and marker not in {"--+", "---", "''"}
            and not any(marker in longer_marker for longer_marker in markers)
        ):
            markers.append(marker)
    references = [reference for reference in REFERENCE_RE.findall(combined) if reference != "sp"]
    placement_references = SQUARE_REFERENCE_RE.findall(combined)
    annotations = [
        hebrew_to_unicode(annotation) for annotation in BRACE_RE.findall(hebrew_raw)
    ] + [
        greek_to_unicode(annotation) for annotation in BRACE_RE.findall(greek_raw)
    ]
    metadata: dict = {}
    if markers:
        metadata["markers"] = markers
    if references:
        metadata["references"] = references
    if placement_references:
        metadata["placement_references"] = list(dict.fromkeys(placement_references))
    if annotations:
        metadata["annotations"] = annotations
    retroversion = re.search(r"=;(.+?)(?=\s+<|\s+=|$)", hebrew_raw)
    if retroversion:
        source = retroversion.group(1).replace("''", " ").strip()
        if source:
            metadata["retroversion_hebrew"] = hebrew_to_unicode(source)
            metadata["retroversion_type"] = "contextual"
    else:
        # A plain equals sign introduces CATSS column b: a proposed Hebrew
        # parent-text reading behind the Greek. Do not confuse its first Beta
        # Code character with an annotation (notably + = Hebrew tet).
        candidates = re.finditer(
            r"(?<!\S)=([^\s].*?)(?=\s+=|\s+<|\s+\.[a-z]|\s+\{|\s+#|$)",
            hebrew_raw,
        )
        for candidate in candidates:
            source = candidate.group(1).strip()
            if (
                source == "+"
                or re.match(r"^(?:%|p%|@|:|v(?:pa|ap)?(?:\s|$)|r(?:\s|$))", source)
            ):
                continue
            source = re.sub(r"^\?+", "", source).strip()
            cleaned = _strip_annotations(source, side="hebrew") if source else None
            if cleaned:
                metadata["retroversion_hebrew"] = hebrew_to_unicode(cleaned)
                metadata["retroversion_type"] = "direct"
                break
    return metadata


def parse_chunk(hebrew_raw: str, greek_raw: str) -> dict:
    hebrew_beta = _strip_annotations(hebrew_raw, side="hebrew")
    greek_beta = _strip_annotations(greek_raw, side="greek")
    chunk = {
        "hebrew": hebrew_to_unicode(hebrew_beta),
        "greek": greek_to_unicode(greek_beta),
        "alignment": (
            "both" if hebrew_beta is not None and greek_beta is not None
            else "hebrew_only" if hebrew_beta is not None
            else "greek_only" if greek_beta is not None
            else "annotation_only"
        ),
        "raw": {"hebrew": hebrew_raw, "greek": greek_raw},
    }
    if hebrew_beta is not None:
        chunk["beta_code_hebrew"] = hebrew_beta
    if greek_beta is not None:
        chunk["beta_code_greek"] = greek_beta
    chunk.update(_metadata(hebrew_raw, greek_raw))
    return chunk


def parse_lines(
    lines: Iterable[str], chapter: int | None = None, verse: int | None = None
) -> list[Verse]:
    verses: list[Verse] = []
    current: Verse | None = None
    highest_chapter: dict[str, int] = {}
    deferred: tuple[str, int, list[dict]] | None = None
    for line_number, line in enumerate(lines, start=1):
        header = VERSE_RE.match(line)
        if header:
            book, chapter_text, verse_text = header.groups()
            chapter_number = int(chapter_text)
            verse_number = int(verse_text)
            highest = highest_chapter.get(book, chapter_number)
            if chapter_number < highest:
                # A few CATSS files contain a mistyped, regressive chapter
                # header immediately before the correctly numbered header
                # (for example Num 6:45 inside Num 26). Preserve its rows and
                # prepend them when the corrected reference arrives.
                current = None
                deferred = (book, verse_number, [])
                continue
            highest_chapter[book] = max(highest, chapter_number)
            current = Verse(book, chapter_number, verse_number)
            if deferred and deferred[:2] == (book, verse_number):
                current.chunks.extend(deferred[2])
            deferred = None
            if (chapter is None or current.chapter == chapter) and (
                verse is None or current.verse == verse
            ):
                verses.append(current)
            continue
        if not line.strip():
            continue
        if deferred is None and (current is None or current not in verses):
            continue
        columns = line.split("\t")
        if len(columns) != 2:
            if re.fullmatch(r"[A-Z0-9()/\\=+|?'*]+", line.strip()):
                target_chunks = deferred[2] if deferred is not None and current is None else current.chunks
                if target_chunks:
                    previous = target_chunks[-1]["raw"]
                    target_chunks[-1] = parse_chunk(
                        previous["hebrew"], previous["greek"] + line.strip()
                    )
                continue
            raise ValueError(
                f"Line {line_number}: expected two tab-separated columns, got {len(columns)}"
            )
        if deferred is not None and current is None:
            deferred[2].append(parse_chunk(columns[0], columns[1]))
            continue
        current.chunks.append(parse_chunk(columns[0], columns[1]))
    # CATSS occasionally contains a stray verse header followed only by an
    # editorial control row (for example ``Exod 1:10`` between 35:18–19).
    # Such a block is not a biblical verse and must not shadow the real verse
    # when translation layers are attached by chapter-and-verse key.
    textual = [
        item for item in verses
        if any(chunk.get("alignment") != "annotation_only" for chunk in item.chunks)
    ]
    merged: list[Verse] = []
    by_reference: dict[tuple[str, int, int], Verse] = {}
    for item in textual:
        key = (item.book, item.chapter, item.verse)
        existing = by_reference.get(key)
        if existing is None:
            by_reference[key] = item
            merged.append(item)
        else:
            existing.chunks.extend(item.chunks)
    return merged


def _text_targets(verse: Verse, side: str, text: str, strip_waw: bool = False) -> list[int]:
    forms = [text]
    if strip_waw and side == "hebrew" and text.startswith("ו") and len(text) > 1:
        forms.append(text[1:])
    for form in forms:
        exact = [index for index, chunk in enumerate(verse.chunks) if chunk.get(side) == form]
        if exact:
            return exact
        if " " not in form:
            token_matches = [
                index
                for index, chunk in enumerate(verse.chunks)
                if form in (chunk.get(side) or "").split()
            ]
            if token_matches:
                return token_matches
    return []


def _add_note_link(chunk: dict, label: str, verse: Verse, index: int, side: str) -> None:
    link = {
        "label": label,
        "target": {
            "chapter": verse.chapter,
            "verse": verse.verse,
            "chunk": index,
            "side": side,
        },
    }
    chunk.setdefault("note_links", []).append(link)


def resolve_note_links(verses: list[Verse]) -> None:
    """Resolve explicit note references using conservative textual context."""
    verse_map = {(verse.chapter, verse.verse): verse for verse in verses}
    retro_entries = []
    for verse in verses:
        for chunk_index, chunk in enumerate(verse.chunks):
            chunk.pop("note_links", None)
            source = chunk.get("retroversion_hebrew")
            if source:
                target_verse = verse
                references = chunk.get("references", [])
                if references:
                    if len(references) != 1:
                        target_verse = None
                    else:
                        match = re.fullmatch(r"(\d+)\.(\d+)", references[0])
                        target_verse = verse_map.get((int(match.group(1)), int(match.group(2)))) if match else None
                if target_verse is not None:
                    retro_entries.append({
                        "verse": verse,
                        "chunk": chunk,
                        "chunk_index": chunk_index,
                        "source": source,
                        "target_verse": target_verse,
                        "candidates": _text_targets(target_verse, "hebrew", source, strip_waw=True),
                    })

    # Resolve unique targets first, then disambiguate repetitions by the order of
    # neighboring retroversions that point into the same target verse.
    for entry in retro_entries:
        if len(entry["candidates"]) == 1:
            entry["target_index"] = entry["candidates"][0]
    for entry in retro_entries:
        if "target_index" in entry or not entry["candidates"]:
            continue
        peers = [
            other for other in retro_entries
            if other["verse"] is entry["verse"]
            and other["target_verse"] is entry["target_verse"]
            and "target_index" in other
        ]
        previous = [other["target_index"] for other in peers if other["chunk_index"] < entry["chunk_index"]]
        following = [other["target_index"] for other in peers if other["chunk_index"] > entry["chunk_index"]]
        lower = max(previous) if previous else -1
        upper = min(following) if following else len(entry["target_verse"].chunks)
        candidates = [index for index in entry["candidates"] if lower < index < upper]
        if len(candidates) == 1:
            entry["target_index"] = candidates[0]
    for entry in retro_entries:
        if "target_index" in entry:
            _add_note_link(entry["chunk"], f'=; {entry["source"]}', entry["target_verse"], entry["target_index"], "hebrew")

    for verse in verses:
        caret_chunks = []
        for chunk_index, chunk in enumerate(verse.chunks):
            for annotation in chunk.get("annotations", []):
                label = f"{{{annotation}}}"
                if annotation == "...":
                    # Bare {...} names no separate displayed target.
                    continue
                else:
                    target_text = None
                    for prefix in ("...?", "..^", "..."):
                        if annotation.startswith(prefix):
                            target_text = annotation[len(prefix) :]
                            break
                    if not target_text:
                        continue
                    target_side = "greek" if re.search(r"[\u0370-\u03ff\u1f00-\u1fff]", target_text) else "hebrew"
                    candidates = _text_targets(verse, target_side, target_text)
                    if not candidates:
                        continue
                    distances = [abs(index - chunk_index) for index in candidates]
                    nearest = min(distances)
                    nearest_candidates = [index for index, distance in zip(candidates, distances) if distance == nearest]
                    if len(nearest_candidates) == 1:
                        target_index = nearest_candidates[0]
                    else:
                        # A leading ellipsis points back to material already
                        # displayed; use that direction only as a tie-breaker.
                        previous_candidates = [index for index in nearest_candidates if index < chunk_index]
                        if len(previous_candidates) != 1:
                            continue
                        target_index = previous_candidates[0]
                _add_note_link(chunk, label, verse, target_index, target_side)

            if "^^^" in chunk.get("markers", []):
                caret_chunks.append((chunk_index, chunk))

        # A paired ^^^ marks the two ends of a transposition. Link each end to
        # the displayed text at the other end when the sides are unambiguous.
        if len(caret_chunks) == 2:
            (first_index, first), (second_index, second) = caret_chunks
            if first.get("hebrew") and not first.get("greek") and second.get("greek") and not second.get("hebrew"):
                _add_note_link(first, "^^^", verse, second_index, "greek")
                _add_note_link(second, "^^^", verse, first_index, "hebrew")
            elif first.get("greek") and not first.get("hebrew") and second.get("hebrew") and not second.get("greek"):
                _add_note_link(first, "^^^", verse, second_index, "hebrew")
                _add_note_link(second, "^^^", verse, first_index, "greek")

    # Keep unresolved note structure explicit. Ordinary, unannotated chunks do
    # not receive this field; a note-bearing chunk with [] was considered but
    # intentionally could not be assigned a target.
    for verse in verses:
        for chunk in verse.chunks:
            if any(chunk.get(key) for key in ("annotations", "markers", "references")):
                chunk.setdefault("note_links", [])


def build_document(source: Path, verses: list[Verse]) -> dict:
    resolve_note_links(verses)
    return {
        "format": "ghe-interlinear-catss-v1",
        "source": source.name,
        "sources": [CATSS_SOURCE.copy()],
        "verses": [verse.as_dict() for verse in verses],
    }


def write_json(document: dict, output: TextIO) -> None:
    json.dump(document, output, ensure_ascii=False, indent=2)
    output.write("\n")


def _hebrew_warning_key(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if "\u05d0" <= char <= "\u05ea")


def document_warnings(document: dict) -> list[str]:
    """Describe alignments that merit human review without altering JSON."""
    warnings: list[str] = []
    for verse in document.get("verses", []):
        reference = f'{verse.get("book", "?")} {verse.get("chapter", "?")}:{verse.get("verse", "?")}'
        for unit in verse.get("unresolved_hebrew_english", []):
            sources = " ".join(unit.get("hebrew_sources", [])) or "unknown Hebrew"
            warnings.append(
                f'{reference}: unresolved Hebrew-English group “{unit.get("english", "")}” from “{sources}”'
            )
        for unit in verse.get("unresolved_greek_english", []):
            warnings.append(
                f'{reference}: Rahlfs Greek occurrence “{unit.get("greek", "")}” has no CATSS word match'
            )
        for chunk_index, chunk in enumerate(verse.get("chunks", [])):
            for unit in chunk.get("greek_english", []):
                if unit.get("unresolved"):
                    warnings.append(
                        f'{reference} chunk {chunk_index + 1}: CATSS Greek word “{unit.get("greek", "")}” has no Rahlfs gloss match'
                    )
            hebrew_units = chunk.get("hebrew_english", [])
            spanning = [unit for unit in hebrew_units if len(unit.get("target_chunks", [])) > 1]
            for unit in spanning:
                targets = ", ".join(str(index + 1) for index in unit["target_chunks"])
                warnings.append(
                    f'{reference}: Hebrew-English group “{unit.get("english", "")}” spans CATSS chunks [{targets}]'
                )
            if hebrew_units and not spanning and chunk.get("hebrew"):
                displayed = _hebrew_warning_key(chunk["hebrew"])
                source_words = [
                    _hebrew_warning_key(item)
                    for unit in hebrew_units
                    for item in unit.get("hebrew_sources", [])
                    if _hebrew_warning_key(item)
                ]
                displayed_words = [
                    _hebrew_warning_key(item)
                    for item in chunk["hebrew"].split()
                    if _hebrew_warning_key(item)
                ]
                source = "".join(source_words)
                same_words_different_order = (
                    len(displayed_words) == len(source_words)
                    and Counter(displayed_words) == Counter(source_words)
                )
                display_tokens = chunk["hebrew"].split()
                common_words = [
                    _hebrew_warning_key(item)
                    for item in display_tokens
                    if not item.startswith("*") and _hebrew_warning_key(item)
                ]
                variant_readings = [
                    _hebrew_warning_key(item)
                    for item in display_tokens
                    if item.startswith("*") and _hebrew_warning_key(item)
                ]
                source_matches_explicit_variant = bool(variant_readings) and any(
                    source == "".join(common_words + [reading])
                    for reading in variant_readings
                )
                if (
                    displayed and source and displayed != source
                    and not same_words_different_order
                    and not source_matches_explicit_variant
                ):
                    warnings.append(
                        f'{reference} chunk {chunk_index + 1}: Hebrew-English source coverage “{source}” differs from CATSS “{displayed}”'
                    )
    for override in document.get("manual_overrides", {}).get("applied", []):
        warnings.append(
            f'{override["book"]} {override["chapter"]}:{override["verse"]}: applied manual {override["kind"]} override for “{override["english"]}”'
        )
    return warnings


def make_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert a CATSS .par file into aligned Hebrew/Greek JSON chunks."
    )
    parser.add_argument("file", type=Path, help="CATSS .par input file")
    parser.add_argument("--chapter", type=int, help="only parse this chapter")
    parser.add_argument("--verse", type=int, help="only parse this verse (requires --chapter)")
    parser.add_argument("-o", "--output", type=Path, help="output JSON (default: stdout)")
    parser.add_argument("--ult", type=Path, help="aligned unfoldingWord Literal Text USFM3 file")
    parser.add_argument("--ult-version", default="89", help="ULT source version (default: 89)")
    parser.add_argument("--lxx-gloss", type=Path, help="path to an LXX-Rahlfs-1935 repository checkout")
    parser.add_argument(
        "--overrides",
        type=Path,
        default=Path(__file__).with_name("manual_overrides.json"),
        help="reviewed alignment overrides JSON (default: manual_overrides.json)",
    )
    parser.add_argument(
        "--quiet-warnings",
        action="store_true",
        help="suppress human-review alignment warnings on stderr",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_argument_parser().parse_args(argv)
    if args.verse is not None and args.chapter is None:
        raise SystemExit("--verse requires --chapter")
    if args.ult is not None and args.chapter is None:
        raise SystemExit("--ult requires --chapter")
    if args.lxx_gloss is not None and args.chapter is None:
        raise SystemExit("--lxx-gloss requires --chapter")
    try:
        verses = parse_lines(read_catss(args.file), args.chapter, args.verse)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if not verses:
        print("error: no matching verses found", file=sys.stderr)
        return 1
    document = build_document(args.file, verses)
    if args.ult:
        document = attach_ult(document, args.ult, args.chapter, args.ult_version)
    if args.lxx_gloss:
        document = attach_rahlfs_glosses(document, args.lxx_gloss, args.chapter)
    if args.overrides and args.overrides.exists():
        document = apply_manual_overrides(document, args.overrides)
    if not args.quiet_warnings:
        for warning in document_warnings(document):
            print(f"warning: {warning}", file=sys.stderr)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", encoding="utf-8", newline="\n") as output:
            write_json(document, output)
    else:
        write_json(document, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
