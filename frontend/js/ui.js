// Shared rendering helpers. All user-provided text goes through esc() before
// it is placed into HTML, so item titles or reviews cannot inject markup.

export function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export const CATEGORIES = {
  textbooks: "Textbooks",
  electronics: "Electronics",
  calculators: "Calculators",
  musical_instruments: "Musical instruments",
  sports: "Sports",
};

export const CONDITIONS = {
  new: "New",
  like_new: "Like new",
  good: "Good",
  fair: "Fair",
};

export const STATUSES = {
  pending: "Pending",
  approved: "Approved",
  rejected: "Rejected",
  returned: "Returned",
  cancelled: "Cancelled",
};

export function options(map, selected) {
  return Object.entries(map)
    .map(([value, label]) => `<option value="${value}"${value === selected ? " selected" : ""}>${esc(label)}</option>`)
    .join("");
}

const money = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });
export function formatKzt(value) {
  const amount = Number(value) || 0;
  return amount === 0 ? "No deposit" : `${money.format(amount)} ₸ deposit`;
}

const dateFmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });
export function formatDate(iso) {
  const [y, m, d] = String(iso).split("-").map(Number);
  return dateFmt.format(new Date(y, m - 1, d));
}

export function isoDate(date) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export function addDays(iso, days) {
  const [y, m, d] = iso.split("-").map(Number);
  return isoDate(new Date(y, m - 1, d + days));
}

export function stamp(status) {
  return `<span class="stamp stamp--${esc(status)}">${esc(STATUSES[status] || status)}</span>`;
}

export function stars(rating, count) {
  if (!count) return `<span class="muted">No reviews yet</span>`;
  return `<span class="rating" aria-label="Rated ${rating} out of 5">★ ${Number(rating).toFixed(1)}</span> <span class="muted">(${count})</span>`;
}

// ---- toasts ----
export function toast(message, kind = "info") {
  const host = document.getElementById("toasts");
  if (!host) return;
  const el = document.createElement("div");
  el.className = `toast toast--${kind}`;
  el.setAttribute("role", kind === "error" ? "alert" : "status");
  el.textContent = message;
  host.appendChild(el);
  while (host.children.length > 3) host.firstElementChild.remove();
  setTimeout(() => {
    el.classList.add("toast--leaving");
    setTimeout(() => el.remove(), 300);
  }, kind === "error" ? 6000 : 3500);
}

// ---- forms ----
export function formData(form) {
  const data = {};
  new FormData(form).forEach((value, key) => {
    data[key] = typeof value === "string" ? value.trim() : value;
  });
  return data;
}

export function clearErrors(form) {
  form.querySelectorAll(".field-error").forEach((el) => el.remove());
  form.querySelectorAll("[aria-invalid]").forEach((el) => el.removeAttribute("aria-invalid"));
  const box = form.querySelector(".form-error");
  if (box) { box.textContent = ""; box.hidden = true; }
}

// Remove a field's error as soon as the user edits it.
function clearFieldOnInput(event) {
  const input = event.target;
  if (input.getAttribute("aria-invalid") !== "true") return;
  input.removeAttribute("aria-invalid");
  input.closest(".field")?.querySelector(".field-error")?.remove();
}

export function showError(form, error) {
  clearErrors(form);
  if (!form.dataset.liveClear) {
    form.addEventListener("input", clearFieldOnInput);
    form.dataset.liveClear = "1";
  }
  const entries = Object.entries((error && error.fields) || {});
  // Show the general message when there are no field errors or one can't be placed.
  let needsSummary = entries.length === 0;
  entries.forEach(([name, msg]) => {
    const input = form.querySelector(`[name="${name}"]`);
    if (!input) { needsSummary = true; return; }
    input.setAttribute("aria-invalid", "true");
    const note = document.createElement("p");
    note.className = "field-error";
    note.textContent = msg;
    (input.closest(".field") || input.parentElement).appendChild(note);
  });
  if (!needsSummary) {
    form.querySelector('[aria-invalid="true"]')?.focus();
    return;
  }
  const message = (error && error.message) || "Something went wrong.";
  const box = form.querySelector(".form-error");
  if (box) {
    box.textContent = message;
    box.hidden = false;
  } else {
    toast(message, "error");
  }
}

export async function withBusy(button, busyLabel, task) {
  const label = button.textContent;
  button.disabled = true;
  button.textContent = busyLabel;
  try {
    return await task();
  } finally {
    button.disabled = false;
    button.textContent = label;
  }
}

export function loadingBlock(text = "Loading…") {
  return `<div class="loading" role="status"><span class="spinner" aria-hidden="true"></span>${esc(text)}</div>`;
}

export function errorBlock(error, retryHref) {
  const retry = retryHref ? `<a class="btn btn--ghost" href="${retryHref}">Try again</a>` : "";
  return `<div class="empty empty--error"><p>${esc(error.message || "Something went wrong.")}</p>${retry}</div>`;
}

// ---- v4 helpers ----

// Simple line icons per category, used when an item has no photo.
const ICONS = {
  textbooks: '<path d="M8 10h22a4 4 0 0 1 4 4v30H12a4 4 0 0 1-4-4z"/><path d="M8 40a4 4 0 0 1 4-4h22"/><path d="M15 18h12M15 24h9"/>',
  electronics: '<rect x="9" y="12" width="30" height="22" rx="3"/><path d="M18 40h12M24 34v6"/><path d="m19 21 4 3-4 3M26 27h4"/>',
  calculators: '<rect x="12" y="7" width="24" height="34" rx="3"/><rect x="16" y="11" width="16" height="7" rx="1"/><path d="M17 25h2M23 25h2M29 25h2M17 31h2M23 31h2M29 31h2M17 36h2M23 36h8"/>',
  musical_instruments: '<path d="M30 8v22"/><path d="M30 8l8 4"/><circle cx="24" cy="32" r="6"/><circle cx="14" cy="36" r="5"/><path d="M19 36V14l11-4"/>',
  sports: '<circle cx="24" cy="24" r="15"/><path d="M24 9c-5 5-5 25 0 30M24 9c5 5 5 25 0 30M9.5 20h29M9.5 28h29"/>',
};

export function categoryIcon(category, size = 48) {
  return `<svg class="cat-icon" viewBox="0 0 48 48" width="${size}" height="${size}" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">${ICONS[category] || ICONS.textbooks}</svg>`;
}

export function heartIcon(filled) {
  return `<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="${filled ? "currentColor" : "none"}" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/></svg>`;
}

const relFmt = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
export function timeAgo(iso) {
  const seconds = Math.round((new Date(iso).getTime() - Date.now()) / 1000);
  const units = [["year", 31536000], ["month", 2592000], ["week", 604800], ["day", 86400], ["hour", 3600], ["minute", 60]];
  for (const [unit, size] of units) {
    if (Math.abs(seconds) >= size) return relFmt.format(Math.round(seconds / size), unit);
  }
  return "just now";
}

export function plural(n, word) {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

// Due-date chip for an approved booking: "Overdue by 2 days", "Due today", "3 days left".
export function dueChip(b) {
  if (b.status !== "approved" || b.days_left === null || b.days_left === undefined) return "";
  if (b.is_overdue) return `<span class="chip chip--bad" role="status">⚠ Overdue by ${plural(-b.days_left, "day")}</span>`;
  if (b.days_left === 0) return `<span class="chip chip--warn">Due today</span>`;
  if (b.days_left <= 2) return `<span class="chip chip--warn">${plural(b.days_left, "day")} left</span>`;
  return `<span class="chip">${plural(b.days_left, "day")} left</span>`;
}
