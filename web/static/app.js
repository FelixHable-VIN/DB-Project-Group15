"use strict";

// Ask before actions that cannot be undone.
document.addEventListener("submit", (event) => {
  const question = event.target.dataset.confirm;
  if (question && !window.confirm(question)) event.preventDefault();
});

// Rows that can be added and removed (team members, implants, lots).
document.addEventListener("click", (event) => {
  const add = event.target.closest("[data-add]");
  if (add) {
    const box = add.closest("[data-repeat]");
    const rows = box.querySelector(".rows");
    rows.append(box.querySelector("template").content.cloneNode(true));
    rows.lastElementChild.querySelector("select, input:not([type=hidden])").focus();
  }
  const remove = event.target.closest("[data-remove]");
  if (remove) remove.closest(".repeat-row").remove();
});

// Type-ahead fields. The hidden input gets a value only when an entry is chosen.
let listNumber = 0;

function lookupParts(input) {
  const box = input.closest(".lookup");
  return { box, hidden: box.querySelector("input[type=hidden]"), list: box.querySelector(".lookup-list") };
}

function closeList(input) {
  const { list } = lookupParts(input);
  list.hidden = true;
  input.setAttribute("aria-expanded", "false");
  input.removeAttribute("aria-activedescendant");
}

function choose(input, option) {
  const { hidden } = lookupParts(input);
  hidden.value = option.dataset.id;
  input.value = option.dataset.text;
  input.setCustomValidity("");
  closeList(input);
}

async function searchLookup(input) {
  const { box, list } = lookupParts(input);
  const url = new URL(box.dataset.source, location.href);
  url.searchParams.set("q", input.value);
  const vendor = box.closest("[data-vendor-lots]") && document.getElementById("vendor_id").value;
  if (vendor) url.searchParams.set("vendor", vendor);
  const ticket = (input.ticket = (input.ticket || 0) + 1);
  let found;
  try {
    const response = await fetch(url);
    if (!response.ok || response.redirected) throw new Error(response.status);
    found = await response.json();
  } catch {
    found = null;
  }
  // A newer search or a lost focus makes this answer obsolete.
  if (ticket !== input.ticket || document.activeElement !== input) return;
  if (!list.id) list.id = `lookup-${++listNumber}`;
  input.setAttribute("aria-controls", list.id);
  list.replaceChildren();
  (found || []).forEach((entry, index) => {
    const option = document.createElement("div");
    option.id = `${list.id}-${index}`;
    option.setAttribute("role", "option");
    option.dataset.id = entry.id;
    option.dataset.text = entry.text;
    option.textContent = entry.text;
    const hint = document.createElement("small");
    hint.textContent = entry.hint;
    option.append(hint);
    list.append(option);
  });
  if (!list.children.length) {
    const note = document.createElement("div");
    note.className = "nothing";
    note.textContent = found ? "Nothing found" : "The search failed. Reload the page.";
    list.append(note);
  }
  list.hidden = false;
  input.setAttribute("aria-expanded", "true");
}

const isLookup = (element) => element.matches?.(".lookup input[role=combobox]");

document.addEventListener("input", (event) => {
  if (!isLookup(event.target)) return;
  const input = event.target;
  lookupParts(input).hidden.value = "";
  input.setCustomValidity(input.value ? "Choose an entry from the list." : "");
  clearTimeout(input.timer);
  input.timer = setTimeout(() => searchLookup(input), 180);
});
document.addEventListener("focusin", (event) => { if (isLookup(event.target) && !event.target.value) searchLookup(event.target); });
document.addEventListener("focusout", (event) => { if (isLookup(event.target)) closeList(event.target); });
document.addEventListener("mousedown", (event) => {
  const option = event.target.closest?.(".lookup-list [role=option]");
  if (!option) return;
  event.preventDefault();
  choose(option.closest(".lookup").querySelector("input[role=combobox]"), option);
});
document.addEventListener("keydown", (event) => {
  if (!isLookup(event.target)) return;
  const input = event.target;
  const { list } = lookupParts(input);
  if (list.hidden) return;
  const options = [...list.querySelectorAll("[role=option]")];
  const current = options.findIndex((o) => o.classList.contains("on"));
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    if (!options.length) return;
    const step = event.key === "ArrowDown" ? 1 : -1;
    const next = current < 0 ? (step > 0 ? 0 : options.length - 1) : (current + step + options.length) % options.length;
    options.forEach((o, i) => { o.classList.toggle("on", i === next); o.setAttribute("aria-selected", i === next); });
    options[next].scrollIntoView({ block: "nearest" });
    input.setAttribute("aria-activedescendant", options[next].id);
  } else if (event.key === "Enter") {
    event.preventDefault();
    if (current >= 0) choose(input, options[current]);
  } else if (event.key === "Escape") {
    closeList(input);
  }
});

// Implants can be recorded only for a surgery in progress or completed.
const implants = document.getElementById("implants");
if (implants) {
  const status = document.getElementById("status");
  const update = () => {
    const allowed = ["IN_PROGRESS", "COMPLETED"].includes(status.value);
    implants.querySelector("[data-when-allowed]").hidden = !allowed;
    implants.querySelector("[data-when-blocked]").hidden = allowed;
    implants.querySelectorAll(".rows input").forEach((i) => { i.disabled = !allowed; });
  };
  status.addEventListener("change", update);
  update();
}

// A new surgery gets an end two hours after its start.
const start = document.getElementById("start_time");
const end = document.getElementById("end_time");
if (start && end) {
  start.addEventListener("change", () => {
    if (!start.value || end.value) return;
    const time = new Date(`${start.value}:00Z`);
    time.setUTCHours(time.getUTCHours() + 2);
    end.value = time.toISOString().slice(0, 16);
  });
}

// Severity and revision need a complication.
const complication = document.getElementById("complication_type_id");
if (complication && document.getElementById("follow-up")) {
  const severity = document.getElementById("severity");
  const revision = document.getElementById("revision_required");
  const update = () => {
    severity.disabled = revision.disabled = !complication.value;
    severity.required = Boolean(complication.value);
    if (!complication.value) { severity.value = ""; revision.checked = false; }
  };
  complication.addEventListener("change", update);
  update();
}
