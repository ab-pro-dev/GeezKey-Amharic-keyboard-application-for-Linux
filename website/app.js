const $ = (selector) => document.querySelector(selector);
const menu = $(".menu");
function setMenu(open) {
  $("#nav").classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
}
menu.addEventListener("click", () => setMenu(!$("#nav").classList.contains("open")));
document.addEventListener("click", (event) => {
  if (!menu.contains(event.target)) setMenu(false);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && $("#nav").classList.contains("open")) {
    setMenu(false);
    menu.focus();
  }
});

// Expand the bundled layout into a longest-match table. Unlike the desktop
// engine, this preview replays the text without a composition timeout.
const sequences = new Map();
const letter = (key) => key.slice(4).toLowerCase();
function addFamily(prefix, family) {
  sequences.set(prefix, family[5]);
  for (const [form, keys] of Object.entries(layout.vowel_sequences)) {
    sequences.set(prefix + keys.map(letter).join(""), family[form - 1]);
  }
}
for (const [layer, entries] of Object.entries(layout.layers)) {
  for (const [key, value] of Object.entries(entries)) {
    const symbol = { KEY_DOT: ".", KEY_COMMA: ",", KEY_SEMICOLON: ";" }[key] || letter(key);
    const prefix = layer === "shift" ? symbol.toUpperCase() : symbol;
    if (Array.isArray(value)) addFamily(prefix, value);
    else if (layer === "base") sequences.set(prefix, value);
  }
}
for (const { keys, target } of layout.consonant_sequences) {
  addFamily(keys.map(letter).join(""), layout.layers[target.layer][target.key]);
}
for (const table of layout.standalone_tables) {
  for (const [form, keys] of Object.entries(table.sequences)) {
    const input = keys.map(letter).join("");
    sequences.set(table.layer === "shift" ? input.toUpperCase() : input, table.family[form - 1]);
  }
}
const maxLength = Math.max(...Array.from(sequences.keys(), (key) => key.length));
function compose(input) {
  let result = "";
  while (input) {
    let length = Math.min(maxLength, input.length);
    while (length > 1 && !sequences.has(input.slice(0, length))) length--;
    const key = input.slice(0, length);
    if (key !== "'") result += sequences.get(key) ?? key;
    input = input.slice(length);
  }
  return result;
}
const field = $("#latin");
function updateText() {
  $("#amharic").value = compose(field.value);
  $("[data-copy=amharic]").disabled = !$("#amharic").value;
}
field.addEventListener("input", updateText);
updateText();
document.querySelectorAll("[data-key]").forEach((button) => {
  button.addEventListener("click", () => {
    field.value = button.dataset.key;
    updateText();
    if (button.closest(".keys")) $("#try").scrollIntoView({ block: "center" });
    field.focus({ preventScroll: true });
    field.select();
  });
});
const descriptions = {
  typing: "GeezKey typing practice with ሰላም and the vowel guide",
  layout: "Keyboard layout showing the seven forms for H",
  assignments: "Key Assignments editor with controls to replace the H family",
};
const screenImage = $("#screen");
const choices = document.querySelectorAll("[data-screen]");
choices.forEach((choice) =>
  choice.addEventListener("click", () => {
    choices.forEach((item) => item.setAttribute("aria-pressed", String(choice === item)));
    const screen = choice.dataset.screen;
    screenImage.src = "assets/" + screen + ".png";
    screenImage.alt = descriptions[screen];
  }),
);
const dialog = $("dialog");
document.querySelectorAll("#expand, .guide-image").forEach((button) => {
  button.addEventListener("click", () => {
    const content = button.querySelector(".shot") || screenImage;
    const preview = content.cloneNode(true);
    (preview.querySelector("img") || preview).loading = "eager";
    $(".preview").replaceChildren(preview);
    dialog.setAttribute("aria-label", button.querySelector("img").alt);
    dialog.showModal();
  });
});
dialog.addEventListener("click", (event) => {
  if (event.target === dialog || event.target.closest("button")) dialog.close();
});
const commands = {
  apt: "sudo apt install geezkey",
  dnf: "sudo dnf install geezkey",
  pacman: "sudo pacman -Syu geezkey",
};
function updateCommand() {
  const distro = $("#distro").value;
  $("#warning").hidden = distro !== "pacman";
  $("#command").textContent = commands[distro];
}
$("#distro").addEventListener("change", updateCommand);
updateCommand();

let dismiss;
document.querySelectorAll("[data-copy]").forEach((button) => {
  button.addEventListener("click", async () => {
    const source = document.getElementById(button.dataset.copy);
    clearTimeout(dismiss);
    try {
      await navigator.clipboard.writeText(source.textContent);
      $("#status").textContent = button.dataset.copy === "command" ? "Command copied" : "Amharic text copied";
    } catch {
      window.getSelection().selectAllChildren(source);
      $("#status").textContent = "Text selected. Use your device’s copy command.";
    }
    dismiss = setTimeout(() => {
      $("#status").textContent = "";
    }, 3000);
  });
});
