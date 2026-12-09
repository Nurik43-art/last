// Public lender page: rating, activity, items and the reviews behind the rating.
// It uses the public endpoints, so no email or student ID is ever shown.
import { api } from "../api.js";
import { bindHearts, loadFavorites } from "../favorites.js";
import { CONDITIONS, errorBlock, esc, loadingBlock, plural, stars } from "../ui.js";
import { itemCard } from "./catalog.js";

export async function userView(root, ctx) {
  const id = Number(ctx.params[0]);
  root.innerHTML = loadingBlock("Loading profile…");
  let profile, items, reviews;
  try {
    [profile, items, reviews] = await Promise.all([
      api.publicProfile(id), api.listItems({ owner_id: id, sort: "newest" }), api.userReviews(id), loadFavorites(),
    ]);
  } catch (error) {
    if (ctx.isCurrent()) root.innerHTML = errorBlock(error, "#/");
    return;
  }
  if (!ctx.isCurrent()) return;

  const breakdown = [5, 4, 3, 2, 1].map((n) => {
    const count = reviews.filter((r) => r.rating === n).length;
    const pct = reviews.length ? Math.round((count / reviews.length) * 100) : 0;
    return `<li><span>${n} ★</span><span class="meter" aria-hidden="true"><span style="width:${pct}%"></span></span><span class="muted">${count}</span></li>`;
  }).join("");

  root.innerHTML = `
    <section class="lender panel">
      <span class="avatar avatar--large" aria-hidden="true">${esc(profile.name.charAt(0).toUpperCase())}</span>
      <div class="lender__main">
        <h1>${esc(profile.name)}</h1>
        <p>${stars(profile.rating, profile.reviews_count)}</p>
        <ul class="tiles tiles--inline">
          <li class="tile"><span class="tile__value">${profile.items_count}</span><span class="tile__label">items listed</span></li>
          <li class="tile"><span class="tile__value">${profile.completed_loans}</span><span class="tile__label">completed loans</span></li>
          <li class="tile"><span class="tile__value">${profile.reviews_count ? profile.rating.toFixed(1) : "–"}</span><span class="tile__label">average rating</span></li>
        </ul>
      </div>
      ${reviews.length ? `<ul class="breakdown" aria-label="Rating breakdown">${breakdown}</ul>` : ""}
    </section>
    <h2>${esc(profile.name.split(" ")[0])}'s items</h2>
    <div id="lender-items">${items.length ? `<div class="grid">${items.map((i) => itemCard(i, { showOwner: false })).join("")}</div>` : `<p class="muted">No items listed yet.</p>`}</div>
    <h2 class="section-gap">What borrowers say <span class="muted">(${plural(reviews.length, "review")})</span></h2>
    ${reviews.length ? `<ul class="reviews">${reviews.map((r) => `
      <li class="review">
        <p class="review__head"><span class="rating">${"★".repeat(r.rating)}<span class="rating__off">${"★".repeat(5 - r.rating)}</span></span>
        <strong>${esc(r.reviewer_name)}</strong> <a class="muted" href="#/items/${r.item_id}">view item</a></p>
        <p>${esc(r.comment)}</p>
        <p class="muted">Returned in ${esc(CONDITIONS[r.condition_on_return]).toLowerCase()} condition</p>
      </li>`).join("")}</ul>` : `<p class="muted">No reviews yet.</p>`}`;
  bindHearts(root.querySelector("#lender-items"));
}
