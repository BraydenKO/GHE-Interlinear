import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

from ult_parser import attach_ult, _compact_phrase_targets, _source_target
from lxx_gloss_parser import attach_rahlfs_glosses, _verse_number
from translation_text import apply_translation_policy
from manual_overrides import apply_manual_overrides

# Python 3.9 ships a built-in module named ``parser`` that wins normal import
# resolution on some installations.  Load the requested parser.py CLI by path.
spec = importlib.util.spec_from_file_location(
    "catss_parallel_parser", Path(__file__).with_name("parser.py")
)
catss_parser = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = catss_parser
spec.loader.exec_module(catss_parser)

greek_to_unicode = catss_parser.greek_to_unicode
hebrew_to_unicode = catss_parser.hebrew_to_unicode
parse_chunk = catss_parser.parse_chunk
parse_lines = catss_parser.parse_lines
resolve_note_links = catss_parser.resolve_note_links
document_warnings = catss_parser.document_warnings


class ConversionTests(unittest.TestCase):
    def test_translation_divine_name_policy(self):
        self.assertEqual(apply_translation_policy("Yahweh spoke; yahweh's word"), "YKVK spoke; YKVK's word")

    def test_hebrew(self):
        self.assertEqual(hebrew_to_unicode("B/R)$YT"), "בראשית")
        self.assertEqual(hebrew_to_unicode("H/$MYM"), "השמים")

    def test_greek(self):
        self.assertEqual(greek_to_unicode("E)N A)RXH=|"), "ἐν ἀρχῇ")
        self.assertEqual(greek_to_unicode("O( QEO/S"), "ὁ θεός")


class UltAlignmentTests(unittest.TestCase):
    def test_feminine_pentateuch_pronoun_matches_catss_spelling(self):
        source = {"content": "הִוא", "morph": "He,Pp3fs", "occurrence": 1}
        self.assertEqual(_source_target(source, [{"hebrew": "היא"}]), 0)

    def test_compact_phrase_matching_tolerates_different_prefix_splits(self):
        sources = [{"content": "וְאֶת"}, {"content": "הַיְתֵדֹת"}]
        chunks = [{"hebrew": "ואת היתדת"}]
        self.assertEqual(_compact_phrase_targets(sources, chunks), [0])

    def test_repeated_words_in_a_consecutive_phrase_cover_every_chunk(self):
        usfm = (
            "\\id GEN\n\\c 1\n\\v 1 "
            "\\zaln-s |x-content=\"בין\" x-occurrence=\"1\"\\*"
            "\\zaln-s |x-content=\"עדר\" x-occurrence=\"1\"\\*"
            "\\zaln-s |x-content=\"ובין\" x-occurrence=\"1\"\\*"
            "\\zaln-s |x-content=\"עדר\" x-occurrence=\"2\"\\*"
            "\\w between|x-occurrence=\"1\"\\w* \\w each|x-occurrence=\"1\"\\w*"
            "\\zaln-e\\*\\zaln-e\\*\\zaln-e\\*\\zaln-e\\*\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "01-GEN.usfm"
            path.write_text(usfm, encoding="utf-8")
            document = {"verses": [{"book": "Gen", "verse": 1, "chunks": [
                {"hebrew": "עדר עדר"}, {"hebrew": "בין"}, {"hebrew": "עדר"},
                {"hebrew": "ובין"}, {"hebrew": "עדר"},
            ]}], "sources": []}
            attach_ult(document, path, 1, "test")
        unit = document["verses"][0]["chunks"][1]["hebrew_english"][0]
        self.assertEqual(unit["target_chunks"], [1, 2, 3, 4])
        self.assertEqual(document["hebrew_english_import"]["unresolved"], 0)

    def test_poetry_marker_before_verse_starts_a_new_verse(self):
        usfm = (
            "\\id GEN\n\\c 49\n\\v 1 "
            "\\zaln-s |x-content=\"אחד\" x-occurrence=\"1\"\\*"
            "\\w one|x-occurrence=\"1\"\\w*\\zaln-e\\*\n"
            "\\q1 \\v 2 "
            "\\zaln-s |x-content=\"שנים\" x-occurrence=\"1\"\\*"
            "\\w two|x-occurrence=\"1\"\\w*\\zaln-e\\*\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "01-GEN.usfm"
            path.write_text(usfm, encoding="utf-8")
            from ult_parser import parse_ult_alignments
            alignments = parse_ult_alignments(path, 49)
        self.assertEqual(alignments[1][0]["english"], "one")
        self.assertEqual(alignments[2][0]["english"], "two")

    def test_english_order_matches_catss_by_hebrew_content(self):
        usfm = (
            "\\id GEN\n\\c 1\n\\v 1 "
            "\\zaln-s |x-content=\"אלהים\" x-occurrence=\"1\"\\*"
            "\\w God|x-occurrence=\"1\"\\w*\\zaln-e\\* "
            "\\zaln-s |x-content=\"ברא\" x-occurrence=\"1\"\\*"
            "\\w created|x-occurrence=\"1\"\\w*\\zaln-e\\*\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "01-GEN.usfm"
            path.write_text(usfm, encoding="utf-8")
            document = {"verses": [{"verse": 1, "chunks": [
                {"hebrew": "בראשית"}, {"hebrew": "ברא"}, {"hebrew": "אלהים"}
            ]}]}
            attach_ult(document, path, 1, "test")
        self.assertEqual(document["verses"][0]["chunks"][1]["hebrew_english"][0]["english"], "created")
        self.assertEqual(document["verses"][0]["chunks"][2]["hebrew_english"][0]["english"], "God")

    def test_cantillation_variants_distinguish_repeated_hebrew_words(self):
        usfm = (
            "\\id GEN\n\\c 1\n\\v 1 "
            "\\zaln-s |x-content=\"אוֹר\" x-occurrence=\"1\" x-strong=\"H0216\"\\*"
            "\\w first|x-occurrence=\"1\"\\w*\\zaln-e\\* "
            "\\zaln-s |x-content=\"א֑וֹר\" x-occurrence=\"1\" x-strong=\"H0216\"\\*"
            "\\w second|x-occurrence=\"1\"\\w*\\zaln-e\\*\n"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "01-GEN.usfm"
            path.write_text(usfm, encoding="utf-8")
            document = {"verses": [{"verse": 1, "chunks": [{"hebrew": "אור"}, {"hebrew": "אור"}]}]}
            attach_ult(document, path, 1, "test")
        self.assertEqual(document["verses"][0]["chunks"][0]["hebrew_english"][0]["english"], "first")
        self.assertEqual(document["verses"][0]["chunks"][1]["hebrew_english"][0]["english"], "second")


class RahlfsGlossTests(unittest.TestCase):
    def test_rahlfs_subverse_suffix_collapses_to_catss_verse(self):
        self.assertEqual(_verse_number("Exod.35.12a"), 12)

    def test_exodus_rahlfs_book_code_is_supported(self):
        self.assertEqual(catss_parser.attach_rahlfs_glosses.__module__, "lxx_gloss_parser")
        from lxx_gloss_parser import BOOK_CODES
        self.assertEqual(BOOK_CODES["Exod"], "Exod")

    def test_occurrence_glosses_split_a_catss_phrase_into_words(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            (repo / "08_versification/ossp").mkdir(parents=True)
            (repo / "01_wordlist_unicode").mkdir()
            (repo / "12-Marvel.Bible").mkdir()
            (repo / "08_versification/ossp/versification_original.csv").write_text(
                "1\tGen.1.1\n3\tGen.1.2\n", encoding="utf-8"
            )
            (repo / "01_wordlist_unicode/text_accented.csv").write_text(
                "1\t1\tἐν\n2\t2\tἀρχῇ\n3\t3\tἡ\n", encoding="utf-8"
            )
            (repo / "12-Marvel.Bible/06-gloss.csv").write_text(
                "1\tin\n2\torigin;<br>beginning\n3\tthe\n", encoding="utf-8"
            )
            document = {
                "verses": [{"book": "Gen", "verse": 1, "chunks": [{"greek": "ἐν ἀρχῇ"}]}],
                "sources": [],
            }
            attach_rahlfs_glosses(document, repo, 1)

        units = document["verses"][0]["chunks"][0]["greek_english"]
        self.assertEqual([unit["greek"] for unit in units], ["ἐν", "ἀρχῇ"])
        self.assertEqual([unit["english"] for unit in units], ["in", "origin; beginning"])
        self.assertEqual(document["greek_english_import"]["unresolved"], 0)


class ManualOverrideTests(unittest.TestCase):
    def test_reviewed_hebrew_override_moves_an_unresolved_unit(self):
        document = {
            "verses": [{
                "book": "Gen", "chapter": 14, "verse": 2,
                "chunks": [{"hebrew": "*צביים **צבוים"}],
                "unresolved_hebrew_english": [{
                    "english": "Zeboiim", "hebrew_sources": ["צְבוֹיִ֔ים"], "source": "ult-vtest"
                }],
            }],
            "hebrew_english_import": {"matched": 0, "unresolved": 1},
        }
        override = {
            "hebrew_english": [{
                "book": "Gen", "chapter": 14, "verse": 2,
                "english": "Zeboiim", "hebrew_sources": ["צְבוֹיִ֔ים"],
                "target": {"hebrew": "*צביים **צבוים", "occurrence": 1},
                "reason": "reviewed",
            }]
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manual.json"
            import json
            path.write_text(json.dumps(override, ensure_ascii=False), encoding="utf-8")
            apply_manual_overrides(document, path)
        self.assertNotIn("unresolved_hebrew_english", document["verses"][0])
        unit = document["verses"][0]["chunks"][0]["hebrew_english"][0]
        self.assertEqual(unit["english"], "Zeboiim")
        self.assertEqual(unit["manual_override"]["reason"], "reviewed")

    def test_reviewed_greek_override_glosses_an_explicit_sequence(self):
        document = {
            "verses": [{
                "book": "Gen", "chapter": 31, "verse": 50,
                "chunks": [{"greek_english": [
                    {"greek": "ὁ", "english": "", "unresolved": True},
                    {"greek": "θεὸς", "english": "", "unresolved": True},
                ]}],
            }],
            "greek_english_import": {"matched": 0, "unresolved": 2},
        }
        override = {"greek_english": [{
            "book": "Gen", "chapter": 31, "verse": 50,
            "greek": "ὁ θεὸς", "english": ["the", "God"], "reason": "reviewed",
        }]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manual.json"
            import json
            path.write_text(json.dumps(override, ensure_ascii=False), encoding="utf-8")
            apply_manual_overrides(document, path)
        units = document["verses"][0]["chunks"][0]["greek_english"]
        self.assertEqual([unit["english"] for unit in units], ["the", "God"])
        self.assertTrue(all("unresolved" not in unit for unit in units))
        self.assertTrue(all(unit["manual_override"]["reason"] == "reviewed" for unit in units))


class ParsingTests(unittest.TestCase):
    def test_editorial_classification_suffix_is_not_hebrew_text(self):
        chunk = parse_chunk("G)H G)H {!}aj", "E)NDO/CWS")
        self.assertEqual(chunk["hebrew"], "גאה גאה")
        self.assertNotIn("aj", chunk["beta_code_hebrew"])

    def test_editorial_classification_plus_is_not_hebrew_tet(self):
        chunk = parse_chunk("YWMT {!}nd+", "QANATOU/SQW")
        self.assertEqual(chunk["hebrew"], "יומת")

    def test_dot_editorial_codes_are_not_hebrew_text(self):
        chunk = parse_chunk("B/HWCY)/Y .s .z", "W(S E)CH/GAGEN")
        self.assertEqual(chunk["hebrew"], "בהוציאי")

    def test_plus_terminated_editorial_codes_are_not_hebrew_tet(self):
        self.assertEqual(parse_chunk("MTNH .n+", "MANQANAIN")["hebrew"], "מתנה")
        self.assertEqual(parse_chunk("HNY) {!}+", "A)NANEU/WN")["hebrew"], "הניא")

    def test_compact_long_minus_is_not_greek_text(self):
        chunk = parse_chunk("BTYM", "---''")
        self.assertIsNone(chunk["greek"])

    def test_editorial_only_stray_verse_header_is_discarded(self):
        verses = parse_lines([
            "Exod 1:1",
            "W/)LH\tTAU=TA",
            "Exod 1:10",
            "\t#",
            "Exod 35:19",
            "W/)T BGDY\tKAI\\ TOU\\S XITW=NAS",
        ])
        self.assertEqual([(item.chapter, item.verse) for item in verses], [(1, 1), (35, 19)])

    def test_repeated_verse_blocks_are_merged_in_source_order(self):
        verses = parse_lines([
            "Exod 35:19",
            ")T BGDY\tKAI\\ TA\\S STOLA\\S",
            "Exod 1:10",
            "\t#",
            "Exod 35:19",
            "W/)T BGDY\tKAI\\ TOU\\S XITW=NAS",
        ])
        self.assertEqual(len(verses), 1)
        self.assertEqual(len(verses[0].chunks), 2)
        self.assertEqual(verses[0].chunks[1]["beta_code_hebrew"], "W/)T BGDY")

    def test_regressive_header_rows_move_to_corrected_chapter(self):
        lines = [
            "Num 26:44", "A\tA", "",
            "Num 6:45", "/BNY <sp>\t---", "",
            "Num 26:45", "BRY(H\tB", "",
        ]
        self.assertEqual(parse_lines(lines, chapter=6), [])
        verse = parse_lines(lines, chapter=26)[1]
        self.assertEqual(verse.verse, 45)
        self.assertEqual([chunk.get("hebrew") for chunk in verse.chunks], ["בני", "בריעה"])

    def test_wrapped_greek_beta_code_is_joined_to_previous_column(self):
        verses = parse_lines(["Num 20:17", "L)\tOU)DE\\ EU)W/", "NUMA", "(D\tE(/WS"])
        self.assertEqual(len(verses[0].chunks), 2)
        self.assertEqual(verses[0].chunks[0]["beta_code_greek"], "OU)DE\\ EU)W/NUMA")

    def test_wrapped_accented_greek_beta_code_is_joined(self):
        verses = parse_lines([
            "Deut 17:18", ")T M$NH H/TWRH\tTO\\ ", "DEUTERONO/MION"
        ])
        self.assertEqual(
            verses[0].chunks[0]["beta_code_greek"], "TO\\ DEUTERONO/MION"
        )

    def test_embedded_hebrew_minus_plus_marker_is_not_tet(self):
        chunk = parse_chunk(")T --+ <sp>", "PA/NTA")
        self.assertEqual(chunk["hebrew"], "את")
        self.assertIn("<sp>", chunk["markers"])
        self.assertNotIn("references", chunk)

    def test_review_warnings_cover_spans_coverage_and_greek_mismatches(self):
        document = {"verses": [{
            "book": "Gen", "chapter": 1, "verse": 1,
            "chunks": [
                {"hebrew": "עדר עדר", "hebrew_english": [{
                    "english": "each", "hebrew_sources": ["עדר"]
                }]},
                {"greek_english": [{"greek": "λόγος", "english": "", "unresolved": True}]},
                {"hebrew_english": [{
                    "english": "between each herd", "hebrew_sources": ["בין", "עדר"],
                    "target_chunks": [2, 3]
                }]},
            ],
        }]}
        warnings = document_warnings(document)
        self.assertTrue(any("source coverage" in warning for warning in warnings))
        self.assertTrue(any("no Rahlfs gloss match" in warning for warning in warnings))
        self.assertTrue(any("spans CATSS chunks" in warning for warning in warnings))

    def test_review_warning_allows_same_hebrew_words_in_translation_order(self):
        document = {"verses": [{
            "book": "Lev", "chapter": 5, "verse": 19,
            "chunks": [{
                "hebrew": "אשם הוא אשם",
                "hebrew_english": [
                    {"english": "It", "hebrew_sources": ["הוּא"]},
                    {"english": "is a guilt offering", "hebrew_sources": ["אָשָׁם"]},
                    {"english": "being guilty", "hebrew_sources": ["אָשֹׁם"]},
                ],
            }],
        }]}
        self.assertFalse(any(
            "source coverage" in warning for warning in document_warnings(document)
        ))

    def test_review_warning_allows_an_explicit_catss_hebrew_variant(self):
        document = {"verses": [{
            "book": "Lev", "chapter": 9, "verse": 22,
            "chunks": [{
                "hebrew": "את *ידו **ידיו",
                "hebrew_english": [{
                    "english": "his hands", "hebrew_sources": ["אֶת", "ידו"]
                }],
            }],
        }]}
        self.assertFalse(any(
            "source coverage" in warning for warning in document_warnings(document)
        ))

    def test_missing_sides(self):
        self.assertEqual(parse_chunk("W/YHY", "---")["alignment"], "hebrew_only")
        plus = parse_chunk("--+ =;W/YHY <1.7>", "KAI\\ E)GE/NETO")
        self.assertEqual(plus["alignment"], "greek_only")
        self.assertIsNone(plus["hebrew"])
        self.assertEqual(plus["references"], ["1.7"])

    def test_internal_caret_is_metadata_not_display_text(self):
        chunk = parse_chunk("W/H/)RC", "H( ^ DE\\ GH=")
        self.assertEqual(chunk["greek"], "ἡ δὲ γῆ")
        self.assertEqual(chunk["beta_code_greek"], "H( DE\\ GH=")
        self.assertIn("^", chunk["markers"])
        self.assertEqual(chunk["raw"]["greek"], "H( ^ DE\\ GH=")

    def test_questionable_minus_is_missing_display_text(self):
        chunk = parse_chunk("B/CLM/W", "--- ?")
        self.assertEqual(chunk["alignment"], "hebrew_only")
        self.assertIsNone(chunk["greek"])
        self.assertIn("?", chunk["markers"])
        self.assertNotIn("---", chunk["markers"])

    def test_trailing_minus_marker_is_not_a_greek_word(self):
        chunk = parse_chunk("W/NHR", "KAI\\ ---")
        self.assertEqual(chunk["greek"], "καὶ")

    def test_square_placement_reference_is_note_not_greek_text(self):
        chunk = parse_chunk("{...}", "EI)=PEN DE\\ [[51]]")
        self.assertEqual(chunk["greek"], "εἶπεν δὲ")
        self.assertEqual(chunk["placement_references"], ["[[51]]"])

    def test_split_brace_and_long_alignment_controls_are_not_greek(self):
        opening = parse_chunk("W/(NW", "KAI\\ TAPEINW/SOUSIN {d} {...KAI\\ #")
        closing = parse_chunk("#", "KAKW/SOUSIN}")
        self.assertEqual(opening["greek"], "καὶ ταπεινώσουσιν")
        self.assertIsNone(closing["greek"])
        self.assertIsNone(parse_chunk("W/YC)/HW", "--- ''")["greek"])
        self.assertIsNone(parse_chunk("KL", "--+")["greek"])

    def test_standalone_hebrew_structural_markers_are_not_text(self):
        self.assertIsNone(parse_chunk("#", "O( BA/TRAXOS")["hebrew"])
        self.assertEqual(parse_chunk("W/CPWY #", "E)PI/XRUSA")["hebrew"], "וצפוי")
        self.assertIsNone(parse_chunk("--- ''", "A)NH\\R")["hebrew"])
        self.assertEqual(parse_chunk("DLH DLH {!}-", "H)/NTLHSAN")["hebrew"], "דלה דלה")
        self.assertIsNone(parse_chunk("---+", "STERE/WMA")["hebrew"])
        self.assertIsNone(parse_chunk("38.29^>", "#")["hebrew"])

    def test_retroverted_tet_is_not_a_number_difference_marker(self):
        retroversion = parse_chunk("--+ '' =+HR", "KAQARW=N")
        self.assertNotIn("=+", retroversion.get("markers", []))
        self.assertEqual(retroversion["retroversion_hebrew"], "טהר")
        self.assertEqual(retroversion["retroversion_type"], "direct")
        definite = parse_chunk("--+ =H/+HR <sp>", "TW=N KAQARW=N")
        self.assertEqual(definite["retroversion_hebrew"], "הטהר")
        grammatical_number = parse_chunk("$B(YM =+ <sp>", "E(BDOMH/KONTA")
        self.assertIn("=+", grammatical_number["markers"])
        self.assertNotIn("retroversion_hebrew", grammatical_number)

    def test_hebrew_annotations_are_metadata_not_display_text(self):
        reconstructed = parse_chunk("{...?B/CLM/W} B/CLM =%p", "KAT' EI)KO/NA")
        self.assertEqual(reconstructed["hebrew"], "בצלם")
        self.assertEqual(reconstructed["annotations"], ["...?בצלמו"])
        self.assertIn("=%p", reconstructed["markers"])
        self.assertNotIn("=%", reconstructed["markers"])
        placeholder = parse_chunk("{...}", "SPORI/MOU")
        self.assertEqual(placeholder["alignment"], "greek_only")
        self.assertIsNone(placeholder["hebrew"])
        self.assertEqual(placeholder["annotations"], ["..."])

    def test_hebrew_caret_controls_never_become_display_text(self):
        chunk = parse_chunk("^^^ ^ =L/MYN/W", "KATA\\ GE/NOS")
        self.assertIsNone(chunk["hebrew"])
        self.assertEqual(chunk["greek"], "κατὰ γένος")

    def test_hebrew_only_equals_control_has_no_display_text(self):
        self.assertIsNone(parse_chunk("=+", "---")["hebrew"])

    def test_contextual_retroversion_preserves_exact_hebrew_source(self):
        chunk = parse_chunk("--+ =;W/YHY <1.7>", "KAI\\ E)GE/NETO")
        self.assertNotIn("--+", chunk["markers"])
        self.assertEqual(chunk["retroversion_hebrew"], "ויהי")

    def test_visually_redundant_long_plus_marker_is_not_a_note(self):
        chunk = parse_chunk("--+ '' =;W/YQWW", "KAI\\ SUNH/XQH")
        self.assertNotIn("''", chunk["markers"])
        self.assertIn("=;", chunk["markers"])

    def test_explicit_note_links_resolve_unique_targets(self):
        verses = parse_lines([
            "Gen 1:6",
            "--+ =;W/YHY <1.7>\tKAI\\ E)GE/NETO",
            "Gen 1:7",
            "W/YHY\t---",
            "Gen 1:29",
            "ZR(\t{..^SPORI/MOU}",
            "{...}\tSPORI/MOU",
        ])
        resolve_note_links(verses)
        retroversion = verses[0].chunks[0]["note_links"][0]
        self.assertEqual(retroversion["label"], "=; ויהי")
        self.assertEqual(retroversion["target"]["verse"], 7)
        displaced = verses[2].chunks[0]["note_links"][0]
        self.assertEqual(displaced["label"], "{..^σπορίμου}")
        self.assertEqual(displaced["target"]["chunk"], 1)
        self.assertEqual(verses[2].chunks[1]["note_links"], [])

    def test_retroversion_uses_order_and_optional_hebrew_waw(self):
        verses = parse_lines([
            "Gen 1:8",
            "--+ =;W/YR) <1.10>\tEI)=DEN",
            "--+ =;)LHYM <1.10>\tO( QEO/S",
            "--+ =;KY <1.10>\tO(/TI",
            "Gen 1:9",
            "YQWW\tSUNAXQH/TW",
            "--+ =;W/YQWW\tKAI\ SUNH/XQH",
            "Gen 1:10",
            ")LHYM\tQEO/S",
            "W/YR)\tEI)=DEN",
            ")LHYM\tO( QEO/S",
            "KY\tO(/TI",
        ])
        resolve_note_links(verses)
        self.assertEqual(verses[0].chunks[1]["note_links"][0]["target"]["chunk"], 2)
        self.assertEqual(verses[1].chunks[1]["note_links"][0]["target"]["chunk"], 0)

    def test_transposition_pair_and_nearest_braced_target_are_linked(self):
        verses = parse_lines([
            "Gen 1:11",
            "^^^ L/MYN/W\t---",
            "^^^ ^ =L/MYN/W\tKATA\ GE/NOS",
            "Gen 1:16",
            ")T $NY\tTOU\S DU/O",
            "H/M)RT\t{...TOU\S} FWSTH=RAS",
            "H/GDLYM\tTOU\S MEGA/LOUS",
        ])
        resolve_note_links(verses)
        self.assertEqual(verses[0].chunks[0]["note_links"][0]["target"]["side"], "greek")
        self.assertEqual(verses[0].chunks[1]["note_links"][0]["target"]["side"], "hebrew")
        self.assertEqual(verses[1].chunks[1]["note_links"][0]["target"]["chunk"], 0)

    def test_chapter_and_verse_selection(self):
        lines = [
            "Gen 1:1",
            "B/R)$YT\tE)N A)RXH=|",
            "Gen 1:2",
            "W/H/)RC\tH( DE\\ GH=",
            "Gen 2:1",
            "W/YKLW\tKAI\\ SUNETELE/SQHSAN",
        ]
        chapter = parse_lines(lines, chapter=1)
        self.assertEqual([item.verse for item in chapter], [1, 2])
        verse = parse_lines(lines, chapter=1, verse=2)
        self.assertEqual(len(verse), 1)
        self.assertEqual(verse[0].chunks[0]["hebrew"], "והארץ")


if __name__ == "__main__":
    unittest.main()
