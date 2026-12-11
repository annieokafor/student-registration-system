// The login session: the access token, when it expires, and who is logged in.
// Kept in sessionStorage, so it belongs to this tab only and is gone when the tab closes.
// (Security trade-offs are written up in frontend/README.md.)

const KEY = "rollcall.session";
const EARLY_MS = 10_000;   // treat the token as expired a little early, so a request never races its expiry

let current = load();
let expiryTimer = 0;

function load() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(KEY));
    if (saved && typeof saved.token === "string" && saved.expiresAt > Date.now()) return saved;
  } catch { /* unreadable: start logged out */ }
  sessionStorage.removeItem(KEY);
  return null;
}

function persist() {
  if (current) sessionStorage.setItem(KEY, JSON.stringify(current));
  else sessionStorage.removeItem(KEY);
}

function scheduleExpiry() {
  clearTimeout(expiryTimer);
  if (!current) return;
  // setTimeout's limit is ~24.8 days; tokens last minutes, so this is safe.
  expiryTimer = setTimeout(() => end("expired"), Math.max(0, current.expiresAt - Date.now()));
}

/** The token to send, or null when logged out or expired. */
export function token() {
  if (current && current.expiresAt <= Date.now()) end("expired");
  return current ? current.token : null;
}

/** The logged-in account (GET /users/me), or null. */
export function user() {
  return token() ? current.user : null;
}

export function isStaff(account = user()) {
  return !!account && (account.role === "admin" || account.role === "registrar");
}

export function start(accessToken, expiresInSeconds) {
  current = { token: accessToken, expiresAt: Date.now() + expiresInSeconds * 1000 - EARLY_MS, user: null };
  persist();
  scheduleExpiry();
}

export function setUser(account) {
  if (!current) return;
  current.user = account;
  persist();
  dispatchEvent(new CustomEvent("rollcall:session", { detail: { reason: "user" } }));
}

/**
 * Log out. reason: "logout" (the person chose to), "expired" (the token ran out) or "rejected" (the API
 * answered 401). Anything listening (the router) decides where to go next.
 */
export function end(reason = "logout") {
  if (!current) return;
  current = null;
  persist();
  clearTimeout(expiryTimer);
  dispatchEvent(new CustomEvent("rollcall:session", { detail: { reason } }));
}

scheduleExpiry();
