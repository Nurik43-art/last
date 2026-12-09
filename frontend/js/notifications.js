// The bell in the top bar: unread badge polled every 30 s, dropdown with the latest events.
import { api } from "./api.js";
import { navigate } from "./nav.js";
import { session } from "./session.js";
import { esc, timeAgo } from "./ui.js";

const POLL_MS = 30000;
const ICON = { booking_requested: "📥", booking_approved: "✅", booking_rejected: "✖", booking_cancelled: "↩",
  booking_returned: "📦", review_received: "★", new_message: "💬" };
let timer = null;
let lastUnread = 0;

function close() {
  const panel = document.getElementById("bell-panel");
  if (!panel || panel.hidden) return false;
  panel.hidden = true;
  document.getElementById("bell-btn")?.setAttribute("aria-expanded", "false");
  return true;
}
// Registered once (the bell itself is re-rendered with the nav).
document.addEventListener("click", close);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && close()) document.getElementById("bell-btn")?.focus();
});

function bellMarkup() {
  return `
    <div class="bell">
      <button type="button" class="bell__btn" id="bell-btn" aria-haspopup="true" aria-expanded="false" aria-controls="bell-panel">
        <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/></svg>
        <span class="sr-only">Notifications</span>
        <span class="bell__badge" id="bell-badge" hidden></span>
      </button>
      <div class="bell__panel" id="bell-panel" hidden>
        <div class="bell__head"><strong>Notifications</strong><button type="button" class="linklike" id="bell-read-all">Mark all as read</button></div>
        <ul class="bell__list" id="bell-list"></ul>
      </div>
    </div>`;
}

function setBadge(n) {
  const badge = document.getElementById("bell-badge");
  if (!badge) return;
  badge.hidden = n === 0;
  badge.textContent = n > 9 ? "9+" : String(n);
  document.getElementById("bell-btn")?.setAttribute("aria-label", `Notifications, ${n} unread`);
  document.title = (n ? `(${n}) ` : "") + document.title.replace(/^\(\d+\+?\) /, "");
}

async function poll() {
  if (!session.user || document.hidden) return;
  try {
    const { unread } = await api.unreadCount();
    if (unread > lastUnread) window.dispatchEvent(new CustomEvent("notifications:new"));
    lastUnread = unread;
    setBadge(unread);
  } catch (_) { /* offline or logged out: try again next tick */ }
}

async function openPanel() {
  const list = document.getElementById("bell-list");
  list.innerHTML = `<li class="bell__empty">Loading…</li>`;
  try {
    const items = await api.notifications();
    list.innerHTML = items.length
      ? items.map((n) => `
          <li><a href="#${esc(n.link || "/bookings")}" data-note="${n.id}" class="bell__item${n.is_read ? "" : " is-unread"}">
            <span class="bell__icon" aria-hidden="true">${ICON[n.kind] || "•"}</span>
            <span><span class="bell__msg">${esc(n.message)}</span><time class="muted" datetime="${esc(n.created_at)}">${timeAgo(n.created_at)}</time></span>
          </a></li>`).join("")
      : `<li class="bell__empty">You're all caught up.</li>`;
  } catch (error) {
    list.innerHTML = `<li class="bell__empty">${esc(error.message)}</li>`;
  }
}

export function mountBell(host) {
  if (!session.user) {
    clearInterval(timer);
    timer = null;
    lastUnread = 0;
    document.title = document.title.replace(/^\(\d+\+?\) /, "");
    return;
  }
  host.insertAdjacentHTML("afterbegin", bellMarkup());
  const btn = host.querySelector("#bell-btn");
  const panel = host.querySelector("#bell-panel");

  btn.addEventListener("click", async (event) => {
    event.stopPropagation();
    if (!panel.hidden) { close(); return; }
    panel.hidden = false;
    btn.setAttribute("aria-expanded", "true");
    await openPanel();
  });
  panel.addEventListener("click", async (event) => {
    event.stopPropagation();
    if (event.target.id === "bell-read-all") {
      await api.markAllNotificationsRead().catch(() => {});
      lastUnread = 0;
      setBadge(0);
      await openPanel();
      return;
    }
    const link = event.target.closest("[data-note]");
    if (!link) return;
    event.preventDefault();
    close();
    if (link.classList.contains("is-unread")) {
      api.markNotificationRead(Number(link.dataset.note)).then(poll).catch(() => {});
    }
    navigate(link.getAttribute("href").slice(1));
  });

  setBadge(lastUnread);
  poll();
  if (!timer) timer = setInterval(poll, POLL_MS);
}

document.addEventListener("visibilitychange", poll);
export const refreshBell = poll;
