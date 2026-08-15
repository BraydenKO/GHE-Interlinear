"""Apply reviewed, persistent source-alignment overrides to generated JSON."""

from __future__ import annotations

import json
from pathlib import Path


def _target_chunk(chunks: list[dict], target: dict) -> int | None:
    if "chunk" in target:
        index = int(target["chunk"])
        return index if 0 <= index < len(chunks) else None
    side = "hebrew" if "hebrew" in target else "greek"
    text = target.get(side)
    candidates = [index for index, chunk in enumerate(chunks) if chunk.get(side) == text]
    occurrence = int(target.get("occurrence", 1))
    return candidates[occurrence - 1] if 0 < occurrence <= len(candidates) else None


def apply_manual_overrides(document: dict, path: Path) -> dict:
    overrides = json.loads(path.read_text(encoding="utf-8-sig"))
    applied = []
    for override in overrides.get("hebrew_english", []):
        verse = next((
            item for item in document["verses"]
            if item.get("book") == override["book"]
            and item["chapter"] == override["chapter"]
            and item["verse"] == override["verse"]
        ), None)
        if verse is None:
            continue
        unresolved = verse.get("unresolved_hebrew_english", [])
        unit_index = next((
            index for index, unit in enumerate(unresolved)
            if unit.get("english") == override["english"]
            and (
                "hebrew_sources" not in override
                or unit.get("hebrew_sources") == override.get("hebrew_sources")
            )
        ), None)
        target_index = _target_chunk(verse["chunks"], override["target"])
        if unit_index is None or target_index is None:
            continue
        unit = unresolved.pop(unit_index)
        unit["manual_override"] = {
            "file": path.name,
            "reason": override.get("reason", "Reviewed manual alignment"),
        }
        target_chunk = verse["chunks"][target_index]
        target_chunk.setdefault("hebrew_english", []).append(unit)
        note = override.get("note")
        if note and note not in target_chunk.setdefault("manual_notes", []):
            target_chunk["manual_notes"].append(note)
        if not unresolved:
            verse.pop("unresolved_hebrew_english", None)
        stats = document.get("hebrew_english_import", {})
        stats["unresolved"] = max(0, stats.get("unresolved", 0) - 1)
        stats["matched"] = stats.get("matched", 0) + 1
        applied.append({
            "kind": "hebrew_english",
            "book": override["book"],
            "chapter": override["chapter"],
            "verse": override["verse"],
            "english": override["english"],
            "target_chunk": target_index,
        })
    for override in overrides.get("greek_english", []):
        verse = next((
            item for item in document["verses"]
            if item.get("book") == override["book"]
            and item["chapter"] == override["chapter"]
            and item["verse"] == override["verse"]
        ), None)
        if verse is None:
            continue
        requested = override["greek"].split()
        glosses = override["english"]
        if len(requested) != len(glosses):
            continue
        units = [
            unit
            for chunk in verse["chunks"]
            for unit in chunk.get("greek_english", [])
            if unit.get("unresolved")
        ]
        start = next((
            index for index in range(len(units) - len(requested) + 1)
            if [unit.get("greek") for unit in units[index:index + len(requested)]] == requested
        ), None)
        if start is None:
            continue
        for unit, english in zip(units[start:start + len(requested)], glosses):
            unit["english"] = english
            unit.pop("unresolved", None)
            unit["manual_override"] = {
                "file": path.name,
                "reason": override.get("reason", "Reviewed manual lexical gloss"),
            }
        stats = document.get("greek_english_import", {})
        stats["unresolved"] = max(0, stats.get("unresolved", 0) - len(requested))
        stats["matched"] = stats.get("matched", 0) + len(requested)
        applied.append({
            "kind": "greek_english",
            "book": override["book"],
            "chapter": override["chapter"],
            "verse": override["verse"],
            "english": " ".join(glosses),
            "greek": override["greek"],
        })
    for override in overrides.get("greek_notes", []):
        verse = next((
            item for item in document["verses"]
            if item.get("book") == override["book"]
            and item["chapter"] == override["chapter"]
            and item["verse"] == override["verse"]
        ), None)
        if verse is None:
            continue
        candidates = [
            (index, chunk)
            for index, chunk in enumerate(verse["chunks"])
            if chunk.get("greek") == override["greek"]
        ]
        occurrence = int(override.get("occurrence", 1))
        if not (0 < occurrence <= len(candidates)):
            continue
        target_index, target_chunk = candidates[occurrence - 1]
        note = override["note"]
        if note not in target_chunk.setdefault("manual_notes", []):
            target_chunk["manual_notes"].append(note)
        applied.append({
            "kind": "greek_note",
            "book": override["book"],
            "chapter": override["chapter"],
            "verse": override["verse"],
            "english": "",
            "greek": override["greek"],
            "target_chunk": target_index,
        })
    if applied:
        document["manual_overrides"] = {"file": path.name, "applied": applied}
    return document
