const form = document.querySelector("#reference-search");
const input = document.querySelector("#reference");
const message = document.querySelector("#reference-error");
const chapters = new Map(Array.from(document.querySelectorAll("a[data-verses]"), link =>
  [link.textContent.toLowerCase(), link]
));

form.hidden = false;
input.addEventListener("input", () => { message.textContent = ""; });
form.addEventListener("submit", event => {
  event.preventDefault();
  const match = /^([a-z]+)\s*(\d+)(?:\s*:\s*(\d+))?$/i.exec(input.value.trim());
  const link = match && chapters.get(match[1].toLowerCase() + " " + Number(match[2]));
  const verse = match?.[3] && String(Number(match[3]));
  if (link && (!verse || link.dataset.verses.split(",").includes(verse))) {
    const target = new URL(verse ? verse + "/" : "./", link.href);
    location.assign(target.protocol === "file:" ? new URL("index.html", target) : target);
    return;
  }
  message.textContent = "Enter an available Pentateuch reference, such as Exodus 3 or Exodus 3:14.";
  input.focus();
});
