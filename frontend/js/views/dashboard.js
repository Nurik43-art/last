// Admin dashboard: headline numbers, then charts drawn as plain SVG/HTML (no chart library).
// Every chart has a hover tooltip, visible value labels and a data table for screen readers.
import { api } from "../api.js";
import { CATEGORIES, STATUSES, errorBlock, esc, loadingBlock, stars } from "../ui.js";

const dayFmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });

function tile(value, label, note = "", tone = "") {
  return `<li class="tile${tone ? ` tile--${tone}` : ""}"><span class="tile__value">${value}</span><span class="tile__label">${label}</span>${note ? `<span class="tile__note">${note}</span>` : ""}</li>`;
}

// Vertical column chart (one series): bookings created per week.
function weeklyChart(rows) {
  const W = 960, H = 260, pad = { t: 28, r: 8, b: 30, l: 8 };
  const max = Math.max(1, ...rows.map((r) => r.count));
  const slot = (W - pad.l - pad.r) / rows.length;
  const barW = Math.min(64, slot - 16);
  const y = (v) => pad.t + (H - pad.t - pad.b) * (1 - v / max);
  const bars = rows.map((r, i) => {
    const x = pad.l + slot * i + (slot - barW) / 2;
    const top = y(r.count);
    const h = H - pad.b - top;
    const label = `Week of ${dayFmt.format(new Date(r.key))}: ${r.count} booking${r.count === 1 ? "" : "s"}`;
    // Rounded top only, square at the baseline.
    const path = h > 0
      ? `M${x},${H - pad.b} V${top + Math.min(4, h)} Q${x},${top} ${x + Math.min(4, barW / 2)},${top} H${x + barW - Math.min(4, barW / 2)} Q${x + barW},${top} ${x + barW},${top + Math.min(4, h)} V${H - pad.b} Z`
      : "";
    return `
      <g class="chart__mark" tabindex="0" data-tip="${esc(label)}" aria-label="${esc(label)}">
        <rect class="chart__hit" x="${pad.l + slot * i}" y="${pad.t}" width="${slot}" height="${H - pad.t - pad.b}"/>
        ${path ? `<path class="chart__bar" d="${path}"/>` : ""}
        ${r.count ? `<text class="chart__value" x="${x + barW / 2}" y="${top - 6}" text-anchor="middle">${r.count}</text>` : ""}
        <text class="chart__axis" x="${x + barW / 2}" y="${H - 8}" text-anchor="middle">${dayFmt.format(new Date(r.key))}</text>
      </g>`;
  }).join("");
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Bookings per week">
    <line class="chart__base" x1="${pad.l}" x2="${W - pad.r}" y1="${H - pad.b}" y2="${H - pad.b}"/>${bars}</svg>`;
}

// Horizontal bars with the label and value as text, so colour carries nothing.
function barList(rows, labelFor, { unit = "" } = {}) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  return `<ul class="hbars">${rows.map((r) => {
    const label = labelFor(r.key);
    return `<li class="chart__mark" tabindex="0" data-tip="${esc(`${label}: ${r.count}${unit}`)}">
      <span class="hbars__label">${esc(label)}</span>
      <span class="hbars__track"><span class="hbars__bar" style="width:${(r.count / max) * 100}%"></span></span>
      <span class="hbars__value">${r.count}</span>
    </li>`;
  }).join("")}</ul>`;
}

function table(caption, head, rows) {
  return `<details class="data-table"><summary>Show as table</summary>
    <table class="table"><caption class="sr-only">${esc(caption)}</caption>
      <thead><tr>${head.map((h) => `<th scope="col">${esc(h)}</th>`).join("")}</tr></thead>
      <tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody>
    </table></details>`;
}

function bindTooltips(root) {
  const tip = document.createElement("div");
  tip.className = "chart-tip";
  tip.setAttribute("role", "tooltip");
  tip.hidden = true;
  root.appendChild(tip);
  const show = (el, x, y) => {
    tip.textContent = el.dataset.tip;
    tip.hidden = false;
    const r = root.getBoundingClientRect();
    tip.style.left = `${x - r.left + 12}px`;
    tip.style.top = `${y - r.top - 36}px`;
  };
  root.addEventListener("pointermove", (e) => {
    const el = e.target.closest("[data-tip]");
    if (el) show(el, e.clientX, e.clientY); else tip.hidden = true;
  });
  root.addEventListener("pointerleave", () => { tip.hidden = true; });
  root.addEventListener("focusin", (e) => {
    const el = e.target.closest("[data-tip]");
    if (!el) return;
    const b = el.getBoundingClientRect();
    show(el, b.left + b.width / 2, b.top);
  });
  root.addEventListener("focusout", () => { tip.hidden = true; });
}

export async function dashboardView(root, ctx) {
  root.innerHTML = `<header class="page-head"><h1>Dashboard</h1></header>${loadingBlock("Crunching numbers…")}`;
  let s;
  try {
    s = await api.adminStats();
  } catch (error) {
    if (ctx.isCurrent()) root.innerHTML = errorBlock(error, "#/dashboard");
    return;
  }
  if (!ctx.isCurrent()) return;

  const statusRows = ["pending", "approved", "returned", "rejected", "cancelled"].map((k) => ({ key: k, count: s.bookings_by_status[k] || 0 }));
  const weekTotal = s.bookings_per_week.reduce((a, r) => a + r.count, 0);

  root.innerHTML = `<div class="dash-root">
    <header class="page-head">
      <h1>Dashboard</h1>
      <a class="btn btn--ghost" href="#/admin">Manage users</a>
    </header>
    <ul class="tiles">
      ${tile(s.users, "students", `${s.active_users} active`)}
      ${tile(s.items, "items listed", `${s.available_items} available now`)}
      ${tile(s.bookings, "bookings", `${Math.round(s.approval_rate * 100)}% of requests approved`)}
      ${tile(s.reviews ? s.average_rating.toFixed(2) : "–", "average rating", `${s.reviews} reviews`)}
      ${tile(s.overdue, "overdue loans", s.overdue ? "⚠ need attention" : "all on time", s.overdue ? "bad" : "")}
    </ul>
    <div class="dash">
      <section class="panel dash__wide">
        <h2>Bookings per week</h2>
        <p class="muted">${weekTotal} requests in the last 8 weeks</p>
        ${weeklyChart(s.bookings_per_week)}
        ${table("Bookings per week", ["Week starting", "Bookings"], s.bookings_per_week.map((r) => [r.key, r.count]))}
      </section>
      <section class="panel">
        <h2>Bookings by status</h2>
        ${barList(statusRows, (k) => STATUSES[k])}
      </section>
      <section class="panel">
        <h2>Items by category</h2>
        ${s.items_by_category.length ? barList(s.items_by_category, (k) => CATEGORIES[k] || k) : `<p class="muted">No items yet.</p>`}
      </section>
      <section class="panel dash__wide">
        <h2>Top lenders</h2>
        ${s.top_lenders.length ? `<ol class="leaders">${s.top_lenders.map((u, i) => `
          <li><span class="leaders__rank">${i + 1}</span>
            <a href="#/users/${u.id}">${esc(u.name)}</a>
            <span class="muted">${u.completed_loans} completed loan${u.completed_loans === 1 ? "" : "s"}</span>
            <span>${stars(u.rating, u.completed_loans)}</span></li>`).join("")}</ol>`
          : `<p class="muted">No completed loans yet.</p>`}
      </section>
    </div></div>`;
  // Listeners live on the inner wrapper, which is replaced on every visit (no listener pile-up on <main>).
  bindTooltips(root.querySelector(".dash-root"));
}
