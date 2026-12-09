// Availability calendar for the item page: two months, taken days greyed out,
// click a start day and an end day to fill the booking form.
import { addDays, isoDate } from "./ui.js";

const monthFmt = new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric" });
const WEEKDAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"];

// { "2026-12-10": "approved" | "pending" }
export function busyMap(periods) {
  const map = {};
  periods.forEach(({ start_date, end_date, status }) => {
    for (let d = start_date; d <= end_date; d = addDays(d, 1)) {
      if (map[d] !== "approved") map[d] = status; // approved wins over pending
    }
  });
  return map;
}

export function rangeIsFree(busy, start, end) {
  for (let d = start; d <= end; d = addDays(d, 1)) if (busy[d]) return false;
  return true;
}

function monthGrid(year, month, state) {
  const first = new Date(year, month, 1);
  const lead = (first.getDay() + 6) % 7; // Monday first
  const days = new Date(year, month + 1, 0).getDate();
  const cells = [];
  for (let i = 0; i < lead; i += 1) cells.push(`<span class="cal__pad"></span>`);
  for (let day = 1; day <= days; day += 1) {
    const iso = isoDate(new Date(year, month, day));
    const busy = state.busy[iso];
    const past = iso < state.today;
    const inRange = state.start && state.end && iso >= state.start && iso <= state.end;
    const edge = iso === state.start || iso === state.end;
    const cls = ["cal__day", busy && `is-${busy}`, past && "is-past", inRange && "is-range", edge && "is-edge",
      iso === state.today && "is-today"].filter(Boolean).join(" ");
    const label = `${day} ${monthFmt.format(first)}${busy ? `, ${busy === "approved" ? "booked" : "requested"}` : ""}`;
    cells.push(`<button type="button" class="${cls}" data-day="${iso}" aria-label="${label}"${past || busy || !state.interactive ? " disabled" : ""}${edge ? ' aria-pressed="true"' : ""}>${day}</button>`);
  }
  return `
    <div class="cal__month">
      <p class="cal__title">${monthFmt.format(first)}</p>
      <div class="cal__grid" role="group" aria-label="${monthFmt.format(first)}">
        ${WEEKDAYS.map((w) => `<span class="cal__wd" aria-hidden="true">${w}</span>`).join("")}
        ${cells.join("")}
      </div>
    </div>`;
}

/**
 * Render into `host`. `onSelect(start, end)` fires when the user picks a range.
 * Returns { setRange(start, end) } to sync the highlight with the date inputs.
 */
export function mountCalendar(host, periods, { interactive = true, maxDays = 14, onSelect, onInvalid } = {}) {
  const now = new Date();
  const state = { busy: busyMap(periods), today: isoDate(now), start: null, end: null, offset: 0, interactive, picking: false };

  function render() {
    const base = new Date(now.getFullYear(), now.getMonth() + state.offset, 1);
    const next = new Date(base.getFullYear(), base.getMonth() + 1, 1);
    host.innerHTML = `
      <div class="cal">
        <div class="cal__nav">
          <button type="button" class="btn btn--ghost btn--small" data-step="-1" ${state.offset === 0 ? "disabled" : ""} aria-label="Previous month">‹</button>
          <button type="button" class="btn btn--ghost btn--small" data-step="1" ${state.offset >= 4 ? "disabled" : ""} aria-label="Next month">›</button>
        </div>
        <div class="cal__months">${monthGrid(base.getFullYear(), base.getMonth(), state)}${monthGrid(next.getFullYear(), next.getMonth(), state)}</div>
        <ul class="cal__legend">
          <li><span class="cal__key is-free"></span>Free</li>
          <li><span class="cal__key is-pending"></span>Requested</li>
          <li><span class="cal__key is-approved"></span>Booked</li>
          ${interactive ? `<li><span class="cal__key is-range"></span>Your dates</li>` : ""}
        </ul>
        ${interactive ? `<p class="cal__hint muted" aria-live="polite">${state.picking ? "Now pick the return day." : "Click a start day, then a return day."}</p>` : ""}
      </div>`;
  }

  host.addEventListener("click", (event) => {
    const step = event.target.closest("[data-step]");
    if (step) { state.offset += Number(step.dataset.step); render(); return; }
    const cell = event.target.closest("[data-day]");
    if (!cell || cell.disabled) return;
    const day = cell.dataset.day;
    if (!state.picking || day < state.start) {
      state.start = day; state.end = day; state.picking = true;
    } else if (day > addDays(state.start, maxDays)) {
      onInvalid?.(`Bookings can last up to ${maxDays} days.`);
      return;
    } else if (!rangeIsFree(state.busy, state.start, day)) {
      onInvalid?.("Those dates overlap with another booking.");
      return;
    } else {
      state.end = day; state.picking = false;
    }
    render();
    host.querySelector(`[data-day="${day}"]`)?.focus();
    onSelect?.(state.start, state.end);
  });

  render();
  return {
    busy: state.busy,
    setRange(start, end) { state.start = start; state.end = end; state.picking = false; render(); },
  };
}
