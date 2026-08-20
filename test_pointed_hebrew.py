import tempfile
import unittest
from pathlib import Path

from pointed_hebrew import attach_pointing, consonants, read_book


class PointedHebrewTests(unittest.TestCase):
    def test_repeated_words_are_keyed_by_occurrence_and_attached_to_chunks(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <Tanach><text><c n="1"><v n="1">
          <w>בָּרָ֣א</w><w>אֱלֹהִ֑ים</w><w>בָּרָ֖א</w>
        </v></c></text></Tanach>"""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Genesis.xml"
            path.write_text(xml, encoding="utf-8")
            verses = read_book(path)

        document = {"sources": [], "verses": [{
            "book": "Gen", "chapter": 1, "verse": 1,
            "chunks": [{"hebrew": "ברא אלהים"}, {"hebrew": "ברא"}],
        }]}
        self.assertEqual(attach_pointing(document, verses), [])
        words = document["verses"][0]["hebrew_pointed_words"]
        self.assertEqual([(word["consonantal"], word["occurrence"]) for word in words], [
            ("ברא", 1), ("אלהים", 1), ("ברא", 2),
        ])
        self.assertEqual(document["verses"][0]["chunks"][0]["hebrew_pointed_word_indices"], [0, 1])
        self.assertEqual(document["verses"][0]["chunks"][1]["hebrew_pointed_word_indices"], [2])

    def test_normalization_discards_points_accents_and_punctuation(self):
        self.assertEqual(consonants("הָאָֽרֶץ׃"), "הארץ")


if __name__ == "__main__":
    unittest.main()
