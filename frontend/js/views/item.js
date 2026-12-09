import { api } from "../api.js";
import { mountCalendar, rangeIsFree } from "../calendar.js";
import { bindHearts, heartButton, loadFavorites } from "../favorites.js";
import { navigate } from "../nav.js";
import { session } from "../session.js";
import {
  CATEGORIES, CONDITIONS, addDays, clearErrors, errorBlock, esc, formData, formatDate, formatKzt,
  isoDate, loadingBlock, options, showError, stars, toast, withBusy,
} from "../ui.js";
import { itemCover } from "./catalog.js";

const MAX_PHOTO_SIDE = 1200;

// Shrink the photo in the browser before upload: a 6 MB phone picture becomes ~150 KB JPEG,
// which keeps the database small and the catalog fast.
export function resizeImage(file) {
  return new Promise((resolve, reject) => {
    if (!/^image\/(jpeg|png|webp)$/.test(file.type)) {
      reject(new Error("Choose a JPEG, PNG or WebP photo."));
      return;
    }
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      const scale = Math.min(1, MAX_PHOTO_SIDE / Math.max(img.width, img.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(img.width * scale);
      canvas.height = Math.round(img.height * scale);
      const g = canvas.getContext("2d");
      g.fillStyle = "#fff"; // transparent PNGs get a white background in JPEG
      g.fillRect(0, 0, canvas.width, canvas.height);
      g.drawImage(img, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL("image/jpeg", 0.82));
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error("This file can't be read as an image.")); };
    img.src = url;
  });
}

const MAX_DAYS = 14;

function reviewList(reviews) {
  if (!reviews.length) return `<p class="muted">No reviews yet. Reviews appear after a borrower returns the item.</p>`;
  return `<ul class="reviews">${reviews.map((r) => `
    <li class="review">
      <p class="review__head"><span class="rating">${"★".repeat(r.rating)}<span class="rating__off">${"★".repeat(5 - r.rating)}</span></span>
      <strong>${esc(r.reviewer_name)}</strong></p>
      <p>${esc(r.comment)}</p>
      <p class="muted">Returned in ${esc(CONDITIONS[r.condition_on_return]).toLowerCase()} condition</p>
    </li>`).join("")}</ul>`;
}

function bookingPanel(item, user) {
  if (!user) {
    return `<div class="panel"><h2>Borrow this item</h2><p>Log in to send a booking request to ${esc(item.owner_name)}.</p>
      <div id="calendar"></div>
      <a class="btn btn--primary" href="#/login?next=${encodeURIComponent(`/items/${item.id}`)}">Log in to borrow</a></div>`;
  }
  if (user.id === item.owner_id) {
    return `<div class="panel"><h2>This is your listing</h2><p>Booking requests for it appear on your bookings page, where you approve or decline them.</p>
      <div id="calendar"></div>
      <a class="btn btn--ghost" href="#/bookings">Open bookings</a></div>`;
  }
  if (!item.is_available) {
    return `<div class="panel"><h2>Borrow this item</h2><p>It's on loan right now. Check back after it's returned.</p><div id="calendar"></div></div>`;
  }
  const today = isoDate(new Date());
  return `
    <form class="panel form" id="booking-form" novalidate>
      <h2>Borrow this item</h2>
      <p class="muted">Up to ${MAX_DAYS} days. ${esc(item.owner_name)} approves or declines your request.</p>
      <div id="calendar"></div>
      <div class="field-row">
        <div class="field">
          <label for="b-start">From</label>
          <input id="b-start" name="start_date" type="date" min="${today}" value="${today}" required>
        </div>
        <div class="field">
          <label for="b-end">Until</label>
          <input id="b-end" name="end_date" type="date" min="${today}" max="${addDays(today, MAX_DAYS)}" value="${addDays(today, 3)}" required>
        </div>
      </div>
      <div class="field">
        <label for="b-purpose">What do you need it for?</label>
        <textarea id="b-purpose" name="purpose" rows="2" minlength="5" maxlength="250" placeholder="For example: Calculus II final exam" required></textarea>
      </div>
      <p class="form-error" role="alert" hidden></p>
      <button class="btn btn--primary" type="submit">Request booking</button>
    </form>`;
}

export async function itemView(root, ctx) {
  const id = Number(ctx.params[0]);
  root.innerHTML = loadingBlock("Loading item…");
  let item;
  let reviews;
  let busy;
  try {
    [item, reviews, busy] = await Promise.all([api.getItem(id), api.itemReviews(id), api.itemAvailability(id), loadFavorites()]);
  } catch (error) {
    if (ctx.isCurrent()) root.innerHTML = errorBlock(error, "#/");
    return;
  }
  if (!ctx.isCurrent()) return;

  const user = session.user;
  const canManage = user && (user.id === item.owner_id || user.role === "admin");

  root.innerHTML = `
    <p class="crumbs"><a href="#/">Catalog</a> / ${esc(CATEGORIES[item.category])}</p>
    <div class="detail">
      <article class="detail__main cat--${esc(item.category)}">
        <div class="detail__media">
          ${itemCover(item, "detail__cover")}
          ${heartButton(item)}
        </div>
        ${canManage ? `
          <div class="photo-tools">
            <label class="btn btn--ghost btn--small" for="photo-input">${item.image_url ? "Change photo" : "Add a photo"}</label>
            <input id="photo-input" type="file" accept="image/jpeg,image/png,image/webp" class="sr-only">
            ${item.image_url ? `<button type="button" class="btn btn--danger btn--small" id="photo-remove">Remove photo</button>` : ""}
            <span class="muted" id="photo-status" aria-live="polite"></span>
          </div>` : ""}
        <div class="detail__tag"><span class="item-card__spine" aria-hidden="true"></span>${esc(CATEGORIES[item.category])}${item.favorites_count ? `<span class="muted detail__saves">♥ saved by ${item.favorites_count}</span>` : ""}</div>
        <h1>${esc(item.title)}</h1>
        <p class="detail__desc">${esc(item.description)}</p>
        <dl class="facts">
          <div><dt>Condition</dt><dd>${esc(CONDITIONS[item.condition])}</dd></div>
          <div><dt>Deposit</dt><dd>${esc(formatKzt(item.deposit_kzt))}</dd></div>
          <div><dt>Status</dt><dd>${item.is_available ? "Available" : "On loan"}</dd></div>
          <div><dt>Lender</dt><dd><a href="#/users/${item.owner_id}">${esc(item.owner_name)}</a><span class="dd-sub">${stars(item.owner_rating, item.owner_reviews_count)}</span></dd></div>
        </dl>
        ${canManage ? `
          <div class="actions">
            <a class="btn btn--ghost" href="#/items/${item.id}/edit">Edit listing</a>
            <button class="btn btn--danger" type="button" id="delete-item">Delete listing</button>
          </div>` : ""}
        <h2>Reviews</h2>
        ${reviewList(reviews)}
      </article>
      <aside class="detail__side">${bookingPanel(item, user)}</aside>
    </div>`;

  bindHearts(root.querySelector(".detail__media"));

  const photoInput = root.querySelector("#photo-input");
  photoInput?.addEventListener("change", async () => {
    const file = photoInput.files[0];
    if (!file) return;
    const status = root.querySelector("#photo-status");
    try {
      status.textContent = "Compressing…";
      const dataUrl = await resizeImage(file);
      status.textContent = `Uploading ${Math.round((dataUrl.length * 0.75) / 1024)} KB…`;
      await api.uploadItemImage(item.id, dataUrl);
      toast("Photo updated.", "success");
      if (ctx.isCurrent()) itemView(root, ctx);
    } catch (error) {
      status.textContent = "";
      toast(error.message, "error");
    }
  });
  root.querySelector("#photo-remove")?.addEventListener("click", async (event) => {
    if (!confirm("Remove the photo?")) return;
    try {
      await withBusy(event.currentTarget, "Removing…", () => api.deleteItemImage(item.id));
      toast("Photo removed.", "success");
      if (ctx.isCurrent()) itemView(root, ctx);
    } catch (error) {
      toast(error.message, "error");
    }
  });

  const form = root.querySelector("#booking-form");
  const calendarHost = root.querySelector("#calendar");
  let calendar = null;
  if (calendarHost) {
    calendar = mountCalendar(calendarHost, busy, {
      interactive: Boolean(form),
      maxDays: MAX_DAYS,
      onSelect(start, end) {
        form.start_date.value = start;
        form.end_date.min = start;
        form.end_date.max = addDays(start, MAX_DAYS);
        form.end_date.value = end;
      },
      onInvalid: (message) => toast(message, "error"),
    });
  }

  root.querySelector("#delete-item")?.addEventListener("click", async (event) => {
    if (!confirm(`Delete "${item.title}"? This can't be undone.`)) return;
    try {
      await withBusy(event.currentTarget, "Deleting…", () => api.deleteItem(item.id));
      toast("Listing deleted.", "success");
      navigate("/my-items");
    } catch (error) {
      // 409: the item has booking history, so it must stay for the records.
      toast(error.status === 409 ? `${error.message}. Mark it unavailable instead.` : error.message, "error");
    }
  });

  if (form) {
    // Pre-fill with the first free 3-day window so the default request doesn't conflict.
    let start = isoDate(new Date());
    for (let i = 0; i < 120 && !rangeIsFree(calendar.busy, start, addDays(start, 3)); i += 1) start = addDays(start, 1);
    form.start_date.value = start;
    form.end_date.min = start;
    form.end_date.max = addDays(start, MAX_DAYS);
    form.end_date.value = addDays(start, 3);
    calendar.setRange(start, addDays(start, 3));
    form.end_date.addEventListener("change", () => calendar.setRange(form.start_date.value, form.end_date.value));
    form.start_date.addEventListener("change", () => {
      const start = form.start_date.value;
      if (!start) return;
      form.end_date.min = start;
      form.end_date.max = addDays(start, MAX_DAYS);
      if (form.end_date.value < start || form.end_date.value > form.end_date.max) form.end_date.value = addDays(start, 3);
      calendar.setRange(start, form.end_date.value);
    });
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      clearErrors(form);
      const data = formData(form);
      const fields = {};
      const today = isoDate(new Date());
      if (!data.start_date || data.start_date < today) fields.start_date = "Pick today or a later date.";
      if (!data.end_date || data.end_date < data.start_date) fields.end_date = "The end date must be on or after the start date.";
      else if (data.end_date > addDays(data.start_date, MAX_DAYS)) fields.end_date = `Bookings can last up to ${MAX_DAYS} days.`;
      if (data.purpose.length < 5) fields.purpose = "Write at least 5 characters.";
      if (!fields.start_date && !fields.end_date && !rangeIsFree(calendar.busy, data.start_date, data.end_date)) {
        fields.end_date = "These dates overlap with another booking. Pick free days in the calendar.";
      }
      if (Object.keys(fields).length) return showError(form, { message: "Check the highlighted fields.", fields });
      try {
        await withBusy(form.querySelector("[type=submit]"), "Sending…", () =>
          api.createBooking({ item_id: item.id, ...data })
        );
        toast(`Request sent to ${item.owner_name}.`, "success");
        navigate("/bookings");
      } catch (error) {
        showError(form, error);
      }
    });
  }
}

export async function itemFormView(root, ctx) {
  const editingId = ctx.params[0] ? Number(ctx.params[0]) : null;
  let item = { title: "", description: "", category: "textbooks", condition: "good", deposit_kzt: 0, is_available: true };
  if (editingId) {
    root.innerHTML = loadingBlock();
    try {
      item = await api.getItem(editingId);
    } catch (error) {
      if (ctx.isCurrent()) root.innerHTML = errorBlock(error, "#/my-items");
      return;
    }
    if (!ctx.isCurrent()) return;
    const user = session.user;
    if (user.id !== item.owner_id && user.role !== "admin") {
      root.innerHTML = `<section class="empty"><h1>Not your listing</h1><p>Only the owner or an admin can edit it.</p></section>`;
      return;
    }
  }

  root.innerHTML = `
    <header class="page-head"><h1>${editingId ? "Edit listing" : "List an item"}</h1></header>
    <form class="panel form form--wide" id="item-form" novalidate>
      <div class="field">
        <label for="i-title">Title</label>
        <input id="i-title" name="title" minlength="3" maxlength="100" required value="${esc(item.title)}" placeholder="Casio FX-991EX calculator">
      </div>
      <div class="field">
        <label for="i-desc">Description</label>
        <textarea id="i-desc" name="description" rows="4" minlength="10" maxlength="500" required placeholder="Edition, what's included, any wear">${esc(item.description)}</textarea>
      </div>
      <div class="field-row">
        <div class="field">
          <label for="i-cat">Category</label>
          <select id="i-cat" name="category">${options(CATEGORIES, item.category)}</select>
        </div>
        <div class="field">
          <label for="i-cond">Condition</label>
          <select id="i-cond" name="condition">${options(CONDITIONS, item.condition)}</select>
        </div>
        <div class="field">
          <label for="i-dep">Deposit, ₸</label>
          <input id="i-dep" name="deposit_kzt" type="number" min="0" max="100000" step="500" value="${Number(item.deposit_kzt)}">
        </div>
      </div>
      <div class="field">
        <label for="i-photo">Photo <span class="muted">(optional, JPEG/PNG/WebP)</span></label>
        <div class="photo-pick">
          <span class="photo-pick__preview" id="photo-preview">${item.image_url ? itemCover(item, "photo-pick__img") : ""}</span>
          <input id="i-photo" name="photo" type="file" accept="image/jpeg,image/png,image/webp">
        </div>
      </div>
      ${editingId ? `<label class="check"><input type="checkbox" name="is_available" ${item.is_available ? "checked" : ""}> Available to borrow</label>` : ""}
      <p class="form-error" role="alert" hidden></p>
      <div class="actions">
        <button class="btn btn--primary" type="submit">${editingId ? "Save changes" : "Publish listing"}</button>
        <a class="btn btn--ghost" href="${editingId ? `#/items/${editingId}` : "#/my-items"}">Cancel</a>
      </div>
    </form>`;

  const form = root.querySelector("#item-form");
  let photo = null;
  form.photo.addEventListener("change", async () => {
    photo = null;
    const file = form.photo.files[0];
    if (!file) return;
    try {
      photo = await resizeImage(file);
      root.querySelector("#photo-preview").innerHTML = `<span class="photo-pick__img"><img src="${photo}" alt="Preview of the selected photo"></span>`;
    } catch (error) {
      form.photo.value = "";
      showError(form, { message: error.message, fields: { photo: error.message } });
    }
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const data = formData(form);
    const payload = {
      title: data.title,
      description: data.description,
      category: data.category,
      condition: data.condition,
      deposit_kzt: data.deposit_kzt === "" ? 0 : Number(data.deposit_kzt),
    };
    if (editingId) payload.is_available = form.is_available.checked;

    const fields = {};
    if (payload.title.length < 3) fields.title = "Use at least 3 characters.";
    if (payload.description.length < 10) fields.description = "Use at least 10 characters.";
    if (!(payload.deposit_kzt >= 0 && payload.deposit_kzt <= 100000)) fields.deposit_kzt = "Enter an amount from 0 to 100 000 ₸.";
    if (Object.keys(fields).length) return showError(form, { message: "Check the highlighted fields.", fields });

    try {
      const saved = await withBusy(form.querySelector("[type=submit]"), "Saving…", async () => {
        const result = await (editingId ? api.updateItem(editingId, payload) : api.createItem(payload));
        if (!result || !result.id) return null; // server answered without a body: nothing to attach a photo to
        if (photo) {
          try {
            await api.uploadItemImage(result.id, photo);
          } catch (error) {
            toast(`Saved, but the photo failed: ${error.message}`, "error");
          }
        }
        return result;
      });
      toast(editingId ? "Changes saved." : "Listing published.", "success");
      // Fall back to "My items" if the server's reply had no item in it.
      navigate(saved && saved.id ? `/items/${saved.id}` : editingId ? `/items/${editingId}` : "/my-items");
    } catch (error) {
      showError(form, error);
    }
  });
}
