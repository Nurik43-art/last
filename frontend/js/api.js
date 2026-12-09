// Thin client for the CampusShare FastAPI backend.
// Every request goes through `request()`, which adds the JWT, parses JSON and
// turns API errors (401/403/404/409/422/500, network failures) into ApiError.

const TOKEN_KEY = "campusshare.token";
const TOKEN_EXP_KEY = "campusshare.tokenExpiresAt";
const USER_KEY = "campusshare.user";

function resolveApiBase() {
  const configured = (window.APP_CONFIG && window.APP_CONFIG.API_BASE_URL) || "";
  if (configured) return configured.replace(/\/+$/, "");
  const { protocol, hostname, port, origin } = window.location;
  if (protocol === "file:") return "http://127.0.0.1:8000";
  const isLocal = hostname === "localhost" || hostname === "127.0.0.1";
  if (isLocal && port !== "8000") return `${protocol}//${hostname}:8000`;
  // Served by the API itself at /app/ (single-service deployment).
  return origin;
}

export const API_BASE = resolveApiBase();

// ---- token storage (localStorage can throw in private mode, so guard it) ----
function store(key, value) {
  try {
    if (value === null || value === undefined) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch (_) { /* storage unavailable: session lives only in memory */ }
}
function load(key) {
  try { return localStorage.getItem(key); } catch (_) { return null; }
}

const memory = { token: load(TOKEN_KEY), expiresAt: Number(load(TOKEN_EXP_KEY)) || 0 };

export function getToken() {
  if (!memory.token) return null;
  if (memory.expiresAt && Date.now() >= memory.expiresAt) {
    clearSession();
    window.dispatchEvent(new CustomEvent("auth:expired"));
    return null;
  }
  return memory.token;
}

export function saveSession(token, expiresInSeconds, user) {
  memory.token = token;
  memory.expiresAt = Date.now() + Math.max(expiresInSeconds - 5, 0) * 1000;
  store(TOKEN_KEY, token);
  store(TOKEN_EXP_KEY, String(memory.expiresAt));
  saveUser(user);
}

export function saveUser(user) {
  store(USER_KEY, user ? JSON.stringify(user) : null);
}

export function loadUser() {
  const raw = load(USER_KEY);
  if (!raw) return null;
  try { return JSON.parse(raw); } catch (_) { return null; }
}

export function clearSession() {
  memory.token = null;
  memory.expiresAt = 0;
  store(TOKEN_KEY, null);
  store(TOKEN_EXP_KEY, null);
  store(USER_KEY, null);
}

// ---- errors ----
export class ApiError extends Error {
  constructor(status, message, fields = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.fields = fields; // { fieldName: "message" } for 422 validation errors
  }
}

function describeValidationError(detail) {
  const fields = {};
  const lines = detail.map((err) => {
    const loc = Array.isArray(err.loc) ? err.loc.filter((p) => p !== "body" && p !== "query") : [];
    const field = loc.length ? String(loc[loc.length - 1]) : "";
    const msg = String(err.msg || "Invalid value").replace(/^Value error,\s*/i, "");
    if (field) fields[field] = msg;
    return field ? `${field.replace(/_/g, " ")}: ${msg}` : msg;
  });
  return { message: lines.join(". "), fields };
}

function fallbackMessage(status) {
  if (status === 401) return "Please log in to continue.";
  if (status === 403) return "You don't have permission to do that.";
  if (status === 404) return "This record no longer exists.";
  if (status === 409) return "This conflicts with existing data.";
  if (status >= 500) return "The server had a problem. Try again in a moment.";
  return `Request failed (${status}).`;
}

// ---- core request ----
export async function request(path, { method = "GET", body, query, auth = true, withMeta = false } = {}) {
  const url = new URL(API_BASE + path);
  if (query) {
    Object.entries(query).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== "" && value !== false) {
        url.searchParams.set(key, String(value));
      }
    });
  }

  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const token = auth ? getToken() : null;
  if (token) headers.Authorization = `Bearer ${token}`;

  // Free hosting sleeps when idle; tell the user if the first request is slow.
  const slowTimer = setTimeout(() => window.dispatchEvent(new CustomEvent("api:slow")), 4000);
  let response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (_) {
    throw new ApiError(0, `Can't reach the server at ${API_BASE}. Check your connection and try again.`);
  } finally {
    clearTimeout(slowTimer);
  }

  if (response.status === 204) return null;
  const totalHeader = response.headers.get("X-Total-Count");
  const total = totalHeader === null ? NaN : Number(totalHeader);

  let data = null;
  const text = await response.text();
  const isJson = (response.headers.get("Content-Type") || "").includes("json");
  // The API always answers in JSON. HTML, plain text or an empty body here means
  // API_BASE_URL points at something else (usually the static website itself).
  if ((text && !isJson) || (!text && response.ok)) {
    throw new ApiError(0, `${API_BASE} is not the CampusShare API. On Render, set API_BASE_URL of campus-share-web to the address of campus-share-api, then redeploy.`);
  }
  if (text) {
    try { data = JSON.parse(text); } catch (_) { data = { detail: text }; }
  }

  if (!response.ok) {
    if (response.status === 401 && token) {
      clearSession();
      window.dispatchEvent(new CustomEvent("auth:expired"));
    }
    const detail = data && data.detail;
    if (response.status === 429) {
      throw new ApiError(429, typeof detail === "string" ? detail : "Too many attempts. Wait a few minutes.");
    }
    if (Array.isArray(detail)) {
      const { message, fields } = describeValidationError(detail);
      throw new ApiError(response.status, message, fields);
    }
    throw new ApiError(response.status, typeof detail === "string" ? detail : fallbackMessage(response.status));
  }
  return withMeta ? { data, total: Number.isFinite(total) ? total : (data || []).length } : data;
}

// Absolute URL for a path the API returns (e.g. item.image_url).
export function apiUrl(path) {
  return path ? API_BASE + path : "";
}

// ---- endpoints ----
export const api = {
  register: (payload) => request("/auth/register", { method: "POST", body: payload, auth: false }),
  login: (email, password) => request("/auth/login", { method: "POST", body: { email, password }, auth: false }),
  me: () => request("/auth/me"),

  listItems: (filters) => request("/items", { query: filters, auth: false }),
  listItemsPage: (filters) => request("/items", { query: filters, auth: false, withMeta: true }),
  itemAvailability: (id) => request(`/items/${id}/availability`, { auth: false }),
  uploadItemImage: (id, dataUrl) => request(`/items/${id}/image`, { method: "PUT", body: { data_url: dataUrl } }),
  deleteItemImage: (id) => request(`/items/${id}/image`, { method: "DELETE" }),
  addFavorite: (id) => request(`/items/${id}/favorite`, { method: "PUT" }),
  removeFavorite: (id) => request(`/items/${id}/favorite`, { method: "DELETE" }),
  listFavorites: () => request("/favorites"),
  getItem: (id) => request(`/items/${id}`, { auth: false }),
  createItem: (payload) => request("/items", { method: "POST", body: payload }),
  updateItem: (id, payload) => request(`/items/${id}`, { method: "PATCH", body: payload }),
  deleteItem: (id) => request(`/items/${id}`, { method: "DELETE" }),
  itemReviews: (id) => request(`/items/${id}/reviews`, { auth: false }),

  listBookings: (filters) => request("/bookings", { query: filters }),
  createBooking: (payload) => request("/bookings", { method: "POST", body: payload }),
  setBookingStatus: (id, status) => request(`/bookings/${id}/status`, { method: "PATCH", body: { status } }),
  getBooking: (id) => request(`/bookings/${id}`),
  createReview: (payload) => request("/reviews", { method: "POST", body: payload }),
  listMessages: (bookingId, afterId = 0) => request(`/bookings/${bookingId}/messages`, { query: { after_id: afterId || undefined } }),
  sendMessage: (bookingId, body) => request(`/bookings/${bookingId}/messages`, { method: "POST", body: { body } }),

  notifications: () => request("/notifications"),
  unreadCount: () => request("/notifications/unread-count"),
  markNotificationRead: (id) => request(`/notifications/${id}/read`, { method: "PATCH" }),
  markAllNotificationsRead: () => request("/notifications/read-all", { method: "POST" }),

  publicProfile: (id) => request(`/users/${id}/public`, { auth: false }),
  userReviews: (id) => request(`/users/${id}/reviews`, { auth: false }),
  adminStats: () => request("/stats/overview"),
  myStats: () => request("/stats/me"),

  listUsers: () => request("/users"),
  createUser: (payload) => request("/users", { method: "POST", body: payload }),
  updateUser: (id, payload) => request(`/users/${id}`, { method: "PATCH", body: payload }),
  deleteUser: (id) => request(`/users/${id}`, { method: "DELETE" }),
};
