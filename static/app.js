"use strict";

const toast = document.getElementById("toast");
let toastTimer;
function say(text) {
  toast.textContent = text;
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 2500);
}

// Copy a track code. The clipboard API only exists on https and localhost,
// so a phone opening the app over the home network uses the older command.
async function copy(text) {
  if (navigator.clipboard) return navigator.clipboard.writeText(text);
  const field = document.createElement("textarea");
  field.value = text;
  field.readOnly = true;
  field.className = "sr";
  document.body.append(field);
  field.select();
  const done = document.execCommand("copy");
  field.remove();
  if (!done) throw new Error("copy failed");
}

document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy]");
  if (!button) return;
  try {
    await copy(button.dataset.copy);
    say(toast.dataset.copied.replace("CODE", button.dataset.copy));
  } catch {
    say(toast.dataset.copyFailed.replace("CODE", button.dataset.copy));
  }
});

// Tell the server about something only the browser sees. Nobody waits for the answer.
function report(address, values = {}) {
  const body = new FormData();
  body.set("csrfmiddlewaretoken", document.querySelector('[name="csrfmiddlewaretoken"]').value);
  for (const [name, value] of Object.entries(values)) body.set(name, value);
  fetch(address, { method: "POST", body, keepalive: true }).catch(() => {});
}

// Count tracks opened in the app. The link stays direct, because phones may
// open the website instead of the app after a redirect.
document.addEventListener("click", (event) => {
  const link = event.target.closest("[data-opened]");
  if (link) report(link.dataset.opened);
});

// A photo that no longer opens gives way to the video's picture or to a plain cover.
// Errors don't bubble, so they are caught on the way down.
function replaceBroken(image) {
  const { fallback } = image.dataset;
  if (fallback && image.src !== fallback) {
    image.src = fallback;
    return;
  }
  const cover = image.closest(".cover");
  image.remove();
  if (cover.matches("main > :not([data-youtube])")) cover.remove();
}
document.addEventListener("error", (event) => {
  if (event.target.matches?.(".cover img")) replaceBroken(event.target);
}, true);
for (const image of document.querySelectorAll(".cover img")) {
  if (image.complete && !image.naturalWidth && image.currentSrc) replaceBroken(image);
}

// Hearts fill in right away and go back if saving fails.
for (const form of document.querySelectorAll("[data-favorite]")) {
  const button = form.querySelector("button");
  const show = (on) => {
    button.setAttribute("aria-pressed", on);
    button.value = on ? "0" : "1";
  };
  let busy = false;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy) return;
    busy = true;
    const wanted = button.value === "1";
    const body = new FormData(form);
    body.set("favorite", button.value);
    show(wanted);
    try {
      const response = await fetch(form.action, { method: "POST", body, keepalive: true, headers: { Accept: "application/json" } });
      if (!response.ok || response.redirected) throw new Error(response.status);
    } catch {
      show(!wanted);
      say(toast.dataset.saveFailed);
    }
    busy = false;
  });
}

// YouTube videos play in place. The player loads only after a tap, so a page
// with many tracks stays light, and one video plays at a time.
let playing = null;
document.addEventListener("click", (event) => {
  const link = event.target.closest("[data-youtube]");
  if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  playing?.player.replaceWith(playing.link);
  const player = document.createElement("div");
  player.className = "cover";
  const frame = document.createElement("iframe");
  frame.src = `https://www.youtube-nocookie.com/embed/${link.dataset.youtube}?autoplay=1&playsinline=1&rel=0`;
  frame.title = link.dataset.title;
  frame.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
  frame.allowFullscreen = true;
  // YouTube refuses to play when it can't see which site shows the video.
  frame.referrerPolicy = "strict-origin-when-cross-origin";
  player.append(frame);
  link.replaceWith(player);
  frame.focus();
  playing = { link, player };
});

// The language changes as soon as one is picked.
for (const form of document.querySelectorAll("[data-autosubmit]")) {
  form.addEventListener("change", () => form.requestSubmit());
}

// Filters apply as soon as they change.
for (const form of document.querySelectorAll("[data-filters]")) {
  form.addEventListener("change", (event) => {
    if (!event.target.closest("[data-pieces]")) form.requestSubmit();
  });
  form.addEventListener("submit", () => {
    for (const field of form.elements) if (field.name && !field.value) field.disabled = true;
  });
}
// Coming back with the browser's Back button must not leave them disabled.
window.addEventListener("pageshow", () => {
  for (const field of document.querySelectorAll("[data-filters] :disabled")) field.disabled = false;
});

// Pieces are picked in a window and only apply with its "Show tracks" button.
const picker = document.querySelector("[data-pieces]");
if (picker) {
  const boxes = [...picker.querySelectorAll('[name="pieces"]')];
  const search = picker.querySelector("[data-search-pieces]");
  const count = () => {
    const picked = boxes.filter((box) => box.checked).length;
    picker.querySelector("[data-picked-count]").textContent = picked ? `(${picked})` : "";
    picker.querySelector("[data-clear-pieces]").disabled = !picked;
  };
  const find = () => {
    const text = search.value.trim().toLowerCase();
    for (const item of picker.querySelectorAll("[data-name]")) item.hidden = !item.dataset.name.toLowerCase().includes(text);
    for (const section of picker.querySelectorAll("section")) section.hidden = !section.querySelector("[data-name]:not([hidden])");
    picker.querySelector("[data-no-pieces]").hidden = Boolean(picker.querySelector("section:not([hidden])"));
  };
  let applied = false;
  document.querySelector("[data-open-pieces]").addEventListener("click", () => {
    applied = false;
    search.value = "";
    find();
    count();
    picker.showModal();
  });
  picker.addEventListener("change", count);
  search.addEventListener("input", find);
  // Sent when the person is done typing, not at every letter.
  search.addEventListener("change", () => {
    const text = search.value.trim();
    if (text && !picker.querySelector("[data-no-pieces]").hidden) report(search.dataset.notFound, { q: text });
  });
  // Enter closes the keyboard instead of applying the filter.
  search.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    event.preventDefault();
    search.blur();
  });
  picker.querySelector("[data-clear-pieces]").addEventListener("click", () => {
    for (const box of boxes) box.checked = false;
    count();
  });
  picker.querySelector("[data-close-pieces]").addEventListener("click", () => picker.close());
  picker.addEventListener("click", (event) => {
    if (event.target === picker) picker.close();
  });
  picker.closest("form").addEventListener("submit", () => {
    applied = true;
    picker.close();
  });
  // Closing without applying brings back the pieces the list is showing.
  picker.addEventListener("close", () => {
    if (!applied) for (const box of boxes) box.checked = box.defaultChecked;
  });
}

// Set quantities save by themselves, one request at a time per set.
for (const form of document.querySelectorAll("[data-stepper]")) {
  const input = form.elements.quantity;
  const row = form.closest(".row");
  let saved = Number(input.value);
  let busy = false;
  let timer;

  const show = () => {
    form.querySelector('[data-step="-1"]').disabled = Number(input.value) <= 0;
    form.querySelector('[data-step="1"]').disabled = Number(input.value) >= 99;
    row?.classList.toggle("is-owned", Number(input.value) > 0);
  };

  const save = async () => {
    if (busy || Number(input.value) === saved) return;
    busy = true;
    const wanted = Number(input.value);
    let failed = false;
    try {
      const body = new FormData(form);
      body.set("quantity", wanted);
      const response = await fetch(form.action, { method: "POST", body, headers: { Accept: "application/json" } });
      if (!response.ok || response.redirected) throw new Error(response.status);
      const { summary } = await response.json();
      saved = wanted;
      for (const [name, value] of Object.entries(summary)) {
        const target = document.querySelector(`[data-summary="${name}"]`);
        if (target) target.textContent = value;
      }
    } catch {
      failed = true;
      input.value = saved;
      show();
      say(toast.dataset.saveFailed);
    }
    busy = false;
    if (!failed) save();
  };

  const change = (value) => {
    input.value = Math.min(99, Math.max(0, Math.trunc(Number(value)) || 0));
    show();
    clearTimeout(timer);
    timer = setTimeout(save, 350);
  };

  form.addEventListener("click", (event) => {
    const button = event.target.closest("[data-step]");
    if (button) change(Number(input.value) + Number(button.dataset.step));
  });
  input.addEventListener("change", () => change(input.value));
  input.addEventListener("focus", () => input.select());
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    change(input.value);
  });
  // Leaving right after a tap must not lose it.
  window.addEventListener("pagehide", () => {
    if (Number(input.value) === saved) return;
    const body = new FormData(form);
    body.set("quantity", Number(input.value));
    fetch(form.action, { method: "POST", body, keepalive: true });
  });
  show();
}
