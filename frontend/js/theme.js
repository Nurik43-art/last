// Light / dark theme. Follows the OS setting until the user picks one; the choice is remembered.
const KEY = "campusshare.theme";

function stored() {
  try { return localStorage.getItem(KEY); } catch (_) { return null; }
}

export function currentTheme() {
  return stored() || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
}

export function applyTheme(theme = currentTheme()) {
  document.documentElement.dataset.theme = theme;
  const btn = document.getElementById("theme-btn");
  if (btn) {
    btn.setAttribute("aria-label", theme === "dark" ? "Switch to light theme" : "Switch to dark theme");
    btn.textContent = theme === "dark" ? "☀" : "☾";
  }
}

export function toggleTheme() {
  const next = currentTheme() === "dark" ? "light" : "dark";
  try { localStorage.setItem(KEY, next); } catch (_) { /* not persisted */ }
  applyTheme(next);
}

matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (!stored()) applyTheme(); });
