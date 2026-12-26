const BOOKS = [
  ["genesis", "Genesis", 50], ["exodus", "Exodus", 40], ["leviticus", "Leviticus", 27],
  ["numbers", "Numbers", 36], ["deuteronomy", "Deuteronomy", 34], ["joshua", "Joshua", 24],
  ["judges", "Judges", 21], ["ruth", "Ruth", 4], ["1-samuel", "1 Samuel", 31],
  ["2-samuel", "2 Samuel", 24], ["1-kings", "1 Kings", 22], ["2-kings", "2 Kings", 25],
  ["1-chronicles", "1 Chronicles", 29], ["2-chronicles", "2 Chronicles", 36],
  ["ezra", "Ezra", 10], ["nehemiah", "Nehemiah", 13], ["esther", "Esther", 10],
  ["job", "Job", 42], ["psalms", "Psalms", 150], ["proverbs", "Proverbs", 31],
  ["ecclesiastes", "Ecclesiastes", 12], ["song-of-songs", "Song of Songs", 8],
  ["isaiah", "Isaiah", 66], ["jeremiah", "Jeremiah", 52], ["lamentations", "Lamentations", 5],
  ["ezekiel", "Ezekiel", 48], ["daniel", "Daniel", 12], ["hosea", "Hosea", 14],
  ["joel", "Joel", 3], ["amos", "Amos", 9], ["obadiah", "Obadiah", 1],
  ["jonah", "Jonah", 4], ["micah", "Micah", 7], ["nahum", "Nahum", 3],
  ["habakkuk", "Habakkuk", 3], ["zephaniah", "Zephaniah", 3], ["haggai", "Haggai", 2],
  ["zechariah", "Zechariah", 14], ["malachi", "Malachi", 4]
].map(([id, name, chapters]) => ({ id, name, chapters }));

const AVAILABLE = new Set([
  ...Array.from({ length: 50 }, (_, index) => `genesis/${index + 1}`),
  ...Array.from({ length: 40 }, (_, index) => `exodus/${index + 1}`),
  ...Array.from({ length: 27 }, (_, index) => `leviticus/${index + 1}`),
  ...Array.from({ length: 36 }, (_, index) => `numbers/${index + 1}`),
  ...Array.from({ length: 34 }, (_, index) => `deuteronomy/${index + 1}`)
]);
const APP_ROOT = new URL(document.querySelector('meta[name="app-root"]')?.content || "./", document.baseURI);
const STATIC_PASSAGE = Boolean(document.querySelector('meta[name="passage-book"]'));
document.querySelector(".brand")?.setAttribute("href", APP_ROOT.href);
document.querySelector('a[href="passages.html"]')?.setAttribute("href", new URL("passages.html", APP_ROOT).href);
document.querySelector('a[href="notes.html"]')?.setAttribute("href", new URL("notes.html", APP_ROOT).href);
const elements = {
  book: document.querySelector("#book-select"), chapter: document.querySelector("#chapter-select"),
  verse: document.querySelector("#verse-select"), display: document.querySelector("#display-select"),
  title: document.querySelector("#passage-title"), kicker: document.querySelector("#passage-kicker"),
  status: document.querySelector("#status"), verses: document.querySelector("#verses"),
  previous: document.querySelector("#previous-chapter"), next: document.querySelector("#next-chapter"),
  alignedToggle: document.querySelector("#aligned-toggle"), unmatchedToggle: document.querySelector("#unmatched-toggle"),
  pageNotesToggle: document.querySelector("#page-notes-toggle"),
  pageGreekEnglishToggle: document.querySelector("#page-greek-english-toggle"),
  pageHebrewEnglishToggle: document.querySelector("#page-hebrew-english-toggle"),
  pagePointedHebrewToggle: document.querySelector("#page-pointed-hebrew-toggle")
};

let chapterData = null;
let passageRequest = 0;
const noteVerses = new Set();
const greekEnglishVerses = new Set();
const hebrewEnglishVerses = new Set();
const pointedHebrewVerses = new Set();

function bookById(id) { return BOOKS.find((book) => book.id === id); }
function option(value, label) { return new Option(label, value); }
function passageUrl(book, chapter, verse = null) {
  const suffix = verse && verse !== "all" ? `${book}/${chapter}/${verse}/` : `${book}/${chapter}/`;
  return new URL(suffix, APP_ROOT).href;
}
function escapeHtml(value) {
  return String(value).replace(/[&<>\"]/g, (character) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[character]);
}

function consonantalHebrew(sources) {
  return sources.map((source) => source.normalize("NFD").replace(/[^\u05d0-\u05ea]/g, "")).filter(Boolean).join(" ");
}

function qumranNoteMeaning(note) {
  const code = note.slice(2, -1);
  const match = code.match(/^(\d+)(.*)$/);
  if (!match) {
    return "Qumran/Judean Desert biblical-manuscript witness supporting this reading; the remaining characters are its scholarly manuscript siglum";
  }

  const [, cave, rawSiglum] = match;
  const uncertain = rawSiglum.includes("?");
  const transposed = rawSiglum.includes("^");
  let siglum = rawSiglum.replace(/[?^]/g, "");
  const paleoHebrew = siglum.startsWith("p-");
  if (paleoHebrew) siglum = siglum.slice(2);

  const details = [`Qumran/Judean Desert witness from Cave ${cave}`];
  if (paleoHebrew) details.push("written in paleo-Hebrew script");
  if (siglum) details.push(`manuscript siglum “${siglum}” (the siglum identifies the copy, not a grammatical feature)`);
  else details.push("the particular manuscript copy is not specified here");
  if (uncertain) details.push("? marks the manuscript identification, reading, or its support here as uncertain");
  if (transposed) details.push("^ associates this witness with a transposition or different word order");
  details.push("the witness supports the reading attached to this note");
  return details.join("; ");
}

function noteMeaning(note) {
  const meanings = {
    "^": "CATSS placement marker: the aligned elements differ in sequence",
    "^^^": "CATSS transposition boundary",
    "~": "Difference in sequence between the Hebrew and Greek",
    "~~~": "Equivalent occurs elsewhere in the verse or context (transposition)",
    "{..~}": "Stylistic or grammatical transposition",
    "''": "Long plus or minus extending across at least four alignment rows",
    "=;": "Retroversion based on an equivalent elsewhere in the context",
    "?": "Questionable alignment or notation",
    "{d}": "Doublet",
    "{d?}": "Questionable doublet",
    "{..d}": "One translated element is distributed across multiple Hebrew words",
    "{..r}": "Hebrew element repeated in the Greek translation",
    "{p}": "Greek preverb represents a Hebrew preposition",
    "{..p}": "Preposition added according to Greek grammar or translation habits",
    "{s}": "Hebrew comparative or superlative represented by a Greek comparative or superlative",
    "{t}": "Transliterated Hebrew word",
    "{!}": "Hebrew infinitive absolute",
    "{#}": "Asterisked passage in the CATSS source (used primarily in Job)",
    "{g}": "Difference between the Rahlfs text and the relevant Göttingen edition",
    "{v}": "The main Greek reading appears secondary; a variant may preserve the original",
    "{*}": "Greek agrees with the Hebrew ketiv",
    "{**}": "Greek agrees with the Hebrew qere",
    "{x}": "Apparent plus or minus caused by a lack of equivalence across a longer stretch",
    "{...}": "Equivalent represented elsewhere",
    "=%vap": "Greek changes an active Hebrew form to passive",
    "=%vpa": "Greek changes a passive Hebrew form to active",
    "=%p": "Difference in preposition or particle",
    "=%p+": "Preposition or particle added in Greek",
    "=p%-": "Preposition or particle omitted in Greek",
    "=%": "Translation-technique annotation",
    "=+": "Difference in grammatical number",
    "=@": "Etymological interpretation",
    "=:": "Reconstructed proper noun",
    "=v": "Difference in vocalization",
    "=r": "Incomplete retroversion",
    "<sp>": "Samaritan Pentateuch support: the Greek reading agrees with the Samaritan Pentateuch against the Masoretic Text"
  };
  if (note.startsWith("Reviewed alignment:")) return "Reviewed manual Hebrew-English alignment";
  if (note.startsWith("Retroversion:")) return "CATSS direct retroversion of the presumed Hebrew parent text behind the Greek";
  if (meanings[note]) return meanings[note];
  if (/^<q[^>]*>$/i.test(note)) return qumranNoteMeaning(note);
  if (/^<.+>$/.test(note)) return "Related verse reference";
  if (/^\[\[?.+\]\]?$/.test(note)) return "CATSS placement reference for text displayed in another verse or verse part";
  if (note.startsWith("=;")) return meanings["=;"];
  if (/^\{\.\.\^/.test(note)) return "Equivalent displaced to another position in the Greek text";
  if (/^\{\.\.\.\?/.test(note)) return "Questionable equivalent represented elsewhere";
  if (/^\{\.\.\./.test(note)) return "Equivalent represented elsewhere and ignored here for indexing";
  if (/^\{d\?\}/.test(note)) return meanings["{d?}"];
  return "CATSS alignment annotation";
}

function populateBooks() {
  BOOKS.forEach((book) => elements.book.add(option(book.id, book.name)));
}

function populateChapters(selected = 1) {
  const book = bookById(elements.book.value);
  elements.chapter.replaceChildren();
  for (let chapter = 1; chapter <= book.chapters; chapter += 1) {
    elements.chapter.add(option(String(chapter), `Chapter ${chapter}`));
  }
  elements.chapter.value = String(Number.isInteger(selected) ? Math.max(1, Math.min(selected, book.chapters)) : 1);
}

function populateVerses(verses = []) {
  elements.verse.replaceChildren(option("all", "Whole chapter"));
  verses.forEach(({ verse }) => elements.verse.add(option(String(verse), `Verse ${verse}`)));
}

function notesMarkup(chunk) {
  const annotationParts = (chunk.annotations || []).map((annotation) => `{${annotation}}`);
  const noteParts = new Set(annotationParts);
  (chunk.markers || []).forEach((marker) => {
    if (!annotationParts.some((annotation) => annotation.includes(marker))) {
      noteParts.add(marker === "=;" && chunk.retroversion_hebrew ? `=; ${chunk.retroversion_hebrew}` : marker);
    }
  });
  if (chunk.retroversion_type === "direct" && chunk.retroversion_hebrew) {
    noteParts.add(`Retroversion: ${chunk.retroversion_hebrew}`);
  }
  (chunk.references || []).forEach((reference) => noteParts.add(`<${reference}>`));
  (chunk.placement_references || []).forEach((reference) => noteParts.add(reference));
  (chunk.manual_notes || []).forEach((note) => noteParts.add(note));
  const noteLinks = new Map((chunk.note_links || []).map((link) => [link.label, link.target]));
  return [...noteParts].map((note) => {
    const target = noteLinks.get(note);
    const content = escapeHtml(note);
    const title = escapeHtml(noteMeaning(note));
    if (!target) return `<span class="note-token" title="${title}">${content}</span>`;
    return `<button class="note-token note-link" type="button" title="${title}. Click to show the referenced text" data-target-chapter="${target.chapter}" data-target-verse="${target.verse}" data-target-chunk="${target.chunk}" data-target-side="${target.side}">${content}</button>`;
  }).join('<span class="note-separator">·</span>');
}

function chunkMarkup(chunk, verse, chunkIndex, relocatedNoteChunks = []) {
  const greek = chunk.greek || "—";
  const hebrew = chunk.hebrew || "—";
  const pointedHebrew = (chunk.hebrew_pointed_word_indices || [])
    .map((index) => verse.hebrew_pointed_words?.[index]?.pointed)
    .filter(Boolean)
    .join(" ") || hebrew;
  const greekMissing = chunk.greek ? "" : ' data-missing="true" aria-label="No Greek counterpart"';
  const hebrewMissing = chunk.hebrew ? "" : ' data-missing="true" aria-label="No Hebrew counterpart"';
  let greekEnglish = (chunk.greek_english || []).map((unit) => `<div class="greek-english-pair">
      <span class="greek-aligned-source" lang="grc" data-display-text="${escapeHtml(unit.greek)}">${escapeHtml(unit.greek)}</span>
      <span class="greek-english-unit" lang="en" data-display-text="${escapeHtml(unit.english)}" title="Lexical gloss from ${escapeHtml(unit.source)}">${escapeHtml(unit.english)}</span>
    </div>`).join("");
  if (!greekEnglish && !chunk.greek) {
    greekEnglish = `<div class="greek-english-pair translation-placeholder" aria-hidden="true">
      <span class="greek-aligned-source" data-missing="true">—</span>
      <span class="greek-english-unit" data-placeholder="true">&nbsp;</span>
    </div>`;
  }
  const hasSpanningHebrewEnglish = (chunk.hebrew_english || []).some((unit) => (unit.target_chunks || []).length > 1);
  const hebrewSpanEnd = Math.max(chunkIndex, ...(chunk.hebrew_english || []).flatMap((unit) => unit.target_chunks || []));
  let hebrewEnglish = (chunk.hebrew_english || []).map((unit) => {
    const alignedHebrew = consonantalHebrew(unit.hebrew_sources || []);
    const spanning = (unit.target_chunks || []).length > 1;
    return `<div class="hebrew-english-pair ${spanning ? "spanning-unit" : ""}">
      <span class="hebrew-aligned-source" lang="he" dir="rtl" data-display-text="${escapeHtml(alignedHebrew)}">${escapeHtml(alignedHebrew)}</span>
      <span class="hebrew-english-unit" lang="en" data-display-text="${escapeHtml(unit.english)}" title="Aligned from ${escapeHtml(unit.source)}${spanning ? ` across ${unit.target_chunks.length} CATSS cells` : ""}">${escapeHtml(unit.english)}</span>
    </div>`;
  }).join("");
  if (!hebrewEnglish && !chunk.hebrew) {
    hebrewEnglish = `<div class="hebrew-english-pair translation-placeholder" aria-hidden="true">
      <span class="hebrew-aligned-source" data-missing="true">—</span>
      <span class="hebrew-english-unit" data-placeholder="true">&nbsp;</span>
    </div>`;
  }
  const notes = notesMarkup(chunk);
  const relocatedNotes = relocatedNoteChunks.map(notesMarkup).filter(Boolean).join('<span class="note-separator">·</span>');
  return `<div class="chunk ${chunk.alignment === "both" ? "" : "unmatched"} ${greekEnglish ? "has-greek-english" : ""} ${hebrewEnglish ? "has-hebrew-english" : ""} ${hasSpanningHebrewEnglish ? "hebrew-english-spanning" : ""} ${chunk.hebrew_english_covered_by !== undefined ? "hebrew-english-covered" : ""}" data-chunk-index="${chunkIndex}"${hasSpanningHebrewEnglish ? ` data-hebrew-span-end="${hebrewSpanEnd}"` : ""}>
    <div class="greek" id="v-${verse.verse}-c-${chunkIndex}-greek" lang="grc" data-display-text="${escapeHtml(greek)}"${greekMissing}><span class="language-text">${escapeHtml(greek)}</span></div>
    ${greekEnglish ? `<div class="greek-english-alignment">${greekEnglish}</div>` : ""}
    <div class="hebrew" id="v-${verse.verse}-c-${chunkIndex}-hebrew" lang="he" dir="rtl" data-display-text="${escapeHtml(hebrew)}" data-consonantal-text="${escapeHtml(hebrew)}" data-pointed-text="${escapeHtml(pointedHebrew)}"${hebrewMissing}><span class="language-text">${escapeHtml(hebrew)}</span></div>
    ${hebrewEnglish ? `<div class="hebrew-english-alignment">${hebrewEnglish}</div>` : ""}
    ${notes ? `<div class="catss-note catss-note-original">${notes}</div>` : ""}
    ${relocatedNotes ? `<div class="catss-note catss-note-relocated">${relocatedNotes}</div>` : ""}
  </div>`;
}

function isRenderableChunk(chunk) {
  return Boolean(chunk.greek || chunk.hebrew);
}

function chunksMarkup(verse, relocatedNotes) {
  const ranges = [];
  verse.chunks.forEach((chunk, chunkIndex) => {
    (chunk.hebrew_english || []).forEach((unit) => {
      const targets = unit.target_chunks || [];
      if (targets.length > 1) ranges.push({ start: Math.min(chunkIndex, ...targets), end: Math.max(chunkIndex, ...targets) });
    });
  });
  ranges.sort((a, b) => a.start - b.start || a.end - b.end);
  const merged = [];
  ranges.forEach((range) => {
    const previous = merged.at(-1);
    if (previous && range.start <= previous.end) previous.end = Math.max(previous.end, range.end);
    else merged.push({ ...range });
  });

  let rangeIndex = 0;
  let html = "";
  for (let index = 0; index < verse.chunks.length;) {
    const range = merged[rangeIndex];
    if (range && index === range.start) {
      const members = [];
      for (let member = range.start; member <= range.end; member += 1) {
        if (isRenderableChunk(verse.chunks[member])) {
          members.push(chunkMarkup(verse.chunks[member], verse, member, relocatedNotes.get(member) || []));
        }
      }
      if (members.length) html += `<div class="hebrew-span-cluster">${members.join("")}</div>`;
      index = range.end + 1;
      rangeIndex += 1;
    } else {
      if (isRenderableChunk(verse.chunks[index])) {
        html += chunkMarkup(verse.chunks[index], verse, index, relocatedNotes.get(index) || []);
      }
      index += 1;
    }
  }
  return html;
}

function verseMarkup(verse) {
  const notesOn = noteVerses.has(verse.verse);
  const greekEnglishOn = greekEnglishVerses.has(verse.verse);
  const hebrewEnglishOn = hebrewEnglishVerses.has(verse.verse);
  const pointedHebrewOn = pointedHebrewVerses.has(verse.verse);
  const relocatedNotes = new Map();
  verse.chunks.forEach((chunk) => {
    if (chunk.hebrew_english_covered_by === undefined) return;
    const owner = chunk.hebrew_english_covered_by;
    if (!relocatedNotes.has(owner)) relocatedNotes.set(owner, []);
    relocatedNotes.get(owner).push(chunk);
  });
  // CATSS occasionally places controls or notes on a row with neither running
  // Hebrew nor Greek. Preserve that metadata, but attach it to the closest
  // visible cell instead of rendering a misleading “— / —” alignment cell.
  verse.chunks.forEach((chunk, index) => {
    if (isRenderableChunk(chunk)) return;
    const previous = verse.chunks.findLastIndex((candidate, candidateIndex) => candidateIndex < index && isRenderableChunk(candidate));
    const followingOffset = verse.chunks.slice(index + 1).findIndex(isRenderableChunk);
    const following = followingOffset < 0 ? -1 : index + 1 + followingOffset;
    const owner = previous >= 0 ? previous : following;
    if (owner < 0) return;
    if (!relocatedNotes.has(owner)) relocatedNotes.set(owner, []);
    relocatedNotes.get(owner).push(chunk);
  });
  return `<article class="verse" id="verse-${verse.verse}">
    <div class="verse-rail">
      <a class="verse-number" href="${passageUrl(elements.book.value, verse.chapter, verse.verse)}" aria-label="${escapeHtml(bookById(elements.book.value)?.name || verse.book)} chapter ${verse.chapter}, verse ${verse.verse}">${verse.verse}</a>
      <div class="verse-action-row">
        <button class="verse-notes-toggle" type="button" data-verse="${verse.verse}" aria-pressed="${notesOn}" aria-label="Show CATSS notes for verse ${verse.verse}">Show notes</button>
        <button class="verse-greek-english-toggle" type="button" data-verse="${verse.verse}" aria-pressed="${greekEnglishOn}" aria-label="Show Greek to English glosses for verse ${verse.verse}">Show Greek to English</button>
        <button class="verse-hebrew-english-toggle" type="button" data-verse="${verse.verse}" aria-pressed="${hebrewEnglishOn}" aria-label="Show Hebrew to English alignment for verse ${verse.verse}">Show Hebrew to English</button>
        <button class="verse-pointed-hebrew-toggle" type="button" data-verse="${verse.verse}" aria-pressed="${pointedHebrewOn}" aria-label="Show niqqudot and ta'amei ha-miqra for verse ${verse.verse}">Show niqqudot and ta'amei ha-miqra</button>
      </div>
    </div>
    <div class="chunks">${chunksMarkup(verse, relocatedNotes)}</div>
  </article>`;
}

function layoutHebrewEnglishSpans() {
  document.querySelectorAll(".hebrew-english-spanning").forEach((owner) => {
    const verse = owner.closest(".verse");
    const end = verse?.querySelector(`.chunk[data-chunk-index="${owner.dataset.hebrewSpanEnd}"]`);
    const startIndex = Number(owner.dataset.chunkIndex);
    const endIndex = Number(owner.dataset.hebrewSpanEnd);
    const coveredHebrew = [...verse.querySelectorAll(".chunk")]
      .filter((chunk) => Number(chunk.dataset.chunkIndex) >= startIndex && Number(chunk.dataset.chunkIndex) <= endIndex)
      .map((chunk) => chunk.querySelector(":scope > .hebrew"))
      .filter(Boolean);
    if (!end || !coveredHebrew.length) return;
    const ownerRect = owner.getBoundingClientRect();
    const endRect = end.getBoundingClientRect();
    const left = Math.min(ownerRect.left, endRect.left);
    const right = Math.max(ownerRect.right, endRect.right);
    owner.style.setProperty("--hebrew-span-left", `${left - ownerRect.left}px`);
    owner.style.setProperty("--hebrew-span-width", `${right - left}px`);
    const lowestHebrewEdge = Math.max(...coveredHebrew.map((hebrew) => hebrew.getBoundingClientRect().bottom));
    owner.style.setProperty("--hebrew-span-top", `${lowestHebrewEdge - ownerRect.top + 5}px`);
  });
}

function renderVerses() {
  if (!chapterData) return;
  clearLanguageSelection();
  const selected = elements.verse.value;
  const verses = selected === "all" ? chapterData.verses : chapterData.verses.filter(({ verse }) => String(verse) === selected);
  elements.verses.innerHTML = verses.map(verseMarkup).join("");
  elements.verses.className = `verses display-${elements.display.value}`;
  updateNoteControls();
  updateGreekEnglishControls();
  updateHebrewEnglishControls();
  updatePointedHebrewControls();
  updateNavigationControls();
  requestAnimationFrame(layoutHebrewEnglishSpans);
}

function renderWip(book, chapter) {
  elements.status.textContent = "";
  elements.verses.className = "wip";
  elements.verses.innerHTML = `<div class="wip-mark">α</div><h3>This page is a WIP</h3><p>${book.name} ${chapter} has not been generated yet.</p>`;
}

async function loadPassage(requestedVerse = null, keepHomeUrl = false) {
  const request = ++passageRequest;
  const book = bookById(elements.book.value);
  const chapter = Number(elements.chapter.value);
  elements.title.textContent = `${book.name} ${chapter}`;
  elements.kicker.textContent = "THE BOOK OF";
  elements.verses.innerHTML = "";
  chapterData = null;
  clearLanguageSelection();
  populateVerses();
  noteVerses.clear();
  greekEnglishVerses.clear();
  hebrewEnglishVerses.clear();
  pointedHebrewVerses.clear();
  updateNoteControls();
  updateGreekEnglishControls();
  updateHebrewEnglishControls();
  updatePointedHebrewControls();
  updateNavigationControls();

  if (!AVAILABLE.has(`${book.id}/${chapter}`)) {
    renderWip(book, chapter);
    updateUrl();
    return;
  }

  elements.status.textContent = `Loading ${book.name} ${chapter}…`;
  try {
    const response = await fetch(new URL(`data/${book.id}/${chapter}.json`, APP_ROOT));
    if (!response.ok) throw new Error("Chapter data unavailable");
    const data = await response.json();
    if (request !== passageRequest) return;
    chapterData = data;
    elements.status.textContent = "";
    populateVerses(chapterData.verses);
    if (chapterData.verses.some(({ verse }) => String(verse) === requestedVerse)) {
      elements.verse.value = requestedVerse;
    }
    renderVerses();
  } catch (error) {
    if (request !== passageRequest) return;
    elements.status.textContent = "The chapter could not be loaded. Serve this folder through a local web server or GitHub Pages.";
  }
  if (!keepHomeUrl) updateUrl();
}

function updateUrl() {
  const params = new URLSearchParams({ book: elements.book.value, chapter: elements.chapter.value });
  if (elements.verse.value !== "all") params.set("verse", elements.verse.value);
  if (location.protocol === "file:" || !AVAILABLE.has(`${elements.book.value}/${elements.chapter.value}`)) {
    if (location.protocol === "file:" && STATIC_PASSAGE) return;
    const url = location.protocol === "file:" ? new URL(location.href) : new URL("./", APP_ROOT);
    url.search = params;
    history.replaceState(null, "", url);
    return;
  }
  history.replaceState(null, "", passageUrl(elements.book.value, elements.chapter.value, elements.verse.value));
}

function chapterTarget(direction) {
  const bookIndex = BOOKS.findIndex(({ id }) => id === elements.book.value);
  let chapter = Number(elements.chapter.value) + direction;
  let targetBook = BOOKS[bookIndex];
  if (chapter < 1) {
    if (bookIndex === 0) return null;
    targetBook = BOOKS[bookIndex - 1];
    chapter = targetBook.chapters;
  } else if (chapter > targetBook.chapters) {
    if (bookIndex === BOOKS.length - 1) return null;
    targetBook = BOOKS[bookIndex + 1];
    chapter = 1;
  }
  return AVAILABLE.has(`${targetBook.id}/${chapter}`) ? { book: targetBook, chapter } : null;
}

function verseTarget(direction) {
  const options = [...elements.verse.options].filter((item) => item.value !== "all");
  const index = options.findIndex((item) => item.value === elements.verse.value);
  return options[index + direction]?.value || null;
}

function updateNavigationControls() {
  const byVerse = elements.verse.value !== "all";
  const previousTarget = byVerse ? verseTarget(-1) : chapterTarget(-1);
  const nextTarget = byVerse ? verseTarget(1) : chapterTarget(1);
  elements.previous.disabled = !previousTarget;
  elements.next.disabled = !nextTarget;
  elements.previous.classList.toggle("unavailable", !previousTarget);
  elements.next.classList.toggle("unavailable", !nextTarget);
  elements.previous.setAttribute("aria-label", byVerse ? "Previous verse" : "Previous available chapter");
  elements.next.setAttribute("aria-label", byVerse ? "Next verse" : "Next available chapter");
}

function navigate(direction) {
  if (elements.verse.value !== "all") {
    const target = verseTarget(direction);
    if (!target) return;
    elements.verse.value = target;
    renderVerses();
    updateUrl();
    return;
  }
  const target = chapterTarget(direction);
  if (!target) return;
  elements.book.value = target.book.id;
  populateChapters(target.chapter);
  loadPassage();
}

elements.book.addEventListener("change", () => { populateChapters(); loadPassage(); });
elements.chapter.addEventListener("change", () => loadPassage());
elements.verse.addEventListener("change", () => { renderVerses(); updateUrl(); });
elements.display.addEventListener("change", renderVerses);
elements.previous.addEventListener("click", () => navigate(-1));
elements.next.addEventListener("click", () => navigate(1));
function bindHighlightToggle(button, className) {
  button.addEventListener("click", () => {
    const active = document.body.classList.toggle(className);
    button.setAttribute("aria-pressed", String(active));
  });
}

bindHighlightToggle(elements.alignedToggle, "highlight-aligned");
bindHighlightToggle(elements.unmatchedToggle, "highlight-unmatched");

function renderedVerseNumbers(selector = ".verse-notes-toggle") {
  return [...elements.verses.querySelectorAll(selector)].map((button) => Number(button.dataset.verse));
}

function updateNoteControls() {
  const numbers = renderedVerseNumbers();
  elements.verses.querySelectorAll(".verse").forEach((verse) => {
    const number = Number(verse.id.replace("verse-", ""));
    const enabled = noteVerses.has(number);
    verse.classList.toggle("notes-visible", enabled);
    const button = verse.querySelector(".verse-notes-toggle");
    button?.setAttribute("aria-pressed", String(enabled));
  });
  const enabledCount = numbers.filter((number) => noteVerses.has(number)).length;
  const allEnabled = numbers.length > 0 && enabledCount === numbers.length;
  elements.pageNotesToggle.setAttribute("aria-pressed", String(allEnabled));
  elements.pageNotesToggle.classList.toggle("mixed", enabledCount > 0 && !allEnabled);
}

elements.pageNotesToggle.addEventListener("click", () => {
  const numbers = renderedVerseNumbers();
  const allEnabled = numbers.length > 0 && numbers.every((number) => noteVerses.has(number));
  numbers.forEach((number) => allEnabled ? noteVerses.delete(number) : noteVerses.add(number));
  updateNoteControls();
});

function updateGreekEnglishControls() {
  const numbers = renderedVerseNumbers(".verse-greek-english-toggle");
  elements.verses.querySelectorAll(".verse").forEach((verse) => {
    const number = Number(verse.id.replace("verse-", ""));
    const enabled = greekEnglishVerses.has(number);
    verse.classList.toggle("greek-english-visible", enabled);
    verse.querySelector(".verse-greek-english-toggle")?.setAttribute("aria-pressed", String(enabled));
  });
  const enabledCount = numbers.filter((number) => greekEnglishVerses.has(number)).length;
  const allEnabled = numbers.length > 0 && enabledCount === numbers.length;
  elements.pageGreekEnglishToggle.setAttribute("aria-pressed", String(allEnabled));
  elements.pageGreekEnglishToggle.classList.toggle("mixed", enabledCount > 0 && !allEnabled);
  // Greek glosses can change the vertical position and width of every cell.
  // Re-measure any Hebrew-English span after the new layer is painted.
  requestAnimationFrame(layoutHebrewEnglishSpans);
}

elements.pageGreekEnglishToggle.addEventListener("click", () => {
  const numbers = renderedVerseNumbers(".verse-greek-english-toggle");
  const allEnabled = numbers.length > 0 && numbers.every((number) => greekEnglishVerses.has(number));
  numbers.forEach((number) => allEnabled ? greekEnglishVerses.delete(number) : greekEnglishVerses.add(number));
  updateGreekEnglishControls();
});

function updateHebrewEnglishControls() {
  const numbers = renderedVerseNumbers(".verse-hebrew-english-toggle");
  elements.verses.querySelectorAll(".verse").forEach((verse) => {
    const number = Number(verse.id.replace("verse-", ""));
    const enabled = hebrewEnglishVerses.has(number);
    verse.classList.toggle("hebrew-english-visible", enabled);
    verse.querySelector(".verse-hebrew-english-toggle")?.setAttribute("aria-pressed", String(enabled));
  });
  const enabledCount = numbers.filter((number) => hebrewEnglishVerses.has(number)).length;
  const allEnabled = numbers.length > 0 && enabledCount === numbers.length;
  elements.pageHebrewEnglishToggle.setAttribute("aria-pressed", String(allEnabled));
  elements.pageHebrewEnglishToggle.classList.toggle("mixed", enabledCount > 0 && !allEnabled);
  // Spanning Hebrew translations are positioned from the rendered Hebrew
  // baseline, which is only measurable after this visibility class changes.
  requestAnimationFrame(layoutHebrewEnglishSpans);
}

elements.pageHebrewEnglishToggle.addEventListener("click", () => {
  const numbers = renderedVerseNumbers(".verse-hebrew-english-toggle");
  const allEnabled = numbers.length > 0 && numbers.every((number) => hebrewEnglishVerses.has(number));
  numbers.forEach((number) => allEnabled ? hebrewEnglishVerses.delete(number) : hebrewEnglishVerses.add(number));
  updateHebrewEnglishControls();
});

function updatePointedHebrewControls() {
  const numbers = renderedVerseNumbers(".verse-pointed-hebrew-toggle");
  elements.verses.querySelectorAll(".verse").forEach((verse) => {
    const number = Number(verse.id.replace("verse-", ""));
    const enabled = pointedHebrewVerses.has(number);
    verse.classList.toggle("pointed-hebrew-visible", enabled);
    verse.querySelector(".verse-pointed-hebrew-toggle")?.setAttribute("aria-pressed", String(enabled));
    verse.querySelectorAll(".hebrew").forEach((cell) => {
      const text = enabled ? cell.dataset.pointedText : cell.dataset.consonantalText;
      cell.querySelector(".language-text").textContent = text;
      cell.dataset.displayText = text;
    });
  });
  const enabledCount = numbers.filter((number) => pointedHebrewVerses.has(number)).length;
  const allEnabled = numbers.length > 0 && enabledCount === numbers.length;
  elements.pagePointedHebrewToggle.setAttribute("aria-pressed", String(allEnabled));
  elements.pagePointedHebrewToggle.classList.toggle("mixed", enabledCount > 0 && !allEnabled);
  requestAnimationFrame(layoutHebrewEnglishSpans);
}

elements.pagePointedHebrewToggle.addEventListener("click", () => {
  const numbers = renderedVerseNumbers(".verse-pointed-hebrew-toggle");
  const allEnabled = numbers.length > 0 && numbers.every((number) => pointedHebrewVerses.has(number));
  numbers.forEach((number) => allEnabled ? pointedHebrewVerses.delete(number) : pointedHebrewVerses.add(number));
  updatePointedHebrewControls();
});

elements.verses.addEventListener("click", (event) => {
  const noteLink = event.target.closest(".note-link");
  if (noteLink) {
    const targetVerse = noteLink.dataset.targetVerse;
    const revealTarget = () => {
      const target = document.querySelector(`#v-${targetVerse}-c-${noteLink.dataset.targetChunk}-${noteLink.dataset.targetSide}`);
      const wasHighlighted = target?.classList.contains("note-target-highlight");
      document.querySelectorAll(".note-target-highlight").forEach((item) => item.classList.remove("note-target-highlight"));
      if (!target || wasHighlighted) return;
      target.classList.add("note-target-highlight");
      target.scrollIntoView({ behavior: "smooth", block: "center", inline: "center" });
    };
    if (elements.verse.value !== "all" && elements.verse.value !== targetVerse) {
      if (![...elements.verse.options].some((option) => option.value === targetVerse)) return;
      elements.verse.value = targetVerse;
      renderVerses();
      updateUrl();
      requestAnimationFrame(revealTarget);
    } else {
      revealTarget();
    }
    return;
  }
  const notesButton = event.target.closest(".verse-notes-toggle");
  if (notesButton) {
    const number = Number(notesButton.dataset.verse);
    noteVerses.has(number) ? noteVerses.delete(number) : noteVerses.add(number);
    updateNoteControls();
    return;
  }
  const englishButton = event.target.closest(".verse-hebrew-english-toggle");
  if (englishButton) {
    const number = Number(englishButton.dataset.verse);
    hebrewEnglishVerses.has(number) ? hebrewEnglishVerses.delete(number) : hebrewEnglishVerses.add(number);
    updateHebrewEnglishControls();
    return;
  }
  const greekEnglishButton = event.target.closest(".verse-greek-english-toggle");
  if (greekEnglishButton) {
    const number = Number(greekEnglishButton.dataset.verse);
    greekEnglishVerses.has(number) ? greekEnglishVerses.delete(number) : greekEnglishVerses.add(number);
    updateGreekEnglishControls();
    return;
  }
  const pointedHebrewButton = event.target.closest(".verse-pointed-hebrew-toggle");
  if (pointedHebrewButton) {
    const number = Number(pointedHebrewButton.dataset.verse);
    pointedHebrewVerses.has(number) ? pointedHebrewVerses.delete(number) : pointedHebrewVerses.add(number);
    updatePointedHebrewControls();
  }
});

document.addEventListener("click", (event) => {
  if (event.target.closest(".note-link")) return;
  document.querySelectorAll(".note-target-highlight").forEach((item) => item.classList.remove("note-target-highlight"));
});

// Native browser ranges follow the interleaved Greek/Hebrew DOM order. Use a
// phrase-cell selection for mouse drags so either language can be selected and
// copied independently, regardless of which language is displayed first.
let languageSelection = null;

function clearLanguageSelection() {
  document.querySelectorAll(".language-selected").forEach((cell) => cell.classList.remove("language-selected"));
  languageSelection = null;
}

function paintLanguageSelection(endIndex) {
  if (!languageSelection) return;
  languageSelection.end = endIndex;
  const lower = Math.min(languageSelection.start, endIndex);
  const upper = Math.max(languageSelection.start, endIndex);
  languageSelection.cells.forEach((cell, index) => cell.classList.toggle("language-selected", index >= lower && index <= upper));
}

document.addEventListener("pointerdown", (event) => {
  if (event.pointerType !== "mouse" || event.button !== 0) return;
  const cell = event.target.closest(".greek, .hebrew, .greek-aligned-source, .greek-english-unit, .hebrew-aligned-source, .hebrew-english-unit");
  if (!cell || !elements.verses.contains(cell)) {
    clearLanguageSelection();
    return;
  }
  event.preventDefault();
  clearLanguageSelection();
  const language = cell.matches(".greek, .greek-aligned-source") ? "greek"
    : cell.classList.contains("greek-english-unit") ? "greek-english"
      : cell.classList.contains("hebrew-english-unit") ? "hebrew-english" : "hebrew";
  const selector = language === "greek"
    ? ".greek:not([data-missing]), .greek-aligned-source:not([data-missing])"
    : language === "greek-english"
      ? ".greek-english-unit:not([data-placeholder])"
      : language === "hebrew-english"
        ? ".hebrew-english-unit:not([data-placeholder])"
        : ".hebrew:not([data-missing]), .hebrew-aligned-source:not([data-missing])";
  const cells = [...elements.verses.querySelectorAll(selector)].filter((item) => item.getClientRects().length > 0);
  const start = cells.indexOf(cell);
  languageSelection = { language, selector, cells, start, end: start, dragging: true };
  paintLanguageSelection(start);
});

document.addEventListener("pointermove", (event) => {
  if (!languageSelection?.dragging) return;
  const target = document.elementFromPoint(event.clientX, event.clientY)?.closest(languageSelection.selector);
  const index = languageSelection.cells.indexOf(target);
  if (index >= 0) paintLanguageSelection(index);
});

document.addEventListener("pointerup", () => {
  if (languageSelection) languageSelection.dragging = false;
});

document.addEventListener("copy", (event) => {
  if (!languageSelection) return;
  const lower = Math.min(languageSelection.start, languageSelection.end);
  const upper = Math.max(languageSelection.start, languageSelection.end);
  const selected = languageSelection.cells.slice(lower, upper + 1);
  let previousVerse = null;
  let text = "";
  selected.forEach((cell) => {
    const verse = cell.closest(".verse")?.id;
    const separator = !text ? "" : verse === previousVerse ? " " : "\n";
    text += separator + cell.dataset.displayText;
    previousVerse = verse;
  });
  event.clipboardData.setData("text/plain", text);
  event.preventDefault();
});

window.addEventListener("resize", () => requestAnimationFrame(layoutHebrewEnglishSpans));
if (document.fonts?.ready) document.fonts.ready.then(layoutHebrewEnglishSpans);

populateBooks();
const params = new URLSearchParams(location.search);
const pageBook = document.querySelector('meta[name="passage-book"]')?.content;
const pageChapter = document.querySelector('meta[name="passage-chapter"]')?.content;
const pageVerse = document.querySelector('meta[name="passage-verse"]')?.content;
const requestedBook = pageBook || params.get("book");
if (bookById(requestedBook)) elements.book.value = requestedBook;
populateChapters(Number(pageChapter || params.get("chapter")) || 1);
const initialHome = !STATIC_PASSAGE && !["book", "chapter", "verse"].some(key => params.has(key));
loadPassage(pageVerse || params.get("verse"), initialHome);
