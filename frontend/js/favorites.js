// Saved items of the logged-in user. Loaded once after login and kept in a Set,
// so every card can render its heart without an extra request.
import { api } from "./api.js";
import { session } from "./session.js";
import { heartIcon, toast } from "./ui.js";

let ids = new Set();
let loadedFor = null;

export async function loadFavorites() {
  const user = session.user;
  if (!user) { ids = new Set(); loadedFor = null; return ids; }
  if (loadedFor === user.id) return ids;
  try {
    ids = new Set((await api.listFavorites()).map((item) => item.id));
    loadedFor = user.id;
  } catch (_) { /* hearts just show empty */ }
  return ids;
}

export function isFavorite(id) {
  return ids.has(id);
}

export function heartButton(item) {
  const on = ids.has(item.id);
  return `<button type="button" class="heart${on ? " is-on" : ""}" data-fav="${item.id}" aria-pressed="${on}" aria-label="${on ? "Remove from" : "Save to"} favorites">${heartIcon(on)}</button>`;
}

// One delegated listener per container handles every heart inside it.
export function bindHearts(container, onChange) {
  container.addEventListener("click", async (event) => {
    const btn = event.target.closest("[data-fav]");
    if (!btn) return;
    event.preventDefault();
    event.stopPropagation();
    if (!session.user) {
      toast("Log in to save items.");
      return;
    }
    const id = Number(btn.dataset.fav);
    const on = !ids.has(id);
    // Optimistic update: flip immediately, roll back if the API fails.
    const apply = (state) => {
      state ? ids.add(id) : ids.delete(id);
      container.querySelectorAll(`[data-fav="${id}"]`).forEach((b) => {
        b.classList.toggle("is-on", state);
        b.setAttribute("aria-pressed", String(state));
        b.setAttribute("aria-label", `${state ? "Remove from" : "Save to"} favorites`);
        b.innerHTML = heartIcon(state);
      });
    };
    apply(on);
    try {
      await (on ? api.addFavorite(id) : api.removeFavorite(id));
      toast(on ? "Saved to favorites." : "Removed from favorites.", "success");
      onChange?.(id, on);
    } catch (error) {
      apply(!on);
      toast(error.message, "error");
    }
  });
}

session.onChange((user) => {
  if (!user || user.id !== loadedFor) { ids = new Set(); loadedFor = null; }
});
