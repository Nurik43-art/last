import { api } from "../api.js";
import { navigate } from "../nav.js";
import { session } from "../session.js";
import { clearErrors, formData, showError, toast, withBusy } from "../ui.js";

function safeNext(query) {
  const next = query.get("next") || "/";
  // Only allow in-app paths, never an external URL.
  return next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

export function loginView(root, { query }) {
  root.innerHTML = `
    <section class="auth">
      <div class="auth__intro">
        <h1>Log in to borrow and lend</h1>
        <p>Use your university email. Browsing the catalog doesn't need an account.</p>
        <details class="demo">
          <summary>Demo accounts</summary>
          <p>If the demo data is loaded, you can use:</p>
          <ul>
            <li><button type="button" class="linklike" data-email="alikhan@uni.edu.kz" data-pass="StudentPass123!">alikhan@uni.edu.kz</button> student</li>
            <li><button type="button" class="linklike" data-email="dana@uni.edu.kz" data-pass="StudentPass123!">dana@uni.edu.kz</button> student</li>
            <li><button type="button" class="linklike" data-email="admin@uni.edu.kz" data-pass="AdminPass123!">admin@uni.edu.kz</button> admin</li>
          </ul>
        </details>
      </div>
      <form class="panel form" id="login-form" novalidate>
        <div class="field">
          <label for="login-email">Email</label>
          <input id="login-email" name="email" type="email" autocomplete="email" required>
        </div>
        <div class="field">
          <label for="login-password">Password</label>
          <input id="login-password" name="password" type="password" autocomplete="current-password" required>
        </div>
        <p class="form-error" role="alert" hidden></p>
        <button class="btn btn--primary btn--block" type="submit">Log in</button>
        <p class="form-foot">New here? <a href="#/register">Create an account</a></p>
      </form>
    </section>`;

  const form = root.querySelector("#login-form");
  root.querySelectorAll("[data-email]").forEach((btn) =>
    btn.addEventListener("click", () => {
      form.email.value = btn.dataset.email;
      form.password.value = btn.dataset.pass;
      form.password.focus();
    })
  );

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const { email, password } = formData(form);
    if (!email || !password) {
      showError(form, { message: "Enter your email and password." });
      return;
    }
    try {
      const user = await withBusy(form.querySelector("[type=submit]"), "Logging in…", () =>
        session.login(email, form.password.value)
      );
      toast(`Welcome back, ${user.name.split(" ")[0]}.`, "success");
      navigate(safeNext(query));
    } catch (error) {
      showError(form, error);
    }
  });
  form.email.focus();
}

export function registerView(root) {
  root.innerHTML = `
    <section class="auth">
      <div class="auth__intro">
        <h1>Create your account</h1>
        <p>List the textbooks and gear you're not using, and borrow what you need for the semester.</p>
        <p class="muted">Your student ID is 9 digits. Passwords need at least 8 characters.</p>
      </div>
      <form class="panel form" id="register-form" novalidate>
        <div class="field">
          <label for="reg-name">Full name</label>
          <input id="reg-name" name="name" autocomplete="name" minlength="2" maxlength="60" required>
        </div>
        <div class="field">
          <label for="reg-email">University email</label>
          <input id="reg-email" name="email" type="email" autocomplete="email" required>
        </div>
        <div class="field">
          <label for="reg-student">Student ID</label>
          <input id="reg-student" name="student_id" inputmode="numeric" pattern="\\d{9}" maxlength="9" required>
        </div>
        <div class="field">
          <label for="reg-password">Password</label>
          <input id="reg-password" name="password" type="password" autocomplete="new-password" minlength="8" maxlength="72" required>
        </div>
        <div class="field">
          <label for="reg-confirm">Repeat password</label>
          <input id="reg-confirm" name="confirm" type="password" autocomplete="new-password" required>
        </div>
        <p class="form-error" role="alert" hidden></p>
        <button class="btn btn--primary btn--block" type="submit">Create account</button>
        <p class="form-foot">Already registered? <a href="#/login">Log in</a></p>
      </form>
    </section>`;

  const form = root.querySelector("#register-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearErrors(form);
    const data = formData(form);
    const password = form.password.value;

    // Client-side checks mirror the API rules; the API still validates everything.
    const fields = {};
    if (data.name.length < 2) fields.name = "Enter your full name.";
    if (!/^\S+@\S+\.\S+$/.test(data.email)) fields.email = "Enter a valid email address.";
    if (!/^\d{9}$/.test(data.student_id)) fields.student_id = "Student ID must be exactly 9 digits.";
    if (password.length < 8) fields.password = "Use at least 8 characters.";
    if (password !== form.confirm.value) fields.confirm = "Passwords don't match.";
    if (Object.keys(fields).length) {
      showError(form, { message: "Check the highlighted fields.", fields });
      return;
    }

    try {
      await withBusy(form.querySelector("[type=submit]"), "Creating account…", async () => {
        await api.register({ name: data.name, email: data.email, student_id: data.student_id, password });
        await session.login(data.email, password);
      });
      toast("Account created. You're logged in.", "success");
      navigate("/");
    } catch (error) {
      if (error.status === 409) {
        const field = /student/i.test(error.message) ? "student_id" : "email";
        showError(form, { message: error.message, fields: { [field]: error.message } });
      } else {
        showError(form, error);
      }
    }
  });
  form.querySelector("[name=name]").focus();
}
