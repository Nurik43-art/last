import { api } from "../api.js";
import { session } from "../session.js";
import { clearErrors, errorBlock, esc, formData, loadingBlock, showError, toast, withBusy } from "../ui.js";

// Admin-only page. The API also rejects these calls with 403 for normal users,
// so hiding the page in the UI is a convenience, not the security boundary.
export async function adminView(root, ctx) {
  const me = session.user;
  root.innerHTML = `
    <header class="page-head"><h1>Users</h1></header>
    <details class="panel admin-create">
      <summary>Add a user</summary>
      <form class="form" id="create-user" novalidate>
        <div class="field-row">
          <div class="field"><label for="u-name">Full name</label><input id="u-name" name="name" required></div>
          <div class="field"><label for="u-email">Email</label><input id="u-email" name="email" type="email" required></div>
        </div>
        <div class="field-row">
          <div class="field"><label for="u-sid">Student ID</label><input id="u-sid" name="student_id" inputmode="numeric" maxlength="9" required></div>
          <div class="field"><label for="u-pass">Password</label><input id="u-pass" name="password" type="password" autocomplete="new-password" required></div>
          <div class="field"><label for="u-role">Role</label><select id="u-role" name="role"><option value="user">Student</option><option value="admin">Administrator</option></select></div>
        </div>
        <p class="form-error" role="alert" hidden></p>
        <button class="btn btn--primary" type="submit">Add user</button>
      </form>
    </details>
    <div id="users">${loadingBlock("Loading users…")}</div>`;

  const box = root.querySelector("#users");

  async function load() {
    let users;
    try {
      users = await api.listUsers();
    } catch (error) {
      if (ctx.isCurrent()) box.innerHTML = errorBlock(error, "#/admin");
      return;
    }
    if (!ctx.isCurrent()) return;
    box.innerHTML = `
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th scope="col">Name</th><th scope="col">Email</th><th scope="col">Student ID</th><th scope="col">Role</th><th scope="col">Account</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead>
          <tbody>
            ${users.map((u) => {
              const self = u.id === me.id;
              return `
              <tr data-id="${u.id}" class="${u.is_active ? "" : "is-inactive"}">
                <td>${esc(u.name)}${self ? ' <span class="muted">(you)</span>' : ""}</td>
                <td>${esc(u.email)}</td>
                <td>${esc(u.student_id)}</td>
                <td><select data-field="role" aria-label="Role of ${esc(u.name)}" ${self ? "disabled" : ""}>
                  <option value="user" ${u.role === "user" ? "selected" : ""}>Student</option>
                  <option value="admin" ${u.role === "admin" ? "selected" : ""}>Administrator</option>
                </select></td>
                <td><label class="check"><input type="checkbox" data-field="is_active" ${u.is_active ? "checked" : ""} ${self ? "disabled" : ""}> Active</label></td>
                <td>${self ? "" : `<button class="btn btn--danger btn--small" data-delete>Delete</button>`}</td>
              </tr>`;
            }).join("")}
          </tbody>
        </table>
      </div>`;
  }

  box.addEventListener("change", async (event) => {
    const field = event.target.dataset.field;
    if (!field) return;
    const id = Number(event.target.closest("tr").dataset.id);
    const value = field === "is_active" ? event.target.checked : event.target.value;
    event.target.disabled = true;
    try {
      await api.updateUser(id, { [field]: value });
      toast(field === "role" ? "Role updated." : value ? "Account activated." : "Account deactivated.", "success");
    } catch (error) {
      toast(error.message, "error");
    }
    await load();
  });

  box.addEventListener("click", async (event) => {
    const btn = event.target.closest("[data-delete]");
    if (!btn) return;
    const row = btn.closest("tr");
    if (!confirm("Delete this user? This can't be undone.")) return;
    try {
      await withBusy(btn, "Deleting…", () => api.deleteUser(Number(row.dataset.id)));
      toast("User deleted.", "success");
      await load();
    } catch (error) {
      // 409: the user owns items or bookings; deactivate the account instead.
      toast(error.status === 409 ? `${error.message}. Deactivate the account instead.` : error.message, "error");
    }
  });

  const form = root.querySelector("#create-user");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const data = formData(form);
    try {
      await withBusy(form.querySelector("[type=submit]"), "Adding…", () =>
        api.createUser({ ...data, password: form.password.value, is_active: true })
      );
      toast("User added.", "success");
      form.reset();
      await load();
    } catch (error) {
      showError(form, error);
    }
  });

  await load();
}
