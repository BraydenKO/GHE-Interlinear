# Data sources and licenses

The MIT license in `LICENSE` covers the software written for this repository.
It does not replace the terms attached to source texts or derived datasets.

## CATSS Parallel Aligned Text

The Greek-Hebrew alignment is derived from the CATSS Parallel Aligned
Hebrew-Aramaic and Greek Texts, prepared by the CATSS project under the
direction of Emanuel Tov and Robert A. Kraft. The provisional files are based
on the Michigan-Claremont BHS consonantal text and the TLG LXX.

- Source archive: <https://ccat.sas.upenn.edu/gopher/text/religion/biblical/parallel/>
- Project information: <https://ccat.sas.upenn.edu/rak/catss.html>
- Format description: Emanuel Tov, *A Computerized Data Base for Septuagint
  Studies: The Parallel Aligned Text of the Greek and Hebrew Bible*, CATSS 2
  (1986).

CATSS and its underlying biblical texts are not relicensed under this
repository's MIT license. Users redistributing source-derived data should
review the CATSS archive's attribution, declaration, and secondary-distribution
requirements for their use.

## Literal Text Hebrew-English alignments

Hebrew-English alignment data is adapted from version 89 of the Literal Text by
unfoldingWord, distributed under the Creative Commons Attribution-ShareAlike
4.0 International license.

- Original work: <https://www.unfoldingword.org/ult>
- Source repository: <https://git.door43.org/unfoldingWord/en_ult>
- License: <https://creativecommons.org/licenses/by-sa/4.0/>

Required attribution: "The original work by unfoldingWord is available from
unfoldingword.org/ult."

Changes made here: Hebrew-English alignment groups are extracted from the ULT
USFM3 source, normalized for matching, associated with CATSS Hebrew chunks,
and serialized in a different JSON structure for this reader. The generated
English alignment data is therefore distributed under CC BY-SA 4.0. The
unfoldingWord name and logo are not used to brand the derived reader.

## LXX-Rahlfs-1935 Greek-English glosses

Greek-English lexical glosses are adapted from Eliran Wong's
LXX-Rahlfs-1935 dataset, which maps its English glossary to the word
occurrences of the Rahlfs 1935 Septuagint text.

- Dataset: <https://github.com/eliranwong/LXX-Rahlfs-1935>
- License: <https://creativecommons.org/licenses/by-nc-sa/4.0/>
- Attribution: LXX-Rahlfs-1935, Copyright 2017 Eliran Wong

The source describes these as short quick-reference glosses, with no more than
two selected meanings for a Greek lexeme; they are not a contextual English
translation. Changes made here: glossary HTML separators are converted to
plain text, occurrence records are matched to the corresponding CATSS Greek
words, and the result is serialized inside CATSS phrase chunks. The derived
gloss data is noncommercial and share-alike under CC BY-NC-SA 4.0.

The LXX-Rahlfs-1935 project is itself based on CATSS/CCAT materials and asks
users to review the CATSS user declaration described in its README before
downloading or redistributing the data.

## Unicode/XML Leningrad Codex pointed Hebrew

Hebrew vowel points and cantillation marks come from the word-segmented
Unicode/XML Leningrad Codex, UXLC 2.5 (build 27.6), published 1 April 2026 by
Tanach.us Inc.

- Dataset: <https://www.tanach.us/>
- XML archive: <https://www.tanach.us/Books/Tanach.xml.zip>
- License: <https://www.tanach.us/License.html>

The publisher permits the biblical Hebrew text to be viewed or copied without
restriction and appreciates citation of Tanach.us. Changes made here: XML word
records are normalized to consonants for matching, assigned occurrence numbers
within each verse, and associated with CATSS chunks while the original niqqud
and ta'amei ha-miqra are retained for display.
