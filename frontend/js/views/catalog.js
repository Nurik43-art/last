import { api, apiUrl } from "../api.js";
import { bindHearts, heartButton, loadFavorites } from "../favorites.js";
import { session } from "../session.js";
import {
  CATEGORIES, CONDITIONS, categoryIcon, errorBlock, esc, formatKzt, loadingBlock, options, stars, toast,
} from "../ui.js";

const PAGE_SIZE = 12;
const SORTS = {
  newest: "Newest first",
  popular: "Most borrowed",
  rating: "Best-rated lenders",
  deposit_asc: "Deposit: low to high",
  deposit_desc: "Deposit: high to low",
};

// Photo if there is one, otherwise the category icon on the category colour.
export function itemCover(item, cls = "item-card__cover") {
  return item.image_url
    ? `<span class="${cls}"><img src="${esc(apiUrl(item.image_url))}" alt="" loading="lazy" decoding="async"></span>`
    : `<span class="${cls} ${cls}--empty">${categoryIcon(item.category, 56)}</span>`;
}

export function itemCard(item, { showOwner = true } = {}) {
  const availability = item.is_available
    ? `<span class="pill pill--ok">Available</span>`
    : `<span class="pill pill--busy">On loan</span>`;
  return `
    <div class="item-card-wrap">
    <a class="item-card cat--${esc(item.category)}" href="#/items/${item.id}">
      ${itemCover(item)}
      <span class="item-card__body">
        <span class="item-card__category">${esc(CATEGORIES[item.category])}</span>
        <span class="item-card__title">${esc(item.title)}</span>
        <span class="item-card__meta">${esc(CONDITIONS[item.condition])} condition, ${esc(formatKzt(item.deposit_kzt))}</span>
        <span class="item-card__foot">
          ${showOwner ? `<span class="owner"><span class="owner__name">${esc(item.owner_name)}</span><span>${stars(item.owner_rating, item.owner_reviews_count)}</span></span>` : "<span></span>"}
          ${availability}
        </span>
      </span>
    </a>
    ${heartButton(item)}
    </div>`;
}

// Decorative shelf of book spines in the category colours (deterministic, no randomness).
function shelf() {
  const colors = ["var(--cat-textbooks)", "var(--marker)", "var(--cat-electronics)", "var(--sky)",
    "var(--cat-musical_instruments)", "var(--ink)", "var(--cat-calculators)", "var(--cat-sports)"];
  const spines = [];
  for (let i = 0; i < 110; i += 1) {
    const h = 18 + ((i * 37) % 22);
    const w = 8 + ((i * 13) % 9);
    const lean = i === 11 || i === 38 ? ' class="lean"' : "";
    spines.push(`<i${lean} style="--h:${h}px;--w:${w}px;--c:${colors[(i * 5) % colors.length]};--i:${i}"></i>`);
  }
  return `<div class="shelf" aria-hidden="true">${spines.join("")}</div>`;
}

export async function catalogView(root, ctx) {
  const q = ctx.query;
  const filters = {
    search: q.get("search") || "",
    category: q.get("category") || "",
    max_deposit: q.get("max_deposit") || "",
    available_only: q.get("available_only") === "true",
    sort: q.get("sort") || "newest",
  };
  let page = Math.max(Number(q.get("page")) || 1, 1);
  const user = session.user;

  root.innerHTML = `
    <section class="hero">
      ${shelf()}
      <div>
        <h1>Borrow it from someone on campus</h1>
        <p>Textbooks, calculators, instruments and gear, lent by students for up to 14 days.</p>
      </div>
      ${user ? `<a class="btn btn--primary" href="#/items/new">List an item</a>` : `<a class="btn btn--primary" href="#/register">Join to borrow</a>`}
    </section>
    <div class="catalog">
      <form class="filters panel" id="filters" role="search">
        <div class="field">
          <label for="f-search">Search</label>
          <input id="f-search" name="search" type="search" placeholder="Title or description" value="${esc(filters.search)}">
        </div>
        <div class="field">
          <label for="f-category">Category</label>
          <select id="f-category" name="category"><option value="">All categories</option>${options(CATEGORIES, filters.category)}</select>
        </div>
        <div class="field">
          <label for="f-deposit">Deposit up to, ₸</label>
          <input id="f-deposit" name="max_deposit" type="number" min="0" step="500" value="${esc(filters.max_deposit)}" placeholder="Any">
        </div>
        <label class="check"><input type="checkbox" name="available_only" ${filters.available_only ? "checked" : ""}> Available now</label>
        <button type="reset" class="btn btn--ghost btn--small">Clear filters</button>
      </form>
      <div>
        <div class="results-head">
          <p class="results-count" id="results-count" aria-live="polite"></p>
          <label class="inline-field">Sort
            <select id="f-sort" form="filters" name="sort">${options(SORTS, filters.sort)}</select>
          </label>
        </div>
        <div id="results">${loadingBlock("Loading items…")}</div>
        <nav class="pager" id="pager" aria-label="Pages"></nav>
      </div>
    </div>`;

  const form = root.querySelector("#filters");
  const results = root.querySelector("#results");
  const count = root.querySelector("#results-count");

  const pager = root.querySelector("#pager");
  const sortSelect = root.querySelector("#f-sort");

  async function load() {
    const params = {
      search: form.search.value.trim(),
      category: form.category.value,
      max_deposit: form.max_deposit.value,
      available_only: form.available_only.checked,
      sort: sortSelect.value,
    };
    // Keep filters, sort and page in the URL so the page can be shared or refreshed.
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => { if (v && !(k === "sort" && v === "newest")) qs.set(k, String(v)); });
    if (page > 1) qs.set("page", String(page));
    history.replaceState(null, "", `#/${qs.toString() ? `?${qs}` : ""}`);

    results.innerHTML = loadingBlock("Loading items…");
    try {
      const [{ data: items, total }] = await Promise.all([
        api.listItemsPage({ ...params, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE }),
        loadFavorites(),
      ]);
      if (!ctx.isCurrent()) return;
      const pages = Math.max(Math.ceil(total / PAGE_SIZE), 1);
      if (page > pages) { page = pages; return load(); }
      const from = total ? (page - 1) * PAGE_SIZE + 1 : 0;
      count.textContent = total > PAGE_SIZE
        ? `${from}–${from + items.length - 1} of ${total} items`
        : `${total} ${total === 1 ? "item" : "items"}`;
      results.innerHTML = items.length
        ? `<div class="grid">${items.map((i) => itemCard(i)).join("")}</div>`
        : `<div class="empty"><p>Nothing matches these filters.</p>${user ? `<a class="btn btn--ghost" href="#/items/new">List the first one</a>` : ""}</div>`;
      pager.innerHTML = pages > 1 ? `
        <button type="button" class="btn btn--ghost btn--small" data-page="${page - 1}" ${page === 1 ? "disabled" : ""}>← Previous</button>
        ${Array.from({ length: pages }, (_, i) => i + 1).map((n) => `<button type="button" class="pager__n" data-page="${n}" ${n === page ? 'aria-current="page"' : ""}>${n}</button>`).join("")}
        <button type="button" class="btn btn--ghost btn--small" data-page="${page + 1}" ${page === pages ? "disabled" : ""}>Next →</button>` : "";
    } catch (error) {
      count.textContent = "";
      pager.innerHTML = "";
      results.innerHTML = errorBlock(error);
    }
  }

  let timer;
  const reload = () => { page = 1; load(); };
  form.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(reload, 300); });
  form.addEventListener("submit", (e) => { e.preventDefault(); reload(); });
  form.addEventListener("reset", () => setTimeout(() => { sortSelect.value = "newest"; reload(); }, 0));
  sortSelect.addEventListener("change", reload);
  pager.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-page]");
    if (!btn || btn.disabled) return;
    page = Number(btn.dataset.page);
    load().then(() => root.querySelector(".results-head")?.scrollIntoView({ behavior: "smooth", block: "start" }));
  });
  bindHearts(results);
  await load();
}

export async function myItemsView(root, ctx) {
  const user = session.user;
  root.innerHTML = `
    <header class="page-head">
      <h1>My items</h1>
      <a class="btn btn--primary" href="#/items/new">List an item</a>
    </header>
    <div id="mine">${loadingBlock()}</div>`;
  const box = root.querySelector("#mine");
  try {
    const [items] = await Promise.all([api.listItems({ owner_id: user.id, sort: "newest" }), loadFavorites()]);
    if (!ctx.isCurrent()) return;
    box.innerHTML = items.length
      ? `<div class="grid">${items.map((i) => itemCard(i, { showOwner: false })).join("")}</div>`
      : `<div class="empty"><p>You haven't listed anything yet. Items you lend show up here.</p><a class="btn btn--primary" href="#/items/new">List an item</a></div>`;
    bindHearts(box);
  } catch (error) {
    box.innerHTML = errorBlock(error);
    toast(error.message, "error");
  }
}

export async function favoritesView(root, ctx) {
  root.innerHTML = `
    <header class="page-head"><h1>Saved items</h1><a class="btn btn--ghost" href="#/">Browse the catalog</a></header>
    <div id="saved">${loadingBlock()}</div>`;
  const box = root.querySelector("#saved");
  const empty = `<div class="empty"><p>Nothing saved yet. Tap the heart on any item to keep it here.</p><a class="btn btn--primary" href="#/">Browse the catalog</a></div>`;
  try {
    const [items] = await Promise.all([api.listFavorites(), loadFavorites()]);
    if (!ctx.isCurrent()) return;
    box.innerHTML = items.length ? `<div class="grid">${items.map((i) => itemCard(i)).join("")}</div>` : empty;
    bindHearts(box, (id, on) => {
      if (on) return;
      box.querySelector(`[data-fav="${id}"]`)?.closest(".item-card-wrap")?.remove();
      if (!box.querySelector(".item-card-wrap")) box.innerHTML = empty;
    });
  } catch (error) {
    box.innerHTML = errorBlock(error);
  }
}
