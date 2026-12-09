// Who is logged in. The JWT itself is stored by api.js; this module keeps the
// user profile in sync with GET /auth/me and notifies the UI about changes.
import { api, clearSession, getToken, loadUser, saveSession, saveUser } from "./api.js";

let currentUser = getToken() ? loadUser() : null;
const listeners = new Set();

function notify() {
  listeners.forEach((fn) => fn(currentUser));
}

export const session = {
  get user() {
    return getToken() ? currentUser : null;
  },
  get isAdmin() {
    return this.user?.role === "admin";
  },
  async login(email, password) {
    const result = await api.login(email, password);
    saveSession(result.access_token, result.expires_in, result.user);
    currentUser = result.user;
    notify();
    return result.user;
  },
  async refresh() {
    if (!getToken()) {
      currentUser = null;
      notify();
      return null;
    }
    try {
      this.setUser(await api.me());
    } catch (error) {
      // 401: token invalid/expired; 403: account was deactivated by an admin.
      if (error.status === 401 || error.status === 403) this.logout();
    }
    return currentUser;
  },
  setUser(user) {
    currentUser = user;
    saveUser(user);
    notify();
  },
  logout() {
    clearSession();
    currentUser = null;
    notify();
  },
  onChange(fn) {
    listeners.add(fn);
  },
};
