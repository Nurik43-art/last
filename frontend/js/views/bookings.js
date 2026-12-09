import { api } from "../api.js";
import { session } from "../session.js";
import {
  CONDITIONS, STATUSES, clearErrors, dueChip, errorBlock, esc, formData, formatDate, loadingBlock, options,
  showError, stamp, toast, withBusy,
} from "../ui.js";

// Which buttons a user sees mirrors the API's authorization rules:
// borrower (or admin) cancels a pending request; owner (or admin) approves,
// rejects and marks returned; only the borrower reviews a returned booking.
function actionsFor(b, user) {
  const isAdmin = user.role === "admin";
  const isOwner = b.item_owner_id === user.id;
  const isBorrower = b.borrower_id === user.id;
  const buttons = [];
  if (b.status === "pending" && (isOwner || isAdmin)) {
    buttons.push(`<button class="btn btn--primary btn--small" data-action="approved">Approve</button>`);
    buttons.push(`<button class="btn btn--ghost btn--small" data-action="rejected">Decline</button>`);
  }
  if (b.status === "pending" && (isBorrower || isAdmin)) {
    buttons.push(`<button class="btn btn--ghost btn--small" data-action="cancelled">Cancel request</button>`);
  }
  if (b.status === "approved" && (isOwner || isAdmin)) {
    buttons.push(`<button class="btn btn--primary btn--small" data-action="returned">Mark as returned</button>`);
  }
  if (b.status === "returned" && isBorrower && !b.has_review) {
    buttons.push(`<button class="btn btn--primary btn--small" data-review>Leave a review</button>`);
  }
  if (isOwner || isBorrower || isAdmin) {
    const n = b.messages_count || 0;
    buttons.push(`<a class="btn btn--ghost btn--small" href="#/bookings/${b.id}/chat">💬 Chat${n ? ` <span class="count">${n}</span>` : ""}</a>`);
  }
  return buttons.join("");
}

function bookingRow(b, user) {
  const isBorrower = b.borrower_id === user.id;
  const other = isBorrower ? `Lent by ${esc(b.item_owner_name)}` : `Requested by ${esc(b.borrower_name)}`;
  return `
    <li class="booking${b.is_overdue ? " booking--overdue" : ""}" data-id="${b.id}">
      <div class="booking__main">
        <a class="booking__title" href="#/items/${b.item_id}">${esc(b.item_title)}</a>
        <p class="booking__dates">${formatDate(b.start_date)} to ${formatDate(b.end_date)} ${dueChip(b)}</p>
        <p class="muted">${other}. “${esc(b.purpose)}”</p>
        ${b.status === "returned" && b.has_review ? `<p class="muted">Reviewed</p>` : ""}
      </div>
      <div class="booking__side">
        ${stamp(b.status)}
        <div class="actions">${actionsFor(b, user)}</div>
      </div>
      <div class="booking__review" hidden></div>
    </li>`;
}

function reviewForm(bookingId) {
  return `
    <form class="form review-form" novalidate>
      <fieldset class="field">
        <legend>Rating</legend>
        <div class="star-input">
          ${[5, 4, 3, 2, 1].map((n) => `<input type="radio" id="r${bookingId}-${n}" name="rating" value="${n}" ${n === 5 ? "checked" : ""}><label for="r${bookingId}-${n}" title="${n} of 5">★</label>`).join("")}
        </div>
      </fieldset>
      <div class="field">
        <label for="rc-${bookingId}">Comment</label>
        <textarea id="rc-${bookingId}" name="comment" rows="2" minlength="5" maxlength="400" required placeholder="How did the exchange go?"></textarea>
      </div>
      <div class="field">
        <label for="rcond-${bookingId}">Condition when you returned it</label>
        <select id="rcond-${bookingId}" name="condition_on_return">${options(CONDITIONS, "good")}</select>
      </div>
      <p class="form-error" role="alert" hidden></p>
      <div class="actions">
        <button class="btn btn--primary btn--small" type="submit">Publish review</button>
        <button class="btn btn--ghost btn--small" type="button" data-close>Cancel</button>
      </div>
    </form>`;
}

const SUCCESS = {
  approved: "Booking approved. The item is now marked as on loan.",
  rejected: "Request declined.",
  cancelled: "Request cancelled.",
  returned: "Marked as returned. The borrower can now leave a review.",
};

export async function bookingsView(root, ctx) {
  const user = session.user;
  const statusFilter = ctx.query.get("status") || "";
  root.innerHTML = `
    <header class="page-head">
      <h1>Bookings</h1>
      <label class="inline-field">Status
        <select id="status-filter"><option value="">All</option>${options(STATUSES, statusFilter)}</select>
      </label>
    </header>
    <div id="bookings">${loadingBlock("Loading bookings…")}</div>`;

  const box = root.querySelector("#bookings");
  root.querySelector("#status-filter").addEventListener("change", (e) => {
    location.hash = e.target.value ? `/bookings?status=${e.target.value}` : "/bookings";
  });

  async function load() {
    let bookings;
    try {
      bookings = await api.listBookings({ status_filter: statusFilter });
    } catch (error) {
      if (ctx.isCurrent()) box.innerHTML = errorBlock(error, "#/bookings");
      return;
    }
    if (!ctx.isCurrent()) return;
    // Overdue loans first, then newest requests.
    bookings.sort((a, b) => (b.is_overdue - a.is_overdue) || (b.id - a.id));
    const overdue = bookings.filter((b) => b.is_overdue && (b.borrower_id === user.id || b.item_owner_id === user.id));
    const borrowing = bookings.filter((b) => b.borrower_id === user.id);
    const lending = bookings.filter((b) => b.item_owner_id === user.id);
    const others = bookings.filter((b) => b.borrower_id !== user.id && b.item_owner_id !== user.id);

    const section = (title, list, empty) => `
      <section class="booking-group">
        <h2>${title} <span class="count">${list.length}</span></h2>
        ${list.length ? `<ul class="bookings">${list.map((b) => bookingRow(b, user)).join("")}</ul>` : `<p class="muted">${empty}</p>`}
      </section>`;

    const alert = overdue.length
      ? `<div class="alert" role="alert"><strong>⚠ ${overdue.length === 1 ? "A loan is" : `${overdue.length} loans are`} overdue.</strong> ${overdue.map((b) => esc(b.item_title)).join(", ")}. Agree on a return in the chat.</div>`
      : "";
    box.innerHTML = alert +
      section("Requests for my items", lending, "No one has asked to borrow your items yet.") +
      section("Things I'm borrowing", borrowing, `Nothing here. <a href="#/">Browse the catalog</a> to find something.`) +
      (user.role === "admin" ? section("Other students' bookings", others, "No other bookings.") : "");
  }

  box.addEventListener("click", async (event) => {
    const row = event.target.closest(".booking");
    if (!row) return;
    const id = Number(row.dataset.id);
    const actionBtn = event.target.closest("[data-action]");
    if (actionBtn) {
      const status = actionBtn.dataset.action;
      if (status === "cancelled" && !confirm("Cancel this booking request?")) return;
      try {
        await withBusy(actionBtn, "Saving…", () => api.setBookingStatus(id, status));
        toast(SUCCESS[status], "success");
        await load();
      } catch (error) {
        toast(error.message, "error");
        await load(); // someone else may have changed it; show the real state
      }
      return;
    }
    if (event.target.closest("[data-review]")) {
      const holder = row.querySelector(".booking__review");
      holder.innerHTML = reviewForm(id);
      holder.hidden = false;
      const form = holder.querySelector("form");
      form.comment.focus();
      form.querySelector("[data-close]").addEventListener("click", () => { holder.hidden = true; holder.innerHTML = ""; });
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        clearErrors(form);
        const data = formData(form);
        if (data.comment.length < 5) return showError(form, { message: "Write at least 5 characters.", fields: { comment: "Write at least 5 characters." } });
        try {
          await withBusy(form.querySelector("[type=submit]"), "Publishing…", () =>
            api.createReview({ booking_id: id, rating: Number(data.rating), comment: data.comment, condition_on_return: data.condition_on_return })
          );
          toast("Review published.", "success");
          await load();
        } catch (error) {
          showError(form, error);
        }
      });
    }
  });

  await load();
}
