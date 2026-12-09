// Conversation between the borrower and the owner of one booking.
// New messages are fetched every 4 s with ?after_id=, so only the difference travels.
import { api } from "../api.js";
import { session } from "../session.js";
import { errorBlock, esc, formatDate, loadingBlock, stamp, toast } from "../ui.js";

const POLL_MS = 4000;
const timeFmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

function bubble(m, me) {
  const mine = m.sender_id === me.id;
  return `
    <li class="msg${mine ? " msg--mine" : ""}" data-id="${m.id}">
      <span class="msg__who">${mine ? "You" : esc(m.sender_name)}</span>
      <p class="msg__body">${esc(m.body)}</p>
      <time class="msg__time" datetime="${esc(m.created_at)}">${timeFmt.format(new Date(m.created_at))}</time>
    </li>`;
}

export async function chatView(root, ctx) {
  const me = session.user;
  const bookingId = Number(ctx.params[0]);
  root.innerHTML = loadingBlock("Opening the conversation…");
  let booking;
  let messages;
  try {
    [booking, messages] = await Promise.all([api.getBooking(bookingId), api.listMessages(bookingId)]);
  } catch (error) {
    if (ctx.isCurrent()) root.innerHTML = errorBlock(error, "#/bookings");
    return;
  }
  if (!ctx.isCurrent()) return;

  const participant = me.id === booking.borrower_id || me.id === booking.item_owner_id;
  const closed = ["rejected", "cancelled"].includes(booking.status);
  const other = me.id === booking.borrower_id ? booking.item_owner_name : booking.borrower_name;

  root.innerHTML = `
    <p class="crumbs"><a href="#/bookings">Bookings</a> / Conversation</p>
    <section class="chat panel">
      <header class="chat__head">
        <div>
          <h1 class="chat__title">${participant ? `Chat with ${esc(other)}` : `${esc(booking.borrower_name)} ↔ ${esc(booking.item_owner_name)}`}</h1>
          <p class="muted"><a href="#/items/${booking.item_id}">${esc(booking.item_title)}</a>, ${formatDate(booking.start_date)} to ${formatDate(booking.end_date)}</p>
        </div>
        ${stamp(booking.status)}
      </header>
      <ol class="chat__log" id="log" aria-live="polite" aria-label="Messages"></ol>
      ${participant && !closed ? `
        <form class="chat__form" id="chat-form">
          <label class="sr-only" for="chat-input">Message</label>
          <textarea id="chat-input" name="body" rows="1" maxlength="1000" placeholder="Agree on a time and place to meet…" required></textarea>
          <button class="btn btn--primary" type="submit">Send</button>
        </form>` : `<p class="muted chat__note">${closed ? `This booking is ${booking.status}, so the conversation is closed.` : "Administrators can read conversations but not post."}</p>`}
    </section>`;

  const log = root.querySelector("#log");
  let lastId = 0;
  function append(list) {
    if (!list.length) return;
    const nearBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 80;
    log.querySelector(".chat__empty")?.remove();
    log.insertAdjacentHTML("beforeend", list.filter((m) => m.id > lastId).map((m) => bubble(m, me)).join(""));
    lastId = Math.max(lastId, ...list.map((m) => m.id));
    if (nearBottom || list.some((m) => m.sender_id === me.id)) log.scrollTop = log.scrollHeight;
  }
  log.innerHTML = `<li class="chat__empty muted">No messages yet. Say hi and agree on where to hand the item over.</li>`;
  append(messages);
  log.scrollTop = log.scrollHeight;

  const timer = setInterval(async () => {
    if (!ctx.isCurrent()) { clearInterval(timer); return; }
    if (document.hidden) return;
    try { append(await api.listMessages(bookingId, lastId)); } catch (_) { /* retry next tick */ }
  }, POLL_MS);

  const form = root.querySelector("#chat-form");
  if (!form) return;
  const input = form.body;
  input.addEventListener("keydown", (e) => {
    // Enter sends, Shift+Enter adds a new line.
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }
  });
  input.addEventListener("input", () => { input.style.height = "auto"; input.style.height = `${Math.min(input.scrollHeight, 160)}px`; });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = input.value.trim();
    if (!body) return;
    const btn = form.querySelector("[type=submit]");
    btn.disabled = true;
    try {
      append([await api.sendMessage(bookingId, body)]);
      input.value = "";
      input.style.height = "auto";
    } catch (error) {
      toast(error.message, "error");
    } finally {
      btn.disabled = false;
      input.focus();
    }
  });
  input.focus();
}
