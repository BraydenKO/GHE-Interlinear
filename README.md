# GHE-Interlinear

[Browse the Greek–Hebrew interlinear from Genesis through Deuteronomy](https://braydenko.github.io/GHE-Interlinear/passages.html), or start with the [Genesis 1:1 reading guide](https://braydenko.github.io/GHE-Interlinear/genesis-1-1-guide.html).

## CATSS parser

`parser.py` converts CATSS Hebrew/Greek parallel (`.par`) files into JSON.
Every source row remains an alignment chunk; an unmatched side is represented
by `null`, and the original columns and CATSS annotations are retained.

Parse a chapter:

```console
python parser.py 01.Genesis.par --chapter 1 --output genesis-1.json
```

Parse one verse:

```console
python parser.py 01.Genesis.par --chapter 1 --verse 1
```

Add aligned Hebrew-English data from the Literal Text USFM3 source:

```console
python parser.py 01.Genesis.par --chapter 1 --ult 01-GEN.usfm --ult-version 89 --output genesis-1.json
```

Add occurrence-level Greek-English lexical glosses from an
`LXX-Rahlfs-1935` checkout (and combine them with Hebrew-English data):

```console
python parser.py 01.Genesis.par --chapter 1 --ult 01-GEN.usfm --ult-version 89 --lxx-gloss LXX-Rahlfs-1935 --output genesis-1.json
```

The Greek source supplies lexical quick-reference glosses (sometimes two
semicolon-separated senses), not a contextually inflected English translation.

Reviewed exceptions live in `manual_overrides.json`. The parser loads this file
automatically after normal source matching, so documented manual corrections
remain in place whenever a chapter is regenerated. Use `--overrides PATH` to
apply a different override file.

The parser writes human-review warnings to stderr for unresolved source units,
Greek occurrence mismatches, Hebrew source coverage differences, multi-chunk
English spans, and applied manual overrides. These warnings never contaminate
JSON written to stdout. Pass `--quiet-warnings` when intentionally suppressing
the diagnostic report.

The Unicode Hebrew is consonantal because the CATSS parallel source is
consonantal. CATSS morphological `/` separators are removed for display but
remain in `beta_code_hebrew` and `raw.hebrew`.

Add occurrence-addressable niqqud and cantillation from a downloaded UXLC book
XML file to generated chapter data:

```console
python pointed_hebrew.py Books/Genesis.xml data/genesis/*.json
```

Each verse receives `hebrew_pointed_words`, keyed by consonantal spelling and
occurrence number, while chunks receive indices into that list. This keeps
repeated words deterministic and lets the reader toggle the pointed text.

Source attribution and data-license details are recorded in
[`DATA_SOURCES.md`](DATA_SOURCES.md). The generated JSON that incorporates
Literal Text alignment data is subject to CC BY-SA 4.0, and embedded
LXX-Rahlfs-1935 gloss data is subject to CC BY-NC-SA 4.0. The repository's MIT
license applies to the parser and reader software, not third-party source data.

## Search-indexable pages

After regenerating passage JSON, rebuild the static chapter and verse pages:

```console
python build_pages.py
```

This creates permanent paths such as `/genesis/1/` and `/genesis/1/1/`, along
with `passages.html`, a single `sitemap.xml` listing every passage,
`robots.txt`, and `.nojekyll`. The generated HTML includes the passage text,
unique metadata, canonical links, structured breadcrumbs, and crawlable
neighboring-passage links. To publish under another domain, pass its absolute
base URL:

```console
python build_pages.py --site-url https://example.org/
```

For the GitHub Pages project URL-prefix property in Search Console, enter
`sitemap.xml` after the prefilled project URL.
