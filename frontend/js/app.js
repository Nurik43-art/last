// Hash-based router (#/items/3) so the site works on any static host without
// server rewrites. Routes marked auth/admin are guarded on the client; the API
// enforces the same rules on the server with JWT + roles.
import { API_BASE } from "./api.js";
import { navigate } from "./nav.js";
import { session } from "./session.js";
import { mountBell } from "./notifications.js";
import { applyTheme, toggleTheme } from "./theme.js";
import { esc, toast } from "./ui.js";
import { loginView, registerView } from "./views/auth.js";
import { catalogView, favoritesView, myItemsView } from "./views/catalog.js";
import { chatView } from "./views/chat.js";
import { dashboardView } from "./views/dashboard.js";
import { userView } from "./views/user.js";
import { itemFormView, itemView } from "./views/item.js";
import { bookingsView } from "./views/bookings.js";
import { profileView } from "./views/profile.js";
import { adminView } from "./views/admin.js";

const routes = [
  { pattern: /^\/$/, view: catalogView },
  { pattern: /^\/login$/, view: loginView, guest: true },
  { pattern: /^\/register$/, view: registerView, guest: true },
  { pattern: /^\/items\/new$/, view: itemFormView, auth: true },
  { pattern: /^\/items\/(\d+)$/, view: itemView },
  { pattern: /^\/items\/(\d+)\/edit$/, view: itemFormView, auth: true },
  { pattern: /^\/my-items$/, view: myItemsView, auth: true },
  { pattern: /^\/bookings$/, view: bookingsView, auth: true },
  { pattern: /^\/bookings\/(\d+)\/chat$/, view: chatView, auth: true },
  { pattern: /^\/favorites$/, view: favoritesView, auth: true },
  { pattern: /^\/users\/(\d+)$/, view: userView },
  { pattern: /^\/dashboard$/, view: dashboardView, admin: true },
  { pattern: /^\/profile$/, view: profileView, auth: true },
  { pattern: /^\/admin$/, view: adminView, admin: true },
];

const main = document.getElementById("view");
let renderCount = 0;

function currentPath() {
  const raw = location.hash.replace(/^#/, "") || "/";
  const [path, queryString = ""] = raw.split("?");
  return { path, query: new URLSearchParams(queryString) };
}

function renderNav() {
  const user = session.user;
  const { path } = currentPath();
  const link = (href, label) =>
    `<a href="#${href}"${path === href ? ' aria-current="page"' : ""}>${label}</a>`;
  const links = [link("/", "Browse")];
  if (user) {
    links.push(link("/my-items", "My items"), link("/bookings", "Bookings"), link("/favorites", "Saved"));
    if (user.role === "admin") links.push(link("/dashboard", "Dashboard"), link("/admin", "Users"));
  }
  document.getElementById("nav-links").innerHTML = links.join("");
  const themeBtn = `<button type="button" class="theme-btn" id="theme-btn"></button>`;
  document.getElementById("nav-user").innerHTML = themeBtn + (user
    ? `<a class="nav-profile" href="#/profile"${path === "/profile" ? ' aria-current="page"' : ""}>
         <span class="avatar" aria-hidden="true">${esc(user.name.charAt(0).toUpperCase())}</span>
         <span class="nav-profile__name">${esc(user.name.split(" ")[0])}</span>
       </a>
       <button type="button" class="btn btn--ghost btn--small" id="logout-btn">Log out</button>`
    : `<a class="btn btn--ghost btn--small" href="#/login">Log in</a>
       <a class="btn btn--primary btn--small" href="#/register">Sign up</a>`);
  applyTheme();
  document.getElementById("theme-btn").addEventListener("click", toggleTheme);
  mountBell(document.getElementById("nav-user"));
  document.getElementById("logout-btn")?.addEventListener("click", () => {
    session.logout();
    toast("You're logged out.");
    navigate("/");
  });
}

async function render() {
  const { path, query } = currentPath();
  const match = routes.map((r) => ({ r, m: path.match(r.pattern) })).find((x) => x.m);
  renderNav();
  const id = ++renderCount;
  const ctx = { params: match ? match.m.slice(1) : [], query, isCurrent: () => id === renderCount };

  if (!match) {
    main.innerHTML = `<section class="empty"><h1>Page not found</h1><p><a href="#/">Go to the catalog</a></p></section>`;
    return;
  }
  const route = match.r;
  if ((route.auth || route.admin) && !session.user) {
    toast("Log in to open that page.");
    navigate(`/login?next=${encodeURIComponent(path)}`);
    return;
  }
  if (route.admin && !session.isAdmin) {
    main.innerHTML = `<section class="empty"><h1>Admins only</h1><p>Your account doesn't have access to this page.</p></section>`;
    return;
  }
  if (route.guest && session.user) {
    navigate("/");
    return;
  }

  main.setAttribute("aria-busy", "true");
  try {
    await route.view(main, ctx);
  } catch (error) {
    console.error(error);
    if (ctx.isCurrent()) {
      main.innerHTML = `<section class="empty empty--error"><h1>Something went wrong</h1><p>${esc(error.message)}</p></section>`;
    }
  } finally {
    if (ctx.isCurrent()) {
      main.removeAttribute("aria-busy");
      window.scrollTo({ top: 0 });
      main.focus({ preventScroll: true });
    }
  }
}

// ---- global events ----
window.addEventListener("hashchange", render);
// A new notification may mean a booking changed: refresh the bookings list if it is open.
window.addEventListener("notifications:new", () => {
  if (currentPath().path === "/bookings") render();
});
window.addEventListener("auth:expired", () => {
  session.logout();
  toast("Your session has ended. Log in again.", "error");
  const { path } = currentPath();
  if (path !== "/login") navigate(`/login?next=${encodeURIComponent(path)}`);
});
let slowShown = false;
window.addEventListener("api:slow", () => {
  if (slowShown) return;
  slowShown = true;
  toast("The server is waking up. This can take up to a minute on free hosting.");
});
session.onChange(renderNav);

document.getElementById("api-base").textContent = API_BASE;
document.getElementById("docs-link").href = `${API_BASE}/docs`;
render();
// Re-validate the stored token in the background (e.g. role or active status changed).
session.refresh().then(() => renderNav());
