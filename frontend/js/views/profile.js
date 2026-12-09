import { api } from "../api.js";
import { session } from "../session.js";
import { clearErrors, esc, formData, showError, stars, toast, withBusy } from "../ui.js";

export async function profileView(root) {
  const user = (await session.refresh()) || session.user;
  if (!user) return;
  const st = await api.myStats().catch(() => null);

  root.innerHTML = `
    <header class="page-head"><h1>Your profile</h1><a class="btn btn--ghost" href="#/users/${user.id}">See your public page</a></header>
    ${st ? `
    ${st.overdue ? `<div class="alert" role="alert"><strong>⚠ You have ${st.overdue} overdue loan${st.overdue === 1 ? "" : "s"}.</strong> <a href="#/bookings">Return ${st.overdue === 1 ? "it" : "them"}</a> to keep your good name.</div>` : ""}
    <ul class="tiles">
      <li class="tile"><span class="tile__value">${st.items_listed}</span><span class="tile__label">items listed</span></li>
      <li class="tile"><span class="tile__value">${st.times_lent}</span><span class="tile__label">times lent</span></li>
      <li class="tile"><span class="tile__value">${st.times_borrowed}</span><span class="tile__label">times borrowed</span></li>
      <li class="tile"><span class="tile__value">${st.active_loans}</span><span class="tile__label">on loan to you now</span></li>
      <li class="tile"><a class="tile__link" href="#/bookings?status=pending"><span class="tile__value">${st.pending_requests}</span><span class="tile__label">requests to answer</span></a></li>
      <li class="tile"><a class="tile__link" href="#/favorites"><span class="tile__value">${st.favorites}</span><span class="tile__label">saved items</span></a></li>
    </ul>` : ""}
    <div class="profile">
      <section class="panel profile__card">
        <span class="avatar avatar--large" aria-hidden="true">${esc(user.name.charAt(0).toUpperCase())}</span>
        <h2>${esc(user.name)}</h2>
        <p>${esc(user.email)}</p>
        <dl class="facts">
          <div><dt>Student ID</dt><dd>${esc(user.student_id)}</dd></div>
          <div><dt>Role</dt><dd>${user.role === "admin" ? "Administrator" : "Student"}</dd></div>
          <div><dt>Lender rating</dt><dd>${stars(user.rating, user.reviews_count)}</dd></div>
        </dl>
      </section>
      <form class="panel form" id="profile-form" novalidate>
        <h2>Edit details</h2>
        <div class="field">
          <label for="p-name">Full name</label>
          <input id="p-name" name="name" minlength="2" maxlength="60" value="${esc(user.name)}" required>
        </div>
        <div class="field">
          <label for="p-email">Email</label>
          <input id="p-email" name="email" type="email" value="${esc(user.email)}" required>
        </div>
        <div class="field">
          <label for="p-pass">New password</label>
          <input id="p-pass" name="password" type="password" autocomplete="new-password" minlength="8" maxlength="72" placeholder="Leave empty to keep the current one">
        </div>
        <p class="form-error" role="alert" hidden></p>
        <button class="btn btn--primary" type="submit">Save changes</button>
      </form>
    </div>`;

  const form = root.querySelector("#profile-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const data = formData(form);
    const payload = {};
    if (data.name !== user.name) payload.name = data.name;
    if (data.email.toLowerCase() !== user.email) payload.email = data.email;
    if (form.password.value) payload.password = form.password.value;
    if (!Object.keys(payload).length) {
      toast("Nothing to save.");
      return;
    }
    if (payload.password && payload.password.length < 8) {
      showError(form, { message: "Use at least 8 characters.", fields: { password: "Use at least 8 characters." } });
      return;
    }
    try {
      const updated = await withBusy(form.querySelector("[type=submit]"), "Saving…", () => api.updateUser(user.id, payload));
      session.setUser(updated);
      toast("Changes saved.", "success");
      profileView(root);
    } catch (error) {
      showError(form, error);
    }
  });
}
